"""PDF report for one eligibility evaluation.

The report is built with PyMuPDF, which is already a dependency, so producing it
costs nothing extra. It uses a Latin font: a Hindi or Punjabi name is shown as
the value the engine read only where Latin characters exist, and the report says
so instead of printing a broken word.
"""

from __future__ import annotations

import textwrap
from datetime import datetime

import pymupdf

PAGE_WIDTH, PAGE_HEIGHT = 595, 842
MARGIN = 42
BODY_FONT = "helv"
BOLD_FONT = "hebo"
MONO_FONT = "cour"


def _latin(text: object) -> tuple[str, bool]:
    raw = str(text)
    cleaned = []
    replaced = False
    for char in raw:
        if ord(char) < 0x2500:
            cleaned.append(char)
        else:
            cleaned.append("?")
            replaced = True
    return "".join(cleaned), replaced


class _Page:
    def __init__(self, document: pymupdf.Document) -> None:
        self.document = document
        self.page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        self.y = MARGIN

    def ensure(self, needed: float) -> None:
        if self.y + needed > PAGE_HEIGHT - MARGIN:
            self.page = self.document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
            self.y = MARGIN

    def text(self, value: str, size: float = 10, font: str = BODY_FONT, gap: float = 4) -> None:
        safe, _ = _latin(value)
        for line in safe.splitlines() or [""]:
            for wrapped in textwrap.wrap(line, width=int((PAGE_WIDTH - 2 * MARGIN) / (size * 0.52))) or [""]:
                self.ensure(size + gap)
                self.page.insert_text((MARGIN, self.y + size), wrapped, fontsize=size, fontname=font)
                self.y += size + gap

    def rule(self) -> None:
        self.ensure(10)
        self.page.draw_line(
            (MARGIN, self.y + 2), (PAGE_WIDTH - MARGIN, self.y + 2), color=(0.75, 0.73, 0.68)
        )
        self.y += 9


def evaluation_pdf(evaluation: dict, application_id: str) -> bytes:
    document = pymupdf.open()
    page = _Page(document)
    replaced_any = False

    scheme = evaluation.get("scheme", {})
    page.text("ScholarFlow eligibility report", size=17, font=BOLD_FONT, gap=8)
    page.text(f"Application: {application_id}   Generated: {datetime.now():%d %b %Y %H:%M}")
    page.text(f"Scheme: {scheme.get('name')} (version {scheme.get('version')})", size=11)
    page.text(f"Label: {scheme.get('label')}", size=9)
    page.rule()

    outcome = evaluation.get("outcome", "NEEDS_REVIEW")
    page.text(f"Result: {outcome.replace('_', ' ')}", size=14, font=BOLD_FONT, gap=6)
    if evaluation.get("score"):
        page.text(f"Ranking score: {evaluation['score']} of 100 (soft rules only)")
    page.text(
        "This is not a decision. A person reviews every application and gives a reason."
    )
    page.rule()

    page.text("Conditions", size=12, font=BOLD_FONT, gap=6)
    header = f"{'Rule':<26}{'Value':<14}{'Source':<18}{'Conf':<6}{'Result'}"
    page.text(header, size=8, font=MONO_FONT)
    for rule in evaluation.get("rules", []):
        value = rule.get("value")
        value_text, replaced = _latin(value) if value is not None else "-"
        replaced_any = replaced_any or replaced
        source, replaced = _latin(rule.get("value_source") or rule.get("source_doc") or "-")
        replaced_any = replaced_any or replaced
        confidence = rule.get("confidence")
        line = (
            f"{rule.get('rule_id', '')[:25]:<26}"
            f"{str(value_text)[:13]:<14}"
            f"{str(source)[:17]:<18}"
            f"{(f'{confidence:.0f}%' if confidence is not None else '-'):<6}"
            f"{rule.get('result')}"
        )
        page.text(line, size=8, font=MONO_FONT, gap=2)
        page.text(f"    {rule.get('description')}", size=8, gap=1)
        if rule.get("reason"):
            page.text(f"    reason: {rule.get('reason')}", size=7.5, gap=2)
        if rule.get("delta"):
            page.text(f"    off {rule.get('delta')}", size=7.5, gap=2)
    page.rule()

    consistency = evaluation.get("consistency") or {}
    page.text(f"Cross-document identity: {consistency.get('status', 'UNKNOWN')}", size=10, font=BOLD_FONT, gap=4)
    if consistency.get("name_score") is not None:
        page.text(f"Lowest name similarity: {consistency['name_score']:.2f} (gate {consistency.get('threshold')})")
    if consistency.get("dob_match") is not None:
        page.text(f"Date of birth agrees: {'yes' if consistency['dob_match'] else 'no'}")
    for issue in consistency.get("issues") or []:
        page.text(f"- {issue}", size=9)
    page.rule()

    page.text("What would change this result", size=12, font=BOLD_FONT, gap=4)
    changes = evaluation.get("what_would_change") or []
    if not changes:
        page.text("Nothing on this list: every hard condition passed on well-read values.")
    for item in changes:
        page.text(f"- {item}", size=9)
    page.rule()

    page.text(evaluation.get("disclaimer", ""), size=8)
    page.text(
        "Thresholds are sample values for demonstration. Replace them with the official "
        "scheme guidelines before any real use.",
        size=8,
    )
    if replaced_any:
        page.text(
            "Some values use Hindi or Punjabi script and are shown as '?' here; the exact "
            "characters are in the web record.",
            size=8,
        )

    payload = document.tobytes(deflate=True)
    document.close()
    return payload
