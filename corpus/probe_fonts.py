"""Probe what this machine can actually render.

Run before generating the corpus: if Devanagari or Gurmukhi shaping is wrong,
every Hindi and Punjabi document in the corpus would be misleading.
"""

from __future__ import annotations

import os
import sys

import pymupdf
from PIL import Image, ImageDraw, ImageFont, features

OUT = os.path.join(os.path.dirname(__file__), "probe")
os.makedirs(OUT, exist_ok=True)

SAMPLES = {
    "hi": "नाम: अमन कुमार  जन्म तिथि: 12/04/2004  आय: ₹1,20,000",
    "pa": "ਨਾਮ: ਅਮਨ ਕੁਮਾਰ  ਜਨਮ ਤਾਰੀਖ: 12/04/2004  ਆਮਦਨ: ₹1,20,000",
    "en": "Name: Aman Kumar  DOB: 12/04/2004  Income: 1,20,000",
}

candidates = [
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\Nirmala.ttf",
]

print("Pillow:", Image.__version__)
print("raqm available:", features.check("raqm"))
print("libimagequant:", features.check("libimagequant"))

font_path = next((path for path in candidates if os.path.exists(path)), None)
print("font:", font_path)

if not font_path:
    print("NO INDIC FONT FOUND")
    sys.exit(1)

# --- Pillow rendering -------------------------------------------------------
canvas = Image.new("RGB", (1400, 420), "white")
draw = ImageDraw.Draw(canvas)
y = 30
for index, (code, text) in enumerate(SAMPLES.items()):
    try:
        font = ImageFont.truetype(
            font_path, 44, index=0, layout_engine=ImageFont.Layout.RAQM
        )
    except Exception as exc:  # noqa: BLE001
        print(f"pillow {code} failed: {exc}")
        continue
    draw.text((40, y), text, font=font, fill="black")
    label = ImageFont.truetype(font_path, 20, index=0)
    draw.text((40, y - 22), f"{code}", font=label, fill="gray")
    y += 120

pillow_out = os.path.join(OUT, "pillow_indic.png")
canvas.save(pillow_out)
print("pillow sample:", pillow_out)

# --- PyMuPDF: real text layer with HTML + embedded font ---------------------
html = """
<div style="font-family: doc; font-size: 19pt;">
  <p>नाम: अमन कुमार जन्म तिथि: 12/04/2004</p>
  <p>ਨਾਮ: ਅਮਨ ਕੁਮਾਰ ਜਨਮ ਤਾਰੀਖ: 12/04/2004</p>
  <p>Name: Aman Kumar DOB: 12/04/2004</p>
</div>
"""
css = f"@font-face {{ font-family: doc; src: url(Nirmala.ttc); }}"
try:
    archive = pymupdf.Archive(os.path.dirname(font_path))
    story = pymupdf.Story(html=html, user_css=css, archive=archive)
    writer = pymupdf.DocumentWriter(os.path.join(OUT, "story_indic.pdf"))
    device = writer.begin_page(pymupdf.Rect(0, 0, 595, 420))
    more, _ = story.place(pymupdf.Rect(40, 40, 560, 380))
    story.draw(device)
    writer.end_page()
    writer.close()
    doc = pymupdf.open(os.path.join(OUT, "story_indic.pdf"))
    extracted = doc[0].get_text()
    print("pymupdf story PDF written")
    print("text layer chars:", len(extracted.strip()))
    print("contains hindi word:", "अमन" in extracted)
    print("contains punjabi word:", "ਅਮਨ" in extracted)
    doc.close()
except Exception as exc:  # noqa: BLE001
    print("pymupdf story failed:", repr(exc))
