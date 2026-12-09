from __future__ import annotations

import numpy as np
import pytesseract
from pytesseract import Output

from .base import EngineOutput, OcrProvider, rank


class TesseractProvider(OcrProvider):
    name = "tesseract"
    supported = {"eng", "hin", "pan"}

    def __init__(self, psm_candidates: list[int] | None = None) -> None:
        self.psm_candidates = psm_candidates or [3, 4, 6]
        self._availability: tuple[bool, str] | None = None

    @property
    def supported_languages(self) -> set[str]:
        return self.supported

    def available(self) -> tuple[bool, str]:
        """Probe once. The answer costs two subprocesses, and /health asks often."""
        if self._availability is None:
            self._availability = self._probe()
        return self._availability

    def _probe(self) -> tuple[bool, str]:
        try:
            version = str(pytesseract.get_tesseract_version()).splitlines()[0]
        except Exception as exc:  # noqa: BLE001 - reported verbatim to /health
            return False, f"tesseract binary not usable: {exc}"
        try:
            installed = set(pytesseract.get_languages(config=""))
        except Exception as exc:  # noqa: BLE001
            return False, f"cannot list tessdata languages: {exc}"
        missing = self.supported - installed
        if missing:
            return False, f"missing language packs: {', '.join(sorted(missing))}"
        return True, f"tesseract {version} with eng+hin+pan"

    def read(self, image: np.ndarray, languages: str) -> EngineOutput:
        best = EngineOutput(text="", words=[], confidence=0.0, psm=None)
        for psm in self.psm_candidates:
            config = f"--oem 1 --psm {psm} -c preserve_interword_spaces=1"
            try:
                data = pytesseract.image_to_data(
                    image, lang=languages, config=config, output_type=Output.DICT
                )
            except pytesseract.TesseractError:
                continue

            words: list[dict] = []
            confidences: list[float] = []
            # Keys are Tesseract's own block/paragraph/line numbers, which come
            # back in reading order, so the text is rebuilt without a second run.
            lines: dict[tuple[int, int, int], list[str]] = {}

            for i, raw in enumerate(data["text"]):
                text = (raw or "").strip()
                if not text:
                    continue
                try:
                    confidence = float(data["conf"][i])
                except (TypeError, ValueError):
                    continue
                if confidence < 0:
                    continue
                words.append(
                    {
                        "text": text,
                        "confidence": confidence,
                        "x": int(data["left"][i]),
                        "y": int(data["top"][i]),
                        "w": int(data["width"][i]),
                        "h": int(data["height"][i]),
                    }
                )
                confidences.append(confidence)
                key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
                lines.setdefault(key, []).append(text)

            if not words:
                continue

            candidate = EngineOutput(
                text="\n".join(" ".join(parts) for parts in lines.values()),
                words=words,
                confidence=float(np.mean(confidences)),
                psm=psm,
            )
            if rank(candidate) > rank(best):
                best = candidate

        return best
