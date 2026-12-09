from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Engine(str, Enum):
    PDF_TEXT = "pymupdf-text"
    TESSERACT = "tesseract"
    RAPIDOCR = "rapidocr"
    NONE = "none"


class Status(str, Enum):
    EXTRACTED = "EXTRACTED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    FAILED = "FAILED"


class IssueCode(str, Enum):
    BLURRY = "BLURRY"
    TOO_DARK = "TOO_DARK"
    OVEREXPOSED = "OVEREXPOSED"
    LOW_CONTRAST = "LOW_CONTRAST"
    LOW_RESOLUTION = "LOW_RESOLUTION"
    SKEWED = "SKEWED"
    EDGES_CUT_OFF = "EDGES_CUT_OFF"
    NO_TEXT_FOUND = "NO_TEXT_FOUND"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    PAGE_LIMIT = "PAGE_LIMIT"
    ROTATED = "ROTATED"
    TIMEOUT = "TIMEOUT"
    BLANK_PAGE = "BLANK_PAGE"


RETAKE_GUIDANCE: dict[IssueCode, str] = {
    IssueCode.BLURRY: "The photo is blurry. Hold the phone steady, tap to focus on the text, then retake.",
    IssueCode.TOO_DARK: "The page is too dark to read reliably. Move to brighter, even light and retake.",
    IssueCode.OVEREXPOSED: "Light is washing out the text. Step away from direct glare and retake.",
    IssueCode.LOW_CONTRAST: "The text barely stands out from the paper. Use a darker pen or a cleaner copy.",
    IssueCode.LOW_RESOLUTION: "The image is too small to read the fine print. Move closer or scan at 300 dpi.",
    IssueCode.SKEWED: "The page is tilted. Lay it flat and photograph it straight on.",
    IssueCode.EDGES_CUT_OFF: "Part of the page is outside the frame. Include all four corners and retake.",
    IssueCode.NO_TEXT_FOUND: "No readable text was found on this page.",
    IssueCode.LOW_CONFIDENCE: "Some characters could not be read with confidence. This needs a person to check.",
    IssueCode.PAGE_LIMIT: "Only the first pages were read because of the page limit.",
    IssueCode.BLANK_PAGE: (
        "This page looks blank. Check that the whole page was in the frame and retake."
    ),
    IssueCode.ROTATED: (
        "The page was sideways. It was turned upright automatically; check the fields against the paper."
    ),
    IssueCode.TIMEOUT: (
        "The document took longer than the time limit, so only the first pages were read. "
        "Send fewer pages at a time."
    ),
}


@dataclass
class Word:
    text: str
    confidence: float  # 0-100
    x: int  # bounding box in ORIGINAL image coordinates
    y: int
    w: int
    h: int
    page: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PageQuality:
    blur: float
    brightness: float
    contrast: float
    skew_deg: float
    dpi_estimate: int
    score: float
    issues: list[IssueCode] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["issues"] = [issue.value for issue in self.issues]
        return data


@dataclass
class PageResult:
    index: int
    text: str
    words: list[Word]
    confidence: float
    engine: Engine
    psm: int | None
    quality: PageQuality
    width: int
    height: int
    elapsed_ms: int
    warnings: list[IssueCode] = field(default_factory=list)


@dataclass
class DocumentResult:
    filename: str
    mime: str
    status: Status
    engine: Engine
    page_count: int
    text: str
    confidence: float
    elapsed_ms: int
    pages: list[PageResult] = field(default_factory=list)
    issues: list[IssueCode] = field(default_factory=list)
    guidance: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "mime": self.mime,
            "status": self.status.value,
            "engine": self.engine.value,
            "page_count": self.page_count,
            "text": self.text,
            "confidence": round(self.confidence, 2),
            "elapsed_ms": self.elapsed_ms,
            "issues": [issue.value for issue in self.issues],
            "guidance": self.guidance,
            "error": self.error,
            "pages": [
                {
                    "index": page.index,
                    "text": page.text,
                    "confidence": round(page.confidence, 2),
                    "engine": page.engine.value,
                    "psm": page.psm,
                    "width": page.width,
                    "height": page.height,
                    "elapsed_ms": page.elapsed_ms,
                    "warnings": [w.value for w in page.warnings],
                    "quality": page.quality.to_dict(),
                    "words": [word.to_dict() for word in page.words],
                }
                for page in self.pages
            ],
        }
