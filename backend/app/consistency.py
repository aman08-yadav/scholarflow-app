"""Cross-document checks: names, date of birth and guardian names.

The rule here is deliberately cautious. Two names in different scripts cannot be
compared without transliteration, so the result is UNKNOWN, not a guess. A low
score is a reason for a person to look, never a reason to reject.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from .extraction import DocFacts

INITIAL_RE = re.compile(r"^(?:\w\.?){1,2}$")


def script_of(text: str) -> str:
    """latin, devanagari, gurmukhi or mixed, based on the characters present."""
    counts = {"latin": 0, "devanagari": 0, "gurmukhi": 0}
    for char in text:
        code = ord(char)
        if 0x0900 <= code <= 0x097F:
            counts["devanagari"] += 1
        elif 0x0A00 <= code <= 0x0A7F:
            counts["gurmukhi"] += 1
        elif char.isalpha():
            counts["latin"] += 1
    present = [name for name, count in counts.items() if count >= 2]
    if len(present) == 1:
        return present[0]
    if len(present) > 1:
        return "mixed"
    return "unknown"


def normalise_name(text: str) -> str:
    lowered = text.lower()
    lowered = re.sub(r"[^\w\s\u0900-\u097F\u0A00-\u0A7F]", " ", lowered)
    lowered = re.sub(r"\b(?:shri|smt|kumari|mr|mrs|ms|dr)\b\.?", " ", lowered)
    return " ".join(lowered.split())


def _token_credit(left: str, right: str) -> float:
    """1.0 for the same word, 0.6 when one side is only an initial.

    An initial is real evidence of a match but weak evidence, so it must not
    carry a name over the gate on its own.
    """
    if left == right:
        return 1.0
    if INITIAL_RE.match(left) and right.startswith(left.rstrip(".")):
        return 0.6
    if INITIAL_RE.match(right) and left.startswith(right.rstrip(".")):
        return 0.6
    return 0.0


def _token_score(left_tokens: list[str], right_tokens: list[str]) -> float:
    """Order-insensitive match where an initial may stand for a full name."""
    if not left_tokens or not right_tokens:
        return 0.0
    unmatched = list(right_tokens)
    credit = 0.0
    for token in left_tokens:
        best_index, best_credit = None, 0.0
        for index, candidate in enumerate(unmatched):
            value = _token_credit(token, candidate)
            if value > best_credit:
                best_index, best_credit = index, value
        if best_index is not None:
            unmatched.pop(best_index)
            credit += best_credit
    return credit / max(len(left_tokens), len(right_tokens))


def name_similarity(left: str, right: str) -> float | None:
    """0.0-1.0, or None when the names use scripts we cannot compare."""
    left_script, right_script = script_of(left), script_of(right)
    if left_script == "unknown" or right_script == "unknown":
        return None
    if left_script != right_script and "mixed" not in (left_script, right_script):
        return None

    left_clean, right_clean = normalise_name(left), normalise_name(right)
    if not left_clean or not right_clean:
        return None
    if left_clean == right_clean:
        return 1.0

    sequence = difflib.SequenceMatcher(None, left_clean, right_clean).ratio()
    tokens = _token_score(left_clean.split(), right_clean.split())
    compact = difflib.SequenceMatcher(
        None, left_clean.replace(" ", ""), right_clean.replace(" ", "")
    ).ratio()
    return round(max(sequence, tokens, compact), 3)


@dataclass
class ConsistencyReport:
    passed: bool
    name_score: float | None
    dob_match: bool | None
    guardian_score: float | None = None
    compared_docs: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    threshold: float = 0.85

    @property
    def status(self) -> str:
        if not self.passed:
            return "FAILED" if self.issues and self.name_score is not None else "UNKNOWN"
        return "PASSED"

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "status": self.status,
            "name_score": self.name_score,
            "dob_match": self.dob_match,
            "guardian_score": self.guardian_score,
            "threshold": self.threshold,
            "compared_docs": self.compared_docs,
            "issues": self.issues,
        }


def _values(docs: list[DocFacts], name: str) -> list[tuple[str, object]]:
    found: list[tuple[str, object]] = []
    for doc in docs:
        value = doc.fields.get(name)
        if value is not None and value.value not in (None, ""):
            found.append((doc.doc_id, value.value))
    return found


def check(docs: list[DocFacts], threshold: float = 0.85) -> ConsistencyReport:
    names = _values(docs, "name")
    dobs = _values(docs, "dob")
    guardians = _values(docs, "guardian_name")

    report = ConsistencyReport(
        passed=True,
        name_score=None,
        dob_match=None,
        guardian_score=None,
        compared_docs=[doc.doc_id for doc in docs],
        threshold=threshold,
    )

    if len(names) < 2:
        report.issues.append(
            "Only one document carried a name, so names could not be cross-checked."
        )

    name_scores: list[float] = []
    for index, (left_doc, left_name) in enumerate(names):
        for right_doc, right_name in names[index + 1 :]:
            score = name_similarity(str(left_name), str(right_name))
            if score is None:
                report.issues.append(
                    f"Names on {left_doc} and {right_doc} are in different scripts and were "
                    "not compared."
                )
                continue
            name_scores.append(score)
            if score < threshold:
                report.issues.append(
                    f"Name mismatch between {left_doc} ({left_name}) and "
                    f"{right_doc} ({right_name}): {score:.2f} < {threshold}"
                )

    if name_scores:
        report.name_score = min(name_scores)

    if len(dobs) >= 2:
        first = str(dobs[0][1])
        mismatched = [doc for doc, value in dobs[1:] if str(value) != first]
        report.dob_match = not mismatched
        if mismatched:
            report.issues.append(
                f"Date of birth differs between {dobs[0][0]} and {', '.join(mismatched)}"
            )

    guardian_scores: list[float] = []
    for index, (left_doc, left_name) in enumerate(guardians):
        for right_doc, right_name in guardians[index + 1 :]:
            score = name_similarity(str(left_name), str(right_name))
            if score is not None:
                guardian_scores.append(score)
                if score < threshold:
                    report.issues.append(
                        f"Guardian name mismatch between {left_doc} and {right_doc}: {score:.2f}"
                    )
    if guardian_scores:
        report.guardian_score = min(guardian_scores)

    report.passed = (
        not any("mismatch" in issue.lower() or "differs" in issue.lower() for issue in report.issues)
        and report.name_score is not None
        and report.name_score >= threshold
        and report.dob_match is not False
        and (report.guardian_score is None or report.guardian_score >= threshold)
    )
    if not report.issues and not report.passed:
        report.issues.append("Not enough matching identity evidence to pass the gate.")
    return report
