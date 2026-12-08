from __future__ import annotations

import numpy as np

from .base import EngineOutput, OcrProvider


class RapidOcrProvider(OcrProvider):
    """Second engine, used only when Tesseract's confidence is low.

    RapidOCR ships Latin and Chinese recognition models only. It cannot read
    Devanagari or Gurmukhi, so it is offered for English documents and refuses
    to pretend otherwise for Hindi or Punjabi.
    """

    name = "rapidocr"
    instance = None

    @property
    def supported_languages(self) -> set[str]:
        return {"eng"}

    def available(self) -> tuple[bool, str]:
        try:
            from rapidocr_onnxruntime import RapidOCR  # noqa: F401
        except Exception as exc:  # noqa: BLE001
            return False, f"rapidocr not installed: {exc}"
        return True, "rapidocr onnxruntime ready (latin scripts only)"

    def _engine(self):
        if RapidOcrProvider.instance is None:
            from rapidocr_onnxruntime import RapidOCR

            RapidOcrProvider.instance = RapidOCR()
        return RapidOcrProvider.instance

    def read(self, image: np.ndarray, languages: str) -> EngineOutput:
        if not self.supports(languages):
            return EngineOutput(text="", words=[], confidence=0.0)

        result, _ = self._engine()(image)
        if not result:
            return EngineOutput(text="", words=[], confidence=0.0)

        words: list[dict] = []
        confidences: list[float] = []
        for box, text, score in result:
            xs = [point[0] for point in box]
            ys = [point[1] for point in box]
            words.append(
                {
                    "text": str(text),
                    "confidence": float(score) * 100.0,
                    "x": int(min(xs)),
                    "y": int(min(ys)),
                    "w": int(max(xs) - min(xs)),
                    "h": int(max(ys) - min(ys)),
                }
            )
            confidences.append(float(score) * 100.0)

        return EngineOutput(
            text=" ".join(word["text"] for word in words),
            words=words,
            confidence=float(np.mean(confidences)) if confidences else 0.0,
        )
