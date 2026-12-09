"""Build three synthetic applicants for the live eligibility check.

Every name and number here is invented. The pages are rendered as real PDFs, and
applicant C's income certificate is also written as a deliberately blurred photo
so the low-confidence path can be exercised with a real file.

Usage: python tools/make_applicants.py --out fixtures/applicants
"""

from __future__ import annotations

import argparse
import os

import cv2
import numpy as np
import pymupdf

FONT_DIR = os.environ.get("SF_FONT_DIR", r"C:\Windows\Fonts")
FONT_FILE = os.environ.get("SF_FONT_FILE", "Nirmala.ttc")

APPLICANTS = {
    "applicant-a": {
        "name": "Aman Kumar",
        "father": "Deepak Yadav",
        "dob": "14/03/2005",
        "gender": "Male",
        "state": "Punjab",
        "income": "1,80,000",
        "issued": "10/02/2026",
        "subjects": [("English", 68), ("Mathematics", 74), ("Science", 81), ("Social Science", 76), ("Punjabi", 88)],
        "year_of_passing": "2025",
        "aadhaar": "XXXX XXXX 4321",
    },
    "applicant-b": {
        "name": "Simran Kaur",
        "father": "Harpreet Singh",
        "dob": "02/09/2007",
        "gender": "Female",
        "state": "Punjab",
        "income": "3,00,000",
        "issued": "04/04/2026",
        "subjects": [("English", 72), ("Mathematics", 66), ("Science", 70), ("Social Science", 74), ("Punjabi", 79)],
        "year_of_passing": "2025",
        "aadhaar": "XXXX XXXX 8765",
    },
    "applicant-c": {
        "name": "Harpreet Singh",
        "father": "Balwinder Singh",
        "dob": "21/11/2004",
        "gender": "Male",
        "state": "Punjab",
        "income": "2,00,000",
        "issued": "15/01/2026",
        "subjects": [("English", 64), ("Mathematics", 71), ("Science", 69), ("Social Science", 73), ("Punjabi", 82)],
        "year_of_passing": "2025",
        "aadhaar": "XXXX XXXX 2468",
    },
}

CSS = """
@font-face { font-family: doc; src: url(%(font)s); }
* { font-family: doc; }
.page { color: #101820; }
.head { border-bottom: 2px solid #101820; padding-bottom: 10px; margin-bottom: 18px; }
.title { font-size: 20pt; margin: 0 0 4px 0; }
.office { font-size: 10pt; color: #45536b; margin: 0; }
.row { font-size: 12.5pt; margin: 0 0 9px 0; padding-bottom: 5px; border-bottom: 0.6px solid #d9d0c1; }
.lbl { color: #45536b; }
.section { font-size: 11pt; color: #45536b; margin: 18px 0 8px 0; border-bottom: 1px solid #101820; padding-bottom: 4px; }
.total { font-weight: bold; border-top: 1.4px solid #101820; padding-top: 5px; }
.note { margin-top: 26px; font-size: 9pt; color: #7a8699; }
"""


def row(label: str, value: str) -> str:
    return f'<p class="row"><span class="lbl">{label}:</span> {value}</p>'


def marksheet_html(person: dict) -> str:
    rows = "".join(row(f"{name}", str(marks)) for name, marks in person["subjects"])
    total = sum(marks for _name, marks in person["subjects"])
    return f"""
<div class="page">
  <div class="head">
    <p class="title">Statement of Marks</p>
    <p class="office">State Board of Secondary Education</p>
  </div>
  {row("Name", person["name"])}
  {row("Roll number", "2025/4417")}
  {row("Date of birth", person["dob"])}
  {row("Year of passing", person["year_of_passing"])}
  <p class="section">Subject / Marks</p>
  {rows}
  <p class="row total">Total: {total}</p>
  <p class="note">SPECIMEN — synthetic data, not a real document</p>
</div>
"""


def income_html(person: dict) -> str:
    return f"""
<div class="page">
  <div class="head">
    <p class="title">Income Certificate</p>
    <p class="office">Office of the Tehsildar · Sample District</p>
  </div>
  {row("Name", person["name"])}
  {row("Father's name", person["father"])}
  {row("Annual income", person["income"])}
  {row("Certificate number", "INC/2026/58301")}
  {row("Issued on", person["issued"])}
  <p class="note">SPECIMEN — synthetic data, not a real document</p>
</div>
"""


def identity_html(person: dict) -> str:
    return f"""
<div class="page">
  <div class="head">
    <p class="title">Identity Card</p>
    <p class="office">Sample District Administration</p>
  </div>
  {row("Name", person["name"])}
  {row("Date of birth", person["dob"])}
  {row("Gender", person["gender"])}
  {row("State", person["state"])}
  {row("Aadhaar number", person["aadhaar"])}
  <p class="note">SPECIMEN — synthetic data, not a real document</p>
</div>
"""


def write_pdf(html: str, out_path: str) -> None:
    story = pymupdf.Story(html=html, user_css=CSS % {"font": FONT_FILE}, archive=pymupdf.Archive(FONT_DIR))
    writer = pymupdf.DocumentWriter(out_path)
    page_rect = pymupdf.paper_rect("a4")
    where = page_rect + (45, 50, -45, -50)
    more = 1
    while more:
        device = writer.begin_page(page_rect)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
    writer.close()


def blur_pdf(pdf_path: str, out_path: str, sigma: float = 4.2) -> None:
    document = pymupdf.open(pdf_path)
    pixmap = document[0].get_pixmap(dpi=170)
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, 3)
    image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR).copy()
    document.close()
    image = cv2.GaussianBlur(image, (0, 0), sigmaX=sigma, sigmaY=sigma)
    image = np.clip(image.astype(np.float32) * 0.75, 0, 255).astype(np.uint8)
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
    if not ok:
        raise RuntimeError("could not encode the blurred photo")
    with open(out_path, "wb") as handle:
        handle.write(encoded.tobytes())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="fixtures/applicants")
    args = parser.parse_args()

    for applicant_id, person in APPLICANTS.items():
        folder = os.path.join(args.out, applicant_id)
        os.makedirs(folder, exist_ok=True)
        write_pdf(marksheet_html(person), os.path.join(folder, "marksheet.pdf"))
        write_pdf(income_html(person), os.path.join(folder, "income.pdf"))
        write_pdf(identity_html(person), os.path.join(folder, "identity.pdf"))
        if applicant_id == "applicant-c":
            blur_pdf(os.path.join(folder, "income.pdf"), os.path.join(folder, "income-blurred.jpg"))
        print(f"{applicant_id}: {sorted(os.listdir(folder))}")


if __name__ == "__main__":
    main()
