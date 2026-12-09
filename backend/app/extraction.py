"""Turn OCR output into named fields with provenance.

Every value keeps the document it came from, the page, the word box, and the
engine confidence of the words that produced it. A field with no evidence is not
invented: it is simply absent, and the rule that needs it returns UNKNOWN.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .rules.operators import to_date, to_number

INCOME_MONTHLY_HINTS = ("per month", "monthly", "मासिक", "ਪ੍ਰਤੀ ਮਹੀਨਾ", "ਮਹੀਨਾਵਾਰ")

LABELS: dict[str, tuple[str, ...]] = {
    "name": ("name", "नाम", "ਨਾਮ"),
    "father": ("father's name", "fathers name", "father", "पिता का नाम", "ਪਿਤਾ ਦਾ ਨਾਮ"),
    "dob": ("date of birth", "dob", "जन्म तिथि", "ਜਨਮ ਤਾਰੀਖ"),
    "income": ("annual income", "monthly income", "income", "वार्षिक आय", "आय", "ਸਾਲਾਨਾ ਆਮਦਨ"),
    "issued": ("issued on", "date of issue", "जारी तिथि", "ਜਾਰੀ ਤਾਰੀਖ"),
    "valid_until": ("valid until", "valid till", "valid upto", "वैधता", "ਮਾਨਤਾ"),
    "aadhaar": ("aadhaar number", "aadhaar", "आधार संख्या", "ਆਧਾਰ ਨੰਬਰ"),
    "pan": ("pan", "पैन", "ਪੈਨ"),
    "roll": ("roll number", "roll no", "रोल नंबर", "ਰੋਲ ਨੰਬਰ"),
    "total": ("total", "कुल", "ਕੁੱਲ"),
    "board": ("board", "बोर्ड", "ਬੋਰਡ"),
    "category": ("category", "श्रेणी", "ਸ਼੍ਰੇਣੀ"),
    "gender": ("gender", "लिंग", "ਲਿੰਗ"),
    "state": ("state", "राज्य", "ਸੂਬਾ"),
    "course_level": ("course", "course level", "पाठ्यक्रम", "ਕੋਰਸ"),
    "year_of_passing": ("year of passing", "passing year", "उत्तीर्ण वर्ष", "ਪਾਸ ਹੋਣ ਦਾ ਸਾਲ"),
}

TITLE_HINTS: dict[str, tuple[str, ...]] = {
    "marksheet": ("statement of marks", "marksheet", "mark sheet", "अंक विवरण", "ਅੰਕ ਵੇਰਵਾ"),
    "aadhaar": ("identity card", "aadhaar", "आधार", "पहचान पत्र", "ਪਛਾਣ ਪੱਤਰ"),
    "pan": ("income tax pan", "pan card", "पैन कार्ड", "ਪੈਨ ਕਾਰਡ"),
    "income_certificate": ("income certificate", "आय प्रमाण पत्र", "ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ"),
    "category_certificate": ("category certificate", "caste certificate", "श्रेणी प्रमाण पत्र"),
}

CATEGORY_WORDS = {
    "sc": "SC",
    "scheduled caste": "SC",
    "st": "ST",
    "scheduled tribe": "ST",
    "obc": "OBC",
    "other backward": "OBC",
    "ews": "EWS",
    "economically weaker": "EWS",
    "general": "GENERAL",
}

GENDER_WORDS = {
    "male": "M",
    "m": "M",
    "पुरुष": "M",
    "ਪੁਰਸ਼": "M",
    "female": "F",
    "f": "F",
    "महिला": "F",
    "स्त्री": "F",
    "ਮਹਿਲਾ": "F",
    "other": "O",
}


@dataclass
class FieldValue:
    field: str
    value: Any
    raw: str
    confidence: float
    page: int
    bbox: tuple[int, int, int, int] | None
    doc_type: str
    doc_id: str
    status: str = "EXTRACTED"
    note: str | None = None

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "value": self.value,
            "raw": self.raw,
            "confidence": round(self.confidence, 2),
            "page": self.page,
            "bbox": list(self.bbox) if self.bbox else None,
            "doc_type": self.doc_type,
            "doc_id": self.doc_id,
            "status": self.status,
            "note": self.note,
        }


@dataclass
class DocFacts:
    doc_id: str
    doc_type: str
    type_confidence: float
    fields: dict[str, FieldValue] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    text: str = ""

    def to_dict(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "doc_type": self.doc_type,
            "type_confidence": round(self.type_confidence, 2),
            "issues": self.issues,
            "fields": {name: value.to_dict() for name, value in self.fields.items()},
        }


def _norm(text: str) -> str:
    return " ".join(text.replace("\u00a0", " ").split())


def classify(text: str) -> tuple[str, float, list[str]]:
    """Best guess at the document type, with the words that decided it."""
    lowered = _norm(text).lower()
    scores: dict[str, float] = {}
    for doc_type, hints in TITLE_HINTS.items():
        hits = sum(1 for hint in hints if hint in lowered)
        if hits:
            scores[doc_type] = 0.55 + 0.2 * min(hits, 3)
    # A marksheet also carries subject rows and a total; those make it recognisable
    # even when the heading is unreadable.
    if re.search(r"\b(total|कुल|ਕੁੱਲ)\b", lowered) and re.search(r"\d{2,3}", lowered):
        scores["marksheet"] = max(scores.get("marksheet", 0.0), 0.6)

    if not scores:
        return "unknown", 0.0, []
    best = max(scores, key=lambda key: scores[key])
    words = [hint for hint in TITLE_HINTS[best] if hint in lowered][:2]
    return best, min(scores[best], 0.95), words


def _words_with_confidence(text: str, words: list[dict]) -> dict[str, tuple[float, tuple[int, int, int, int] | None]]:
    """Map each word to (confidence, box), for measuring a value's evidence."""
    table: dict[str, list[tuple[float, tuple[int, int, int, int] | None]]] = {}
    for word in words:
        token = _norm(str(word.get("text", ""))).lower()
        if not token:
            continue
        box = (
            int(word.get("x", 0)),
            int(word.get("y", 0)),
            int(word.get("w", 0)),
            int(word.get("h", 0)),
        )
        table.setdefault(token, []).append((float(word.get("confidence", 0.0)), box))
    merged: dict[str, tuple[float, tuple[int, int, int, int] | None]] = {}
    for token, entries in table.items():
        confidence = sum(entry[0] for entry in entries) / len(entries)
        boxes = [entry[1] for entry in entries if entry[1]]
        box = None
        if boxes:
            x0 = min(box[0] for box in boxes)
            y0 = min(box[1] for box in boxes)
            x1 = max(box[0] + box[2] for box in boxes)
            y1 = max(box[1] + box[3] for box in boxes)
            box = (x0, y0, x1 - x0, y1 - y0)
        merged[token] = (confidence, box)
    return merged


def _evidence(
    value_text: str, word_table: dict[str, tuple[float, tuple[int, int, int, int] | None]], fallback: float
) -> tuple[float, tuple[int, int, int, int] | None]:
    tokens = [_norm(token).lower() for token in value_text.split() if _norm(token)]
    hits = [word_table[token] for token in tokens if token in word_table]
    if not hits:
        return fallback, None
    scores = [hit[0] for hit in hits]
    # The weakest word decides: one misread digit spoils the value.
    boxes = [hit[1] for hit in hits if hit[1]]
    box = None
    if boxes:
        x0 = min(box[0] for box in boxes)
        y0 = min(box[1] for box in boxes)
        x1 = max(box[0] + box[2] for box in boxes)
        y1 = max(box[1] + box[3] for box in boxes)
        box = (x0, y0, x1 - x0, y1 - y0)
    return min(scores), box


def _label_line(lines: list[str], labels: tuple[str, ...], exclude: tuple[str, ...] = ()) -> tuple[str, str] | None:
    """Find 'Label: value' and return (label, value). Longest label wins.

    A label followed by a colon is trusted first. Without that pass, the heading
    'Income Tax PAN Card' would win over the line 'PAN: ABCDE1234F' and read
    'Card' as the number.
    """
    ordered = sorted(labels, key=len, reverse=True)
    # Word boundaries matter: without them 'state' matches inside 'Statement'
    # and reads 'ment of Marks' as a state name.
    patterns = [
        (label, re.compile(rf"(?<!\w){re.escape(label)}(?!\w)", re.IGNORECASE))
        for label in ordered
    ]
    for require_colon in (True, False):
        for line in lines:
            lowered = line.lower()
            if any(word in lowered for word in exclude):
                continue
            for label, pattern in patterns:
                match = pattern.search(line)
                if match is None:
                    continue
                remainder = line[match.end() :]
                if require_colon:
                    stripped = remainder.lstrip(" ")
                    if not stripped.startswith((":", ".", "-", "–", "—")):
                        continue
                    remainder = stripped
                remainder = remainder.lstrip(" :.-–—")
                if remainder.strip():
                    return label, _norm(remainder)
    return None


def _subject_rows(lines: list[str], labels: tuple[str, ...]) -> list[tuple[str, int]]:
    rows: list[tuple[str, int]] = []
    for line in lines:
        if any(word in line.lower() for word in labels):
            continue
        match = re.match(r"^([^\d:]{2,40}?)\s*:?\s+(\d{1,3})$", line.strip())
        if match:
            subject = _norm(match.group(1))
            marks = int(match.group(2))
            if 0 <= marks <= 100 and not any(key in subject.lower() for key in ("total", "कुल", "ਕੁੱਲ")):
                rows.append((subject, marks))
    return rows


def extract(
    text: str,
    words: list[dict],
    *,
    doc_id: str,
    page: int = 0,
    page_confidence: float = 0.0,
    doc_type: str | None = None,
    doc_issues: list[str] | None = None,
) -> DocFacts:
    """Read fields out of one page of OCR text.

    `doc_type` may be supplied when the caller already knows it; otherwise it is
    guessed from the page heading.
    """
    clean = _norm(text)
    # PyMuPDF writes non-breaking spaces into its text layer, so each line is
    # normalised before any label is matched.
    lines = [_norm(line) for line in text.splitlines() if line.strip()]
    guessed, type_confidence, _hints = classify(clean)
    resolved_type = doc_type or guessed
    if doc_type:
        type_confidence = max(type_confidence, 0.9)

    table = _words_with_confidence(clean, words)
    facts = DocFacts(
        doc_id=doc_id,
        doc_type=resolved_type,
        type_confidence=type_confidence,
        issues=list(doc_issues or []),
        text=clean,
    )

    def put(name: str, raw_value: str, value: Any, note: str | None = None) -> None:
        confidence, box = _evidence(raw_value, table, page_confidence)
        facts.fields[name] = FieldValue(
            field=name,
            value=value,
            raw=raw_value,
            confidence=confidence,
            page=page,
            bbox=box,
            doc_type=resolved_type,
            doc_id=doc_id,
            note=note,
        )

    found = _label_line(lines, LABELS["father"])
    if found:
        put("guardian_name", found[1], found[1])

    found = _label_line(lines, LABELS["name"], exclude=("father", "पिता", "ਪਿਤਾ"))
    if found:
        put("name", found[1], found[1])

    found = _label_line(lines, LABELS["dob"])
    if found:
        parsed = to_date(found[1])
        if parsed:
            put("dob", found[1], parsed.isoformat(), None)
        else:
            facts.issues.append(f"date of birth not understood: {found[1]!r}")

    found = _label_line(lines, LABELS["issued"])
    if found:
        parsed = to_date(found[1])
        if parsed:
            put("issue_date", found[1], parsed.isoformat())
        else:
            facts.issues.append(f"issue date not understood: {found[1]!r}")

    found = _label_line(lines, LABELS["valid_until"])
    if found:
        parsed = to_date(found[1])
        if parsed:
            put("valid_until", found[1], parsed.isoformat())

    found = _label_line(lines, LABELS["income"])
    if found:
        amount = to_number(found[1])
        if amount is None:
            facts.issues.append(f"income not understood: {found[1]!r}")
        else:
            # The period may sit in the label ('Monthly income') or in the value
            # ('20,000 per month'), so both halves are searched.
            label_and_value = f"{found[0]} {found[1]}".lower()
            monthly = any(hint in label_and_value for hint in INCOME_MONTHLY_HINTS)
            put("income", found[1], amount, "monthly" if monthly else "annual")
            put(
                "annual_income",
                found[1],
                amount * 12 if monthly else amount,
                "converted from a monthly figure" if monthly else None,
            )

    found = _label_line(lines, LABELS["aadhaar"])
    if found:
        digits = re.sub(r"\D", "", found[1])
        if len(digits) >= 4:
            put("aadhaar_last4", found[1], digits[-4:])

    found = _label_line(lines, LABELS["pan"])
    if found:
        match = re.search(r"[A-Z]{5}\d{4}[A-Z]", found[1].upper())
        if match:
            put("pan", found[1], match.group(0))

    found = _label_line(lines, LABELS["category"])
    if found:
        lowered = found[1].lower()
        for word, code in sorted(CATEGORY_WORDS.items(), key=lambda item: len(item[0]), reverse=True):
            if word in lowered:
                put("category", found[1], code)
                break

    found = _label_line(lines, LABELS["gender"])
    if found:
        lowered = found[1].lower().strip(" .,")
        code = GENDER_WORDS.get(lowered) or next(
            (value for word, value in GENDER_WORDS.items() if word in lowered), None
        )
        if code:
            put("gender", found[1], code)

    # 'State Board of Secondary Education' is an authority, not a domicile.
    found = _label_line(lines, LABELS["state"], exclude=("board", "education"))
    if found:
        put("state", found[1], found[1])

    found = _label_line(lines, LABELS["course_level"])
    if found:
        put("course_level", found[1], found[1])

    found = _label_line(lines, LABELS["year_of_passing"])
    if found:
        year = to_number(found[1])
        if year:
            put("year_of_passing", found[1], int(year))

    found = _label_line(lines, LABELS["roll"])
    if found:
        put("roll", found[1], found[1])

    if resolved_type == "marksheet":
        rows = _subject_rows(lines, labels=LABELS["name"] + LABELS["dob"] + LABELS["board"])
        found = _label_line(lines, LABELS["total"])
        printed_total = to_number(found[1]) if found else None
        if rows:
            marks = [marks for _subject, marks in rows]
            recomputed_total = sum(marks)
            percentage = recomputed_total / (len(marks) * 100) * 100
            put("subject_marks", "; ".join(f"{name}={score}" for name, score in rows), [m for _n, m in rows])
            put("total", found[1] if found else str(recomputed_total), printed_total if printed_total else recomputed_total)
            put("percentage", f"{percentage:.2f}", round(percentage, 2))
            put("total_recomputed", str(recomputed_total), recomputed_total)
            if printed_total is not None and abs(printed_total - recomputed_total) > 0.001:
                facts.issues.append(
                    f"printed total {printed_total:.0f} differs from the sum of subject marks "
                    f"{recomputed_total}"
                )
        else:
            found_pct = _label_line(lines, ("percentage", "प्रतिशत", "ਪ੍ਰਤੀਸ਼ਤ"))
            if found_pct:
                value = to_number(found_pct[1])
                if value is not None:
                    put("percentage", found_pct[1], round(value, 2))
            elif printed_total is not None:
                facts.issues.append("marksheet has a total but no subject rows to check it against")

    found = _label_line(lines, ("cgpa", "सीजीपीए", "ਸੀਜੀਪੀਏ"))
    if found:
        value = to_number(found[1])
        if value is not None:
            put("cgpa", found[1], round(value, 2))

    return facts
