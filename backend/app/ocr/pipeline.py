from __future__ import annotations

import time

import cv2
import numpy as np

from ..config import Settings, get_settings
from .pdf import contains_indic, open_pdf, read_page
from .preprocess import prepare
from .providers.base import EngineOutput, OcrProvider
from .providers.rapid import RapidOcrProvider
from .quality import assess
from .types import (
    RETake_GUIDANCE,
    DocumentResult,
    Engine,
    IssueCode,
    PageResult,
    Status,
    Word,
)

IMAGE_SIGNATURES: list[tuple[bytes, str]] = [
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"II*\x00", "image/tiff"),
    (b"MM\x00*", "image/tiff"),
]


class OcrError(Exception):
    """A failure the caller can explain to a person, not a stack trace."""

    def __init__(self, code: str, message: str, guidance: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.guidance = guidance

    def to_dict(self) -> dict:
        return {
            "error": self.code,
            "message": self.message,
            "guidance": self.guidance,
        }


def detect_mime(data: bytes) -> str | None:
    """Magic bytes only; the declared content type from the browser is not trusted."""
    if data[:5] == b"%PDF-":
        return "application/pdf"
    for signature, mime in IMAGE_SIGNATURES:
        if data.startswith(signature):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


ROTATIONS: dict[int, int] = {
    90: cv2.ROTATE_90_CLOCKWISE,
    180: cv2.ROTATE_180,
    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
}


def _expired(deadline: float | None) -> bool:
    return deadline is not None and time.perf_counter() > deadline


def _ink_ratio(gray: np.ndarray) -> float:
    """Share of pixels dark enough to be ink, after preparation.

    A blank page and a page we failed to read look the same to the engine but
    not to this measure, so it decides which advice to give.
    """
    return float((gray < 128).mean())


def _box_back_from_rotation(
    box: tuple[int, int, int, int], angle: int, width: int, height: int
) -> tuple[int, int, int, int]:
    """Map a box measured on a rotated copy back onto the upright page.

    `width` and `height` are the upright page size, so the caller can keep one
    coordinate frame for every candidate it tries.
    """
    x, y, w, h = box
    if angle == 90:
        return y, height - x - w, h, w
    if angle == 180:
        return width - x - w, height - y - h, w, h
    return width - y - h, x, h, w


def build_providers(settings: Settings) -> tuple[OcrProvider, OcrProvider]:
    from .providers.tesseract import TesseractProvider

    primary: OcrProvider = TesseractProvider(psm_candidates=settings.psm_candidates)
    fallback: OcrProvider = RapidOcrProvider()
    return primary, fallback


def _decode_image(data: bytes) -> np.ndarray:
    buffer = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None:
        raise OcrError(
            "CORRUPT_IMAGE",
            "That image could not be opened. It may be truncated or not a real image.",
            "Re-save the photo as JPEG or PNG and upload it again.",
        )
    return image


def _read_page(
    image: np.ndarray,
    index: int,
    primary: OcrProvider,
    fallback: OcrProvider,
    settings: Settings,
    deadline: float | None = None,
) -> PageResult:
    started = time.perf_counter()
    quality = assess(image)

    variants = prepare(image)
    best: EngineOutput = EngineOutput(text="", words=[], confidence=0.0)
    engine = Engine.NONE
    chosen = variants[0]

    def score(output: EngineOutput) -> float:
        chars = sum(len(word["text"]) for word in output.words)
        return output.confidence * (1.0 + min(chars, 2000) / 2000.0)

    usable, _reason = primary.available()
    if usable:
        for variant in variants:
            output = primary.read(variant.image, settings.ocr_languages)
            if output.words and score(output) > score(best):
                best, engine, chosen = output, Engine(primary.name), variant
            # A confident, substantial read does not need the second variant.
            if best.confidence >= 72.0 and len(best.words) >= 10:
                break
            if _expired(deadline):
                break

    # A blank page has nothing to rotate or to re-read, so check for ink before
    # spending seconds on either. 0.2% of pixels is a few pen strokes.
    blank_page = _ink_ratio(chosen.gray) < 0.002

    # A weak read may simply be a page held sideways. Re-reading it at three
    # right angles costs a few seconds, and only happens when nothing else
    # worked, because a confident upright read is already good.
    rotated_page = False
    if (
        usable
        and not blank_page
        and best.confidence < settings.review_confidence
        and not _expired(deadline)
    ):
        upright_w, upright_h = int(chosen.image.shape[1]), int(chosen.image.shape[0])
        for angle, code in ROTATIONS.items():
            if _expired(deadline):
                break
            turned = primary.read(cv2.rotate(chosen.image, code), settings.ocr_languages)
            if not turned.words:
                continue
            remapped = []
            for raw in turned.words:
                x, y, w, h = _box_back_from_rotation(
                    (raw["x"], raw["y"], raw["w"], raw["h"]), angle, upright_w, upright_h
                )
                remapped.append({**raw, "x": x, "y": y, "w": w, "h": h})
            candidate = EngineOutput(
                text=turned.text,
                words=remapped,
                confidence=turned.confidence,
                psm=turned.psm,
            )
            # Only accept the turn when it is clearly better than the upright
            # read. A blurry page can score higher sideways by luck, and a
            # needless ROTATED warning sends the user looking for a problem
            # that does not exist.
            clearly_better = (
                candidate.confidence >= best.confidence + 10.0
                and len(candidate.words) >= max(5, len(best.words))
            )
            if clearly_better and score(candidate) > score(best):
                best, engine, rotated_page = candidate, Engine(primary.name), True

    if (
        best.confidence < settings.review_confidence
        and not blank_page
        and not _expired(deadline)
    ):
        fallback_usable, _ = fallback.available()
        if fallback_usable and fallback.supports(settings.ocr_languages):
            second = fallback.read(chosen.image, settings.ocr_languages)
            if second.words and second.confidence > best.confidence:
                best, engine = second, Engine(fallback.name)

    words: list[Word] = []
    for raw in best.words:
        x, y, w, h = chosen.to_original(raw["x"], raw["y"], raw["w"], raw["h"])
        words.append(
            Word(
                text=raw["text"],
                confidence=round(float(raw["confidence"]), 2),
                x=x,
                y=y,
                w=w,
                h=h,
                page=index,
            )
        )

    if blank_page and not words:
        # Blur, glare and contrast advice is guesswork on an empty page; say
        # what is actually wrong instead.
        warnings = [IssueCode.BLANK_PAGE]
    else:
        warnings = list(quality.issues)
        if rotated_page:
            warnings.append(IssueCode.ROTATED)
        if not words:
            warnings.append(IssueCode.NO_TEXT_FOUND)

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    return PageResult(
        index=index,
        text=best.text,
        words=words,
        confidence=round(best.confidence, 2),
        engine=engine,
        psm=best.psm,
        quality=quality,
        width=int(image.shape[1]),
        height=int(image.shape[0]),
        elapsed_ms=elapsed_ms,
        warnings=warnings,
    )


def _summarise(pages: list[PageResult], settings: Settings) -> tuple[float, Status, list[IssueCode]]:
    issues: set[IssueCode] = set()
    for page in pages:
        issues.update(page.warnings)

    total_words = sum(len(page.words) for page in pages)
    if total_words:
        confidence = sum(
            word.confidence for page in pages for word in page.words
        ) / total_words
    else:
        confidence = 0.0

    weak_quality = any(page.quality.score < settings.review_quality for page in pages)
    if not total_words:
        return confidence, Status.FAILED, sorted(issues)
    if confidence < settings.review_confidence or weak_quality:
        issues.add(IssueCode.LOW_CONFIDENCE)
        return confidence, Status.NEEDS_REVIEW, sorted(issues)
    return confidence, Status.EXTRACTED, sorted(issues)


def ocr_bytes(data: bytes, filename: str, settings: Settings | None = None) -> DocumentResult:
    settings = settings or get_settings()
    started = time.perf_counter()
    deadline = started + settings.ocr_timeout_seconds
    budget = f"{settings.ocr_timeout_seconds:g} seconds"

    if not data:
        raise OcrError("EMPTY_FILE", "The file is empty.", "Choose a file with content and try again.")
    if len(data) > settings.max_file_bytes:
        megabytes = settings.max_file_bytes / (1024 * 1024)
        raise OcrError(
            "FILE_TOO_LARGE",
            f"That file is {len(data) / (1024 * 1024):.1f} MB. The limit is {megabytes:.0f} MB.",
            "Compress the photo, send fewer pages, or scan at a lower quality.",
        )

    mime = detect_mime(data)
    if mime is None:
        raise OcrError(
            "UNSUPPORTED_TYPE",
            "That file type is not supported. Upload a PDF, JPG, PNG, TIFF or WEBP.",
            "If this is a Word document, export it to PDF first.",
        )

    primary, fallback = build_providers(settings)
    pages: list[PageResult] = []
    extra_issues: list[IssueCode] = []

    if mime == "application/pdf":
        try:
            document = open_pdf(data)
        except Exception as exc:  # noqa: BLE001 - corrupt PDFs raise many types
            raise OcrError(
                "CORRUPT_PDF",
                "That PDF could not be opened. It may be damaged or password protected.",
                "Try another copy of the file, or print it to PDF again.",
            ) from exc

        if document.needs_pass:
            raise OcrError(
                "PASSWORD_PROTECTED",
                "That PDF is password protected.",
                "Remove the password and upload it again.",
            )

        readable_pages = min(document.page_count, settings.max_pages)
        if document.page_count > settings.max_pages:
            extra_issues.append(IssueCode.PAGE_LIMIT)

        for index in range(readable_pages):
            if _expired(deadline):
                if not any(page.words for page in pages):
                    document.close()
                    raise OcrError(
                        "OCR_TIMEOUT",
                        f"This document did not finish reading inside the {budget} limit.",
                        "Send fewer pages at a time, or upload a smaller file.",
                    )
                extra_issues.append(IssueCode.TIMEOUT)
                break
            page = read_page(document, index)
            # Trust a text layer only when its script extracts in logical order.
            # Indic layers are glyph-ordered, so they go through the engine.
            if page.has_text_layer and not contains_indic(page.text):
                quality = assess(page.image)
                pages.append(
                    PageResult(
                        index=index,
                        text=page.text,
                        words=[Word(**word, page=index) for word in page.words],
                        confidence=100.0,
                        engine=Engine.PDF_TEXT,
                        psm=None,
                        quality=quality,
                        width=int(page.image.shape[1]),
                        height=int(page.image.shape[0]),
                        elapsed_ms=0,
                        # A digital page was never photographed, so none of the
                        # capture-quality advice applies to it.
                        warnings=[],
                    )
                )
            else:
                read = _read_page(page.image, index, primary, fallback, settings, deadline)
                if not read.words and page.has_text_layer:
                    # Scrambled text still beats no text at all; keep the layer as
                    # a last resort rather than returning an empty page.
                    read = PageResult(
                        index=index,
                        text=page.text,
                        words=[Word(**word, page=index) for word in page.words],
                        confidence=60.0,
                        engine=Engine.PDF_TEXT,
                        psm=None,
                        quality=read.quality,
                        width=read.width,
                        height=read.height,
                        elapsed_ms=read.elapsed_ms,
                        warnings=[*read.warnings, IssueCode.LOW_CONFIDENCE],
                    )
                pages.append(read)

        page_total = document.page_count
        document.close()
    else:
        image = _decode_image(data)
        if _expired(deadline):
            raise OcrError(
                "OCR_TIMEOUT",
                f"This document did not finish reading inside the {budget} limit.",
                "Send fewer pages at a time, or upload a smaller file.",
            )
        pages.append(_read_page(image, 0, primary, fallback, settings, deadline))
        page_total = 1

    confidence, status, issues = _summarise(pages, settings)
    issues = sorted(set(issues) | set(extra_issues))
    if IssueCode.TIMEOUT in issues and status != Status.FAILED:
        # Part of the document was never read, so it cannot be called extracted.
        status = Status.NEEDS_REVIEW

    # Guidance is advice about a camera or a scanner; suppress it entirely when
    # every page was read from a real text layer.
    if pages and all(page.engine == Engine.PDF_TEXT for page in pages):
        issues = [issue for issue in issues if issue == IssueCode.PAGE_LIMIT]

    if page_total and not pages:
        raise OcrError("EMPTY_DOCUMENT", "The document has no readable pages.", None)

    guidance: list[str] = []
    for issue in issues:
        text = RETake_GUIDANCE.get(issue)
        if text and text not in guidance:
            guidance.append(text)

    return DocumentResult(
        filename=filename,
        mime=mime,
        status=status,
        engine=pages[0].engine if pages else Engine.NONE,
        page_count=page_total,
        text="\n\n".join(page.text for page in pages).strip(),
        confidence=confidence,
        elapsed_ms=int((time.perf_counter() - started) * 1000),
        pages=pages,
        issues=issues,
        guidance=guidance,
        error=None if status != Status.FAILED else "No readable text was found in this document.",
    )
