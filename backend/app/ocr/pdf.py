from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import pymupdf  # PyMuPDF 2.x; the legacy `fitz` alias is gone

# PDF user space is 72 dpi. Rendering at 300 dpi is what makes scanned pages
# legible to Tesseract; the same factor converts text-layer boxes into pixels.
RENDER_DPI = 300
RENDER_ZOOM = RENDER_DPI / 72.0

# A page with fewer characters than this is treated as scanned even if it has a
# text layer, because some scanners emit a nearly empty layer of garbage.
MIN_TEXT_LAYER_CHARS = 50
MIN_TEXT_LAYER_WORDS = 5


@dataclass
class TextLayer:
    """What a PDF page says without an engine, in 300 dpi pixel coordinates."""

    has_text_layer: bool
    text: str
    words: list[dict]
    width: int
    height: int


def contains_indic(text: str) -> bool:
    """True if the text uses an Indic script.

    MuPDF returns shaped Indic text in visual glyph order rather than logical
    order, so a text layer for Hindi or Punjabi extracts as scrambled syllables
    (ਸਰਟੀਫਿਕੇਟ comes back split). Those pages are read by the engine from the
    rendered page instead. Covers Devanagari through Sinhala.
    """
    return any(0x0900 <= ord(char) <= 0x0DFF for char in text)


def open_pdf(data: bytes) -> pymupdf.Document:
    return pymupdf.open(stream=data, filetype="pdf")


def read_text_layer(document: pymupdf.Document, index: int) -> TextLayer:
    """Read the text layer only. No page is rendered, so this is cheap."""
    page = document.load_page(index)
    raw_words = page.get_text("words")
    text = page.get_text("text").strip()
    has_layer = len(text) >= MIN_TEXT_LAYER_CHARS and len(raw_words) >= MIN_TEXT_LAYER_WORDS

    words: list[dict] = []
    if has_layer:
        for x0, y0, x1, y1, word, *_ in raw_words:
            cleaned = word.strip()
            if not cleaned:
                continue
            words.append(
                {
                    "text": cleaned,
                    # A text layer carries no engine confidence; 100 here means
                    # "read directly from the file", not "verified correct".
                    "confidence": 100.0,
                    "x": int(round(x0 * RENDER_ZOOM)),
                    "y": int(round(y0 * RENDER_ZOOM)),
                    "w": int(round((x1 - x0) * RENDER_ZOOM)),
                    "h": int(round((y1 - y0) * RENDER_ZOOM)),
                }
            )

    return TextLayer(
        has_text_layer=has_layer,
        text=text if has_layer else "",
        words=words,
        width=int(round(page.rect.width * RENDER_ZOOM)),
        height=int(round(page.rect.height * RENDER_ZOOM)),
    )


def render_page(document: pymupdf.Document, index: int, dpi: int = RENDER_DPI) -> np.ndarray:
    page = document.load_page(index)
    zoom = dpi / 72.0
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, pixmap.n
    )
    if pixmap.n == 4:
        return cv2.cvtColor(image, cv2.COLOR_RGBA2BGR)
    if pixmap.n == 1:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    return image.copy()
