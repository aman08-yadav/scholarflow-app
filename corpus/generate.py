"""Generate the synthetic ScholarFlow corpus.

Every person, number and address here is invented. Each page carries a
"SPECIMEN" line so a generated document can never be mistaken for a real one.

For each document we emit three conditions from a single source page:

    clean.pdf    real PDF text layer (tests the no-OCR path)
    scanned.pdf  image-only PDF at 200 dpi with scanner-like noise and skew
    photo.jpg    150 dpi phone photo: perspective, shadow, blur, low light

The reference text for scoring comes from the clean PDF's own text layer, so
the same ground truth is used for all three conditions.
"""

from __future__ import annotations

import argparse
import json
import os
import random
from dataclasses import dataclass, asdict

import cv2
import numpy as np
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.environ.get("SF_FONT_DIR", r"C:\Windows\Fonts")
FONT_FILE = os.environ.get("SF_FONT_FILE", "Nirmala.ttc")

LANGS = ("en", "hi", "pa")
DOC_TYPES = ("marksheet", "aadhaar", "pan", "income")

LABELS = {
    "en": {
        "name": "Name",
        "father": "Father's name",
        "dob": "Date of birth",
        "gender": "Gender",
        "roll": "Roll number",
        "board": "Board",
        "subject": "Subject",
        "marks": "Marks",
        "total": "Total",
        "aadhaar": "Aadhaar number",
        "pan": "PAN",
        "income": "Annual income",
        "cert_no": "Certificate number",
        "issued": "Issued on",
        "male": "Male",
        "female": "Female",
    },
    "hi": {
        "name": "नाम",
        "father": "पिता का नाम",
        "dob": "जन्म तिथि",
        "gender": "लिंग",
        "roll": "रोल नंबर",
        "board": "बोर्ड",
        "subject": "विषय",
        "marks": "अंक",
        "total": "कुल",
        "aadhaar": "आधार संख्या",
        "pan": "पैन",
        "income": "वार्षिक आय",
        "cert_no": "प्रमाण पत्र संख्या",
        "issued": "जारी तिथि",
        "male": "पुरुष",
        "female": "महिला",
    },
    "pa": {
        "name": "ਨਾਮ",
        "father": "ਪਿਤਾ ਦਾ ਨਾਮ",
        "dob": "ਜਨਮ ਤਾਰੀਖ",
        "gender": "ਲਿੰਗ",
        "roll": "ਰੋਲ ਨੰਬਰ",
        "board": "ਬੋਰਡ",
        "subject": "ਵਿਸ਼ਾ",
        "marks": "ਅੰਕ",
        "total": "ਕੁੱਲ",
        "aadhaar": "ਆਧਾਰ ਨੰਬਰ",
        "pan": "ਪੈਨ",
        "income": "ਸਾਲਾਨਾ ਆਮਦਨ",
        "cert_no": "ਸਰਟੀਫਿਕੇਟ ਨੰਬਰ",
        "issued": "ਜਾਰੀ ਤਾਰੀਖ",
        "male": "ਪੁਰਸ਼",
        "female": "ਮਹਿਲਾ",
    },
}

NAMES = {
    "en": ["Aman Kumar", "Priya Nair", "Rohit Verma", "Simran Kaur", "Neha Gupta",
           "Vikram Rao", "Anjali Menon", "Harpreet Singh", "Deepak Yadav", "Kavya Iyer"],
    "hi": ["अमन कुमार", "प्रिया नायर", "रोहित वर्मा", "सिमरन कौर", "नेहा गुप्ता",
           "विक्रम राव", "अंजली मेनन", "हरप्रीत सिंह", "दीपक यादव", "काव्या अय्यर"],
    "pa": ["ਅਮਨ ਕੁਮਾਰ", "ਪ੍ਰਿਆ ਨਾਇਰ", "ਰੋਹਿਤ ਵਰਮਾ", "ਸਿਮਰਨ ਕੌਰ", "ਨੇਹਾ ਗੁਪਤਾ",
           "ਵਿਕਰਮ ਰਾਓ", "ਅੰਜਲੀ ਮੇਨਨ", "ਹਰਪ੍ਰੀਤ ਸਿੰਘ", "ਦੀਪਕ ਯਾਦਵ", "ਕਾਵਿਆ ਅਈਅਰ"],
}

SUBJECTS = {
    "en": ["English", "Mathematics", "Science", "Social Science", "Punjabi"],
    "hi": ["अंग्रेज़ी", "गणित", "विज्ञान", "सामाजिक विज्ञान", "पंजाबी"],
    "pa": ["ਅੰਗਰੇਜ਼ੀ", "ਗਣਿਤ", "ਵਿਗਿਆਨ", "ਸਮਾਜਿਕ ਵਿਗਿਆਨ", "ਪੰਜਾਬੀ"],
}

TITLES = {
    "marksheet": {"en": "Statement of Marks", "hi": "अंक विवरण", "pa": "ਅੰਕ ਵੇਰਵਾ"},
    "aadhaar": {"en": "Identity Card", "hi": "पहचान पत्र", "pa": "ਪਛਾਣ ਪੱਤਰ"},
    "pan": {"en": "Income Tax PAN Card", "hi": "आयकर पैन कार्ड", "pa": "ਆਮਦਨ ਕਰ ਪੈਨ ਕਾਰਡ"},
    "income": {"en": "Income Certificate", "hi": "आय प्रमाण पत्र", "pa": "ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ"},
}


@dataclass
class Document:
    doc_id: str
    doc_type: str
    language: str
    fields: dict[str, str]
    subjects: list[tuple[str, str]] | None = None

    def to_json(self) -> dict:
        data = asdict(self)
        return data


def make_person(rng: random.Random, doc_type: str, language: str, index: int) -> Document:
    name = rng.choice(NAMES[language])
    year = rng.randint(2002, 2007)
    month = rng.randint(1, 12)
    day = rng.randint(1, 28)
    dob = f"{day:02d}/{month:02d}/{year}"
    gender_key = rng.choice(["male", "female"])

    fields: dict[str, str] = {f"label_{gender_key}": ""}

    if doc_type == "marksheet":
        roll = f"{rng.randint(2021, 2025)}/{rng.randint(1000, 9999)}"
        subjects = []
        total = 0
        for subject in SUBJECTS[language]:
            marks = rng.randint(48, 98)
            total += marks
            subjects.append((subject, str(marks)))
        fields.update(
            {
                "name": name,
                "dob": dob,
                "roll": roll,
                "board": "State Board of Secondary Education",
                "total": str(total),
            }
        )
        return Document(f"ms-{language}-{index:03d}", doc_type, language, fields, subjects)

    if doc_type == "aadhaar":
        last4 = f"{rng.randint(1000, 9999)}"
        fields.update(
            {
                "name": name,
                "dob": dob,
                "gender": LABELS[language][gender_key],
                # Only the last four digits are ever rendered or stored.
                "aadhaar_masked": f"XXXX XXXX {last4}",
                "aadhaar_last4": last4,
            }
        )
        return Document(f"ad-{language}-{index:03d}", doc_type, language, fields)

    if doc_type == "pan":
        letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        pan = (
            "".join(rng.choice(letters) for _ in range(5))
            + f"{rng.randint(1000, 9999)}"
            + rng.choice(letters)
        )
        fields.update(
            {
                "name": name,
                "father": rng.choice(NAMES[language]),
                "dob": dob,
                "pan": pan,
            }
        )
        return Document(f"pn-{language}-{index:03d}", doc_type, language, fields)

    income = rng.randrange(60_000, 350_000, 5_000)
    fields.update(
        {
            "name": name,
            "father": rng.choice(NAMES[language]),
            "income": f"{income:,}",
            "cert_no": f"INC/{year}/{rng.randint(10000, 99999)}",
            "issued": f"{day:02d}/{month:02d}/{year + 1}",
        }
    )
    return Document(f"in-{language}-{index:03d}", doc_type, language, fields)


def _row(label: str, value: str) -> str:
    # MuPDF's HTML engine does not honour table column widths: cells collapse
    # and the label prints on top of the value. Plain flowing rows are reliable.
    return f'<p class="row"><span class="lbl">{label}:</span> <span class="val">{value}</span></p>'


def build_html(doc: Document) -> str:
    lang = doc.language
    labels = LABELS[lang]
    f = doc.fields
    title = TITLES[doc.doc_type][lang]

    body_rows = ""
    if doc.doc_type == "marksheet":
        body_rows += _row(labels["name"], f["name"])
        body_rows += _row(labels["roll"], f["roll"])
        body_rows += _row(labels["dob"], f["dob"])
        body_rows += _row(labels["board"], f["board"])
        subject_rows = "".join(
            f'<p class="row sub">{subject} <span class="val">{marks}</span></p>'
            for subject, marks in (doc.subjects or [])
        )
        table = (
            '<p class="section">' + labels["subject"] + " / " + labels["marks"] + "</p>"
            + subject_rows
            + f'<p class="row total">{labels["total"]}: <span class="val">{f["total"]}</span></p>'
        )
    elif doc.doc_type == "aadhaar":
        body_rows += _row(labels["name"], f["name"])
        body_rows += _row(labels["dob"], f["dob"])
        body_rows += _row(labels["gender"], f["gender"])
        body_rows += _row(labels["aadhaar"], f["aadhaar_masked"])
        table = ""
    elif doc.doc_type == "pan":
        body_rows += _row(labels["name"], f["name"])
        body_rows += _row(labels["father"], f["father"])
        body_rows += _row(labels["dob"], f["dob"])
        body_rows += _row(labels["pan"], f["pan"])
        table = ""
    else:
        body_rows += _row(labels["name"], f["name"])
        body_rows += _row(labels["father"], f["father"])
        body_rows += _row(labels["income"], f["income"])
        body_rows += _row(labels["cert_no"], f["cert_no"])
        body_rows += _row(labels["issued"], f["issued"])
        table = ""

    return f"""
<div class="page">
  <div class="head">
    <p class="seal">SF</p>
    <p class="title">{title}</p>
    <p class="office">Office of the Tehsildar · Sample District</p>
  </div>
  <div class="fields">{body_rows}</div>
  <div class="marks">{table}</div>
  <p class="note">SPECIMEN — synthetic data, not a real document</p>
</div>
"""


CSS = """
@font-face { font-family: doc; src: url(%(font)s); }
* { font-family: doc; }
.page { color: #101820; }
.head { border-bottom: 2px solid #101820; padding-bottom: 12px; margin-bottom: 22px; }
.seal { font-size: 12pt; letter-spacing: 2px; color: #c3451f; border: 1.5px solid #c3451f;
        padding: 5px 9px; margin: 0 0 12px 0; }
.title { font-size: 21pt; margin: 0 0 4px 0; }
.office { font-size: 10pt; color: #45536b; margin: 0; }
.fields { margin-bottom: 18px; }
.row { font-size: 12.5pt; margin: 0 0 10px 0; padding-bottom: 6px;
       border-bottom: 0.6px solid #d9d0c1; }
.lbl { color: #45536b; }
.val { font-weight: bold; }
.section { font-size: 11pt; color: #45536b; margin: 22px 0 10px 0;
           border-bottom: 1px solid #101820; padding-bottom: 5px; }
.sub { font-size: 12pt; }
.total { font-weight: bold; border-top: 1.4px solid #101820; padding-top: 6px; }
.note { margin-top: 30px; font-size: 9pt; color: #7a8699; letter-spacing: 0.4px; }
"""


def write_clean_pdf(html: str, out_path: str) -> None:
    archive = pymupdf.Archive(FONT_DIR)
    css = CSS % {"font": FONT_FILE}
    story = pymupdf.Story(html=html, user_css=css, archive=archive)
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


def _render(pdf_path: str, dpi: int) -> np.ndarray:
    document = pymupdf.open(pdf_path)
    pixmap = document[0].get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB)
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, 3
    ).copy()
    document.close()
    return image


def write_scanned_pdf(image: np.ndarray, out_path: str, rng: random.Random) -> None:
    """Scanner-like: near-grey paper, faint skew, sensor noise, JPEG artefacts."""
    # random.Random has no gaussian sampler; numpy does, seeded from the same
    # deterministic stream so a given document always degrades identically.
    noise_rng = np.random.default_rng(rng.randrange(2**31))
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    angle = rng.uniform(-0.8, 0.8)
    height, width = gray.shape
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    gray = cv2.warpAffine(
        gray, matrix, (width, height), flags=cv2.INTER_LINEAR, borderValue=250
    )
    noise = noise_rng.normal(0, 4.5, gray.shape)
    gray = np.clip(gray.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    gray = cv2.GaussianBlur(gray, (3, 3), 0.4)

    # Paper is not pure white; a scanner adds a slight tone.
    paper = np.full_like(gray, 248)
    gray = cv2.min(gray, paper)

    ok, encoded = cv2.imencode(".jpg", gray, [int(cv2.IMWRITE_JPEG_QUALITY), 72])
    if not ok:
        raise RuntimeError("could not encode scanned page")

    document = pymupdf.open()
    page = document.new_page(width=595, height=842)
    page.insert_image(pymupdf.Rect(0, 0, 595, 842), stream=encoded.tobytes())
    document.save(out_path)
    document.close()


def write_photo(image: np.ndarray, out_path: str, rng: random.Random) -> None:
    """Phone photo: tilted, uneven light, motion blur, low brightness, noise."""
    noise_rng = np.random.default_rng(rng.randrange(2**31))
    height, width = image.shape[:2]

    # A phone is rarely square to the page: nudge each corner a little.
    def jitter(value: int, span: int) -> float:
        return float(value + rng.uniform(-span, span))

    src = np.float32(
        [[0, 0], [width, 0], [width, height], [0, height]]
    )
    dst = np.float32(
        [
            [jitter(0, 26), jitter(0, 26)],
            [jitter(width, 26), jitter(0, 20)],
            [jitter(width, 20), jitter(height, 26)],
            [jitter(0, 20), jitter(height, 20)],
        ]
    )
    matrix = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(
        image, matrix, (width, height), flags=cv2.INTER_LINEAR, borderValue=(240, 238, 232)
    )

    angle = rng.uniform(-4.5, 4.5)
    rotation = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    warped = cv2.warpAffine(
        warped,
        rotation,
        (width, height),
        flags=cv2.INTER_LINEAR,
        borderValue=(234, 231, 224),
    )

    # Soft shadow falling across one corner.
    gradient = np.tile(np.linspace(0.55, 1.0, width), (height, 1)).astype(np.float32)
    if rng.random() < 0.5:
        gradient = gradient.T
        gradient = cv2.resize(gradient, (width, height))
    warped = np.clip(warped.astype(np.float32) * gradient[..., None], 0, 255).astype(np.uint8)

    if rng.random() < 0.6:
        kernel = rng.choice([3, 5, 7])
        warped = cv2.GaussianBlur(warped, (kernel, kernel), 0)

    factor = rng.uniform(0.62, 0.95)
    warped = np.clip(warped.astype(np.float32) * factor, 0, 255).astype(np.uint8)

    noise = noise_rng.normal(0, rng.uniform(3, 9), warped.shape)
    warped = np.clip(warped.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    ok, encoded = cv2.imencode(".jpg", warped, [int(cv2.IMWRITE_JPEG_QUALITY), 62])
    if not ok:
        raise RuntimeError("could not encode photo")
    with open(out_path, "wb") as handle:
        handle.write(encoded.tobytes())


def clean_text(pdf_path: str) -> str:
    document = pymupdf.open(pdf_path)
    text = "\n".join(page.get_text() for page in document)
    document.close()
    return text.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-combo", type=int, default=13, help="documents per type per language")
    parser.add_argument("--out", default=os.path.join(HERE, "out"))
    parser.add_argument("--seed", type=int, default=20261208)
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    manifest_path = os.path.join(args.out, "manifest.jsonl")

    written = 0
    with open(manifest_path, "w", encoding="utf-8") as manifest:
        for doc_type in DOC_TYPES:
            for language in LANGS:
                for index in range(args.per_combo):
                    rng = random.Random(f"{args.seed}-{doc_type}-{language}-{index}")
                    doc = make_person(rng, doc_type, language, index)
                    folder = os.path.join(args.out, doc.doc_id)
                    os.makedirs(folder, exist_ok=True)

                    clean = os.path.join(folder, "clean.pdf")
                    scanned = os.path.join(folder, "scanned.pdf")
                    photo = os.path.join(folder, "photo.jpg")

                    write_clean_pdf(build_html(doc), clean)
                    written += 1

                    if index % 2 == 0:
                        # Render half at 200 dpi and half at 150 dpi so the
                        # corpus includes both a good scan and a weak one.
                        dpi = 200 if index % 4 == 0 else 150
                        source = _render(clean, dpi)
                        write_scanned_pdf(source, scanned, rng)
                        write_photo(source, photo, rng)
                    else:
                        # Odd indices get every condition too: variety in the
                        # degradation, not a smaller corpus.
                        source = _render(clean, 200)
                        write_scanned_pdf(source, scanned, rng)
                        write_photo(source, photo, rng)

                    truth = doc.to_json()
                    truth["reference_text"] = clean_text(clean)
                    truth["files"] = {
                        "clean": os.path.relpath(clean, args.out),
                        "scanned": os.path.relpath(scanned, args.out),
                        "photo": os.path.relpath(photo, args.out),
                    }
                    with open(os.path.join(folder, "truth.json"), "w", encoding="utf-8") as handle:
                        json.dump(truth, handle, ensure_ascii=False, indent=2)

                    manifest.write(json.dumps(truth, ensure_ascii=False) + "\n")

    print(f"documents: {written}")
    print(f"files: {written * 3}")
    print(f"manifest: {manifest_path}")


if __name__ == "__main__":
    main()
