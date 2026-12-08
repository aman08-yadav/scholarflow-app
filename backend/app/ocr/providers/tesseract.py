from __future__ import annotations

import numpy as np
import pytesseract
from pytesseract import Output

from ..types import Engine
from .base import EngineOutput, OcrProvider


def _score(output: EngineOutput) -> float:
    """Reward both confidence and the amount of text actually found.

    A 99%-confident read of two characters is worse than a 70%-confident read of
    a full page, so confidence alone is not a safe ranking key.
    """
    if not output.words:
        return 0.0
    chars = sum(len(word["text"]) for word in output.words)
    return output.confidence * (1.0 + min(chars, 2000) / 2000.0)


class TesseractProvider(OcrProvider):
    name = "tesseract"
    supported = {"eng", "hin", "pan"}

    def __init__(self, psm_candidates: list[int] | None = None) -> None:
        self.psm_candidates = psm_candidates or [3, 4, 6]

    @property
    def supported_languages(self) -> set[str]:
        return self.supported

    def available(self) -> tuple[bool, str]:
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

            if not words:
                continue

            text = pytesseract.image_to_string(image, lang=languages, config=config)
            candidate = EngineOutput(
                text=text.strip(),
                words=words,
                confidence=float(np.mean(confidences)),
                psm=psm,
            )
            if _score(candidate) > _score(best):
                best = candidate

        return best


__all__ = ["TesseractProvider", "Engine"]
