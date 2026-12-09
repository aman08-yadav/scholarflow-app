from __future__ import annotations

import numpy as np

from .base import EngineOutput, OcrProvider


class RapidOcrProvider(OcrProvider):
    """Second engine, used only when the primary engine is unsure.

    RapidOCR ships Latin and Chinese recognition models only. It cannot read
    Devanagari or Gurmukhi, so it is offered for English documents and refuses
    to pretend otherwise for Hindi or Punjabi.
    """

    name = "rapidocr"

    def __init__(self) -> None:
        self._availability: tuple[bool, str] | None = None
        self._engine = None

    @property
    def supported_languages(self) -> set[str]:
        return {"eng"}

    def available(self) -> tuple[bool, str]:
        if self._availability is None:
            try:
                from rapidocr_onnxruntime import RapidOCR  # noqa: F401
            except Exception as exc:  # noqa: BLE001 - reported verbatim to /health
                self._availability = (False, f"rapidocr not installed: {exc}")
            else:
                self._availability = (True, "rapidocr onnxruntime ready (latin scripts only)")
        return self._availability

    def read(self, image: np.ndarray, languages: str) -> EngineOutput:
        empty = EngineOutput(text="", words=[], confidence=0.0)
        if not self.available()[0] or not self.supports(languages):
            return empty

        if self._engine is None:
            from rapidocr_onnxruntime import RapidOCR

            self._engine = RapidOCR()

        result, _ = self._engine(image)
        if not result:
            return empty

        words: list[dict] = []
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

        return EngineOutput(
            text=" ".join(word["text"] for word in words),
            words=words,
            confidence=float(np.mean([word["confidence"] for word in words])),
        )
