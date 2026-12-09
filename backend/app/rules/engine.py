"""Evaluate a scheme against the facts read from a person's documents.

The engine is deliberately conservative:

* A rule that cannot be decided is UNKNOWN, never FAIL.
* A FAIL only makes someone ineligible when the value behind it was read with
  good confidence and no other document contradicts it.
* A consistency problem always goes to a person.

Nothing here says "eligible". The strongest answer is "likely eligible".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from ..consistency import ConsistencyReport
from ..extraction import DocFacts
from .model import Group, Rule, Scheme
from .operators import compare, describe, to_number, to_text

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"

OUTCOME_ELIGIBLE = "LIKELY_ELIGIBLE"
OUTCOME_INELIGIBLE = "LIKELY_INELIGIBLE"
OUTCOME_REVIEW = "NEEDS_REVIEW"
OUTCOME_BLOCKED = "BLOCKED_DUPLICATE"

DEFAULT_MIN_CONFIDENCE = 60.0
DEFAULT_DECISIVE_CONFIDENCE = 70.0
CGPA_FACTOR_DEFAULT = 9.5


@dataclass
class Fact:
    value: Any
    doc_type: str
    doc_id: str
    confidence: float
    status: str = "EXTRACTED"
    page: int = 0
    bbox: tuple[int, int, int, int] | None = None
    note: str | None = None

    def to_dict(self) -> dict:
        return {
            "value": self.value,
            "doc_type": self.doc_type,
            "doc_id": self.doc_id,
            "confidence": round(self.confidence, 2),
            "status": self.status,
            "page": self.page,
            "bbox": list(self.bbox) if self.bbox else None,
            "note": self.note,
        }


@dataclass
class Evaluation:
    scheme: dict
    outcome: str
    score: int
    consistency: dict
    rules: list[dict]
    hard_failures: list[dict]
    hard_unknowns: list[dict]
    what_would_change: list[str]
    facts: dict[str, Any]
    documents: list[dict]
    confidence_thresholds: dict
    disclaimer: str = (
        "A person makes the final decision. OCR and cross-document checks are not proof "
        "that a document is genuine."
    )

    def to_dict(self) -> dict:
        return {
            "scheme": self.scheme,
            "outcome": self.outcome,
            "score": self.score,
            "consistency": self.consistency,
            "rules": self.rules,
            "hard_failures": self.hard_failures,
            "hard_unknowns": self.hard_unknowns,
            "what_would_change": self.what_would_change,
            "facts": self.facts,
            "documents": self.documents,
            "confidence_thresholds": self.confidence_thresholds,
            "disclaimer": self.disclaimer,
        }


# ---------------------------------------------------------------- facts


def _age_on(dob: date, cutoff_month_day: str, year: int) -> int | None:
    try:
        month, day = (int(part) for part in cutoff_month_day.split("-"))
        cutoff = date(year, month, day)
    except (ValueError, TypeError):
        return None
    years = cutoff.year - dob.year
    if (cutoff.month, cutoff.day) < (dob.month, dob.day):
        years -= 1
    return years


def build_facts(
    docs: list[DocFacts],
    manual: dict[str, Any] | None = None,
    *,
    cutoff: str = "07-01",
    application_year: int | None = None,
    cgpa_factor: float = CGPA_FACTOR_DEFAULT,
) -> dict[str, list[Fact]]:
    """Fold document fields and self-reported values into one fact table."""
    application_year = application_year or date.today().year
    facts: dict[str, list[Fact]] = {}

    for doc in docs:
        for name, value in doc.fields.items():
            facts.setdefault(name, []).append(
                Fact(
                    value=value.value,
                    doc_type=doc.doc_type,
                    doc_id=doc.doc_id,
                    confidence=value.confidence,
                    status=value.status,
                    page=value.page,
                    bbox=value.bbox,
                    note=value.note,
                )
            )

    for name, value in (manual or {}).items():
        if value in (None, ""):
            continue
        facts.setdefault(name, []).append(
            Fact(
                value=value,
                doc_type="self_reported",
                doc_id="self_reported",
                confidence=0.0,
                status="SIMULATED",
                note="typed by the applicant, not read from a document",
            )
        )

    # Derived: age on the scheme's cut-off date.
    for dob_fact in list(facts.get("dob", [])):
        try:
            dob = datetime.fromisoformat(str(dob_fact.value)).date()
        except ValueError:
            continue
        age = _age_on(dob, cutoff, application_year)
        if age is not None:
            facts.setdefault("age_on_cutoff", []).append(
                Fact(
                    value=age,
                    doc_type=dob_fact.doc_type,
                    doc_id=dob_fact.doc_id,
                    confidence=dob_fact.confidence,
                    status=dob_fact.status,
                    page=dob_fact.page,
                    bbox=dob_fact.bbox,
                    note=f"age on {application_year}-{cutoff}",
                )
            )

    # Derived: a CGPA turns into a percentage only with a stated conversion.
    if "percentage" not in facts and "cgpa" in facts:
        for cgpa_fact in facts["cgpa"]:
            cgpa = to_number(cgpa_fact.value)
            if cgpa is None:
                continue
            facts.setdefault("percentage", []).append(
                Fact(
                    value=round(cgpa * cgpa_factor, 2),
                    doc_type=cgpa_fact.doc_type,
                    doc_id=cgpa_fact.doc_id,
                    confidence=cgpa_fact.confidence,
                    status=cgpa_fact.status,
                    note=f"converted from CGPA {cgpa} × {cgpa_factor}",
                )
            )

    # A self-check may declare which documents the person has; a real evaluation
    # always uses what was actually uploaded.
    if docs or "documents_present" not in facts:
        documents = {doc.doc_type for doc in docs if doc.doc_type != "unknown"}
        facts["documents_present"] = [
            Fact(
                value=sorted(documents),
                doc_type="set",
                doc_id="documents",
                confidence=100.0,
                status="EXTRACTED",
                note="document types found in this application",
            )
        ]
    return facts


def add_consistency_facts(
    facts: dict[str, list[Fact]], report: ConsistencyReport
) -> dict[str, list[Fact]]:
    """Expose the cross-document result as facts, so schemes can test them."""
    if report.name_score is not None:
        facts["name_score"] = [
            Fact(
                value=report.name_score,
                doc_type="identity",
                doc_id="consistency",
                confidence=100.0,
                status="CONSISTENT",
                note=f"lowest name similarity across documents; gate is {report.threshold}",
            )
        ]
    if report.dob_match is not None:
        facts["dob_equal"] = [
            Fact(
                value=bool(report.dob_match),
                doc_type="identity",
                doc_id="consistency",
                confidence=100.0,
                status="CONSISTENT",
            )
        ]
    return facts


def _distinct(values: list[Any]) -> list[Any]:
    seen: list[Any] = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen


def _pick(facts: dict[str, list[Fact]], name: str) -> tuple[Fact | None, str | None]:
    """Return the fact to judge, or a reason why the field cannot be judged."""
    entries = facts.get(name, [])
    if not entries:
        return None, None
    values = _distinct([entry.value for entry in entries])
    if len(values) > 1:
        return None, f"documents disagree on {name}: {', '.join(str(value) for value in values)}"
    return max(entries, key=lambda entry: entry.confidence), None


# ---------------------------------------------------------------- rules


def _result(
    rule: Rule,
    outcome: str,
    *,
    fact: Fact | None = None,
    reason: str = "",
    delta: str | None = None,
) -> dict:
    return {
        "rule_id": rule.id,
        "description": rule.description,
        "field": rule.field,
        "source_doc": rule.source_doc,
        "operator": rule.op,
        "expected": describe(rule.op, rule.value),
        "severity": rule.severity,
        "weight": rule.weight,
        "result": outcome,
        "value": fact.value if fact else None,
        "value_source": fact.doc_type if fact else None,
        "confidence": round(fact.confidence, 2) if fact else None,
        "verification": fact.status if fact else "NOT_FOUND",
        "reason": reason,
        "delta": delta,
        "document_id": fact.doc_id if fact else None,
        "page": fact.page if fact else None,
        "bbox": list(fact.bbox) if fact and fact.bbox else None,
    }


def evaluate_leaf(
    rule: Rule,
    facts: dict[str, list[Fact]],
    *,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    today: date | None = None,
) -> dict:
    fact, conflict = _pick(facts, rule.field)

    if conflict:
        return _result(rule, UNKNOWN, reason=conflict)
    if fact is None:
        if rule.on_missing == "PASS":
            return _result(rule, PASS, reason="missing value is treated as passing by the rule")
        if rule.on_missing == "FAIL":
            return _result(rule, FAIL, reason="the rule treats a missing value as failing")
        return _result(
            rule,
            UNKNOWN,
            reason=f"no value for {rule.field} was found in the documents",
        )

    if fact.status == "SIMULATED":
        # A typed-in value can show a person what a scheme would say, but it can
        # never be the basis of a real decision.
        verdict = compare(rule.op, fact.value, rule.value, today)
        if verdict is None:
            return _result(rule, UNKNOWN, fact=fact, reason="value could not be compared")
        return _result(
            rule,
            verdict and PASS or FAIL,
            fact=fact,
            reason="self-reported value, not from a document",
        )

    if fact.confidence < min_confidence:
        return _result(
            rule,
            UNKNOWN,
            fact=fact,
            reason=(
                f"the value was read with {fact.confidence:.0f}% confidence, below the "
                f"{min_confidence:.0f}% needed to decide"
            ),
        )

    verdict = compare(rule.op, fact.value, rule.value, today)
    if verdict is None:
        return _result(rule, UNKNOWN, fact=fact, reason="value and rule could not be compared")

    delta = None
    if not verdict and rule.op in {"<=", "<", ">=", ">"}:
        actual, expected = to_number(fact.value), to_number(rule.value)
        if actual is not None and expected is not None:
            difference = abs(actual - expected)
            if rule.field == "annual_income":
                delta = f"by about Rs {difference:,.0f}"
            else:
                delta = f"by {difference:g}"

    result = _result(rule, PASS if verdict else FAIL, fact=fact, delta=delta)
    if not verdict and rule.field == "documents_present":
        present = {str(value).lower() for value in (fact.value or [])}
        needed = {str(value).lower() for value in (rule.value or [])}
        result["missing_documents"] = sorted(needed - present)
    return result


def evaluate_node(node, facts, *, min_confidence, today) -> tuple[str, list[dict]]:
    if isinstance(node, Rule):
        result = evaluate_leaf(node, facts, min_confidence=min_confidence, today=today)
        return result["result"], [result]

    verdicts: list[str] = []
    leaves: list[dict] = []
    for child in node.children:
        verdict, child_leaves = evaluate_node(
            child, facts, min_confidence=min_confidence, today=today
        )
        verdicts.append(verdict)
        leaves.extend(child_leaves)

    if node.op == "AND":
        combined = FAIL if FAIL in verdicts else (UNKNOWN if UNKNOWN in verdicts else PASS)
    elif node.op == "OR":
        combined = PASS if PASS in verdicts else (UNKNOWN if UNKNOWN in verdicts else FAIL)
    else:  # NOT
        combined = {PASS: FAIL, FAIL: PASS}.get(verdicts[0], UNKNOWN)
        # The child's own verdict is inverted too, so the table reads as the rule
        # is written: PASS means the negated condition holds.
        leaves = [
            {
                **leaf,
                "negated": True,
                "inner_result": leaf["result"],
                "result": {PASS: FAIL, FAIL: PASS}.get(leaf["result"], UNKNOWN),
            }
            for leaf in leaves
        ]
    return combined, leaves


# ---------------------------------------------------------------- explanation


def _what_would_change(leaves: list[dict], scheme: Scheme) -> list[str]:
    messages: list[str] = []
    for leaf in leaves:
        if leaf["result"] == PASS:
            continue
        field_name = leaf["field"].replace("_", " ")
        source = (leaf["source_doc"] or "the supporting document").replace("_", " ")
        if leaf.get("field") == "documents_present":
            missing = [name.replace("_", " ") for name in leaf.get("missing_documents") or []]
            if missing:
                messages.append(f"Send the missing document: {', '.join(missing)}.")
            else:
                messages.append(
                    "One of the required documents is missing or was not recognised; send it again."
                )
            continue

        if leaf["result"] == FAIL:
            if leaf.get("delta"):
                messages.append(
                    f"{leaf['description']}: the value is off {leaf['delta']}."
                )
            else:
                messages.append(
                    f"{leaf['description']}: the value that was read does not meet the condition."
                )
            continue

        reason = (leaf.get("reason") or "").lower()
        if "confidence" in reason:
            messages.append(
                f"Upload a clearer {source} so that {field_name} can be read with confidence."
            )
        elif "disagree" in reason:
            messages.append(
                f"Two documents give different {field_name} values; a reviewer must pick the correct one."
            )
        elif leaf.get("field") == "documents_present":
            missing = [name.replace("_", " ") for name in leaf.get("missing_documents") or []]
            if missing:
                messages.append(f"Send the missing document: {', '.join(missing)}.")
            else:
                messages.append(
                    "One of the required documents is missing or was not recognised; send it again."
                )
        elif "cross-check" in reason or "not compared" in reason:
            messages.append(
                "Send two documents with the same person's name so identity can be cross-checked."
            )
        else:
            messages.append(f"Upload the {source} so that {field_name} can be checked.")
    # Keep the list short and free of duplicates, order preserved.
    seen: set[str] = set()
    unique: list[str] = []
    for message in messages:
        if message not in seen:
            seen.add(message)
            unique.append(message)
    return unique


# ---------------------------------------------------------------- outcome


def evaluate(
    scheme: Scheme,
    facts: dict[str, list[Fact]],
    consistency: ConsistencyReport | None = None,
    *,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    decisive_confidence: float = DEFAULT_DECISIVE_CONFIDENCE,
    duplicate_hash: str | None = None,
    today: date | None = None,
    documents: list[DocFacts] | None = None,
    self_reported: bool = False,
) -> Evaluation:
    today = today or date.today()
    rule_results: list[dict] = []
    failure_leaves: list[dict] = []
    unknown_leaves: list[dict] = []

    for node in scheme.rules:
        verdict, leaves = evaluate_node(
            node, facts, min_confidence=min_confidence, today=today
        )
        rule_results.extend(leaves)
        # Only a failing *top-level* condition can reject. A failed child inside
        # an OR that passed is not a reason to say no.
        severity = getattr(node, "severity", "HARD")
        if severity == "HARD":
            if verdict == FAIL:
                failure_leaves.extend(leaf for leaf in leaves if leaf["result"] == FAIL)
            elif verdict == UNKNOWN:
                unknown_leaves.extend(leaf for leaf in leaves if leaf["result"] == UNKNOWN)

    soft = [result for result in rule_results if result["severity"] == "SOFT"]
    hard_failures = failure_leaves
    hard_unknowns = unknown_leaves

    decisive_failures: list[dict] = []
    for result in hard_failures:
        # A cross-document mismatch is a reason for a person to look, never a
        # reason to say no. The same holds for a missing document: the applicant
        # can send it. The brief is explicit about both.
        if result.get("document_id") == "consistency":
            continue
        if result.get("field") == "documents_present":
            continue
        if result["verification"] == "SIMULATED":
            # In a self-check the typed value is the only evidence, so it decides.
            # A document-based evaluation never reaches a decision this way.
            if self_reported:
                decisive_failures.append(result)
            continue
        if (result["confidence"] or 0) >= decisive_confidence:
            decisive_failures.append(result)
    weak_failures = [result for result in hard_failures if result not in decisive_failures]

    consistency_status = consistency.to_dict() if consistency else None
    if self_reported:
        # No documents were sent, so cross-document checks cannot apply.
        hard_unknowns = [
            result for result in hard_unknowns if result.get("document_id") != "consistency"
        ]
        consistency_ok = True
    else:
        consistency_ok = bool(consistency and consistency.passed)

    if duplicate_hash:
        outcome = OUTCOME_BLOCKED
    elif decisive_failures:
        outcome = OUTCOME_INELIGIBLE
    elif hard_unknowns or weak_failures or not consistency_ok:
        outcome = OUTCOME_REVIEW
    else:
        outcome = OUTCOME_ELIGIBLE

    weight_total = sum(result["weight"] for result in soft) or 1
    earned = sum(
        result["weight"] * {"PASS": 1.0, "UNKNOWN": 0.5}.get(result["result"], 0.0)
        for result in soft
    )
    score = int(round(100 * earned / weight_total)) if soft else 0

    what_would_change = _what_would_change(hard_failures + hard_unknowns, scheme)
    if not consistency_ok and consistency is not None:
        what_would_change.insert(
            0,
            "Resolve the identity mismatch: "
            + (" ".join(consistency.issues) or "the names did not agree across documents."),
        )
    if outcome == OUTCOME_REVIEW and not what_would_change:
        what_would_change.append("A reviewer must look at this application.")

    fact_summary = {
        name: [entry.to_dict() for entry in entries] for name, entries in sorted(facts.items())
    }

    return Evaluation(
        scheme=scheme.to_dict(),
        outcome=outcome,
        score=score,
        consistency=consistency_status or {"passed": False, "status": "UNKNOWN", "issues": []},
        rules=rule_results,
        hard_failures=hard_failures,
        hard_unknowns=hard_unknowns,
        what_would_change=what_would_change,
        facts=fact_summary,
        documents=[doc.to_dict() for doc in (documents or [])],
        confidence_thresholds={
            "min_field_confidence": min_confidence,
            "decisive_confidence": decisive_confidence,
        },
    )
