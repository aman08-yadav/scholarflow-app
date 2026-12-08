from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import numpy as np


@dataclass
class EngineOutput:
    """What a single engine returns for a single page, in processed coordinates."""

    text: str
    words: list[dict] = field(default_factory=list)  # text, confidence, x, y, w, h
    confidence: float = 0.0
    psm: int | None = None


class OcrProvider(ABC):
    name: str
    languages: str

    @abstractmethod
    def available(self) -> tuple[bool, str]:
        """Return (usable, reason). The reason is surfaced by /health."""

    @abstractmethod
    def read(self, image: np.ndarray, languages: str) -> EngineOutput:
        """OCR one preprocessed page."""

    @property
    def supported_languages(self) -> set[str]:
        return {"eng"}

    def supports(self, languages: str) -> bool:
        requested = {part for part in languages.split("+") if part}
        return requested.issubset(self.supported_languages)
