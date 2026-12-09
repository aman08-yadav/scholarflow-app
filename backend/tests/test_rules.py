"""Boundary tests for the seeded SAMPLE scheme A, plus groups and versioning.

Every value here is built directly, so a failure points at the rules engine and
not at OCR.
"""

from datetime import date, timedelta

import pytest

from app.consistency import ConsistencyReport
from app.rules import SchemeStore, SchemeError, parse_scheme
from app.rules.engine import (
    OUTCOME_BLOCKED,
    OUTCOME_ELIGIBLE,
    OUTCOME_INELIGIBLE,
    OUTCOME_REVIEW,
    Fact,
    add_consistency_facts,
    build_facts,
    evaluate,
)
from app.rules.seeds import GIRL_MERIT, MERIT_CUM_MEANS, POST_MATRIC

TODAY = date(2026, 7, 1)
SCHEME = parse_scheme(MERIT_CUM_MEANS, version=1)
PASSING_CONSISTENCY = ConsistencyReport(
    passed=True, name_score=0.95, dob_match=True, guardian_score=0.97
)
FAILING_CONSISTENCY = ConsistencyReport(
    passed=False,
    name_score=0.41,
    dob_match=True,
    guardian_score=None,
    issues=["Name mismatch between income and marksheet: 0.41 < 0.85"],
)


def fact(value, confidence=95.0, doc_type="test"):
    return [Fact(value=value, doc_type=doc_type, doc_id="test", confidence=confidence)]


def base(**overrides):
    facts = {
        "annual_income": fact(250000),
        "percentage": fact(60.0),
        "age_on_cutoff": fact(20),
        "state": fact("Punjab"),
        "year_of_passing": fact(2025),
        "issue_date": fact((TODAY - timedelta(days=30)).isoformat()),
        "documents_present": fact(["marksheet", "income_certificate", "aadhaar"]),
    }
    facts.update(overrides)
    return facts


def run(facts, consistency=PASSING_CONSISTENCY, **kwargs):
    table = dict(facts)
    add_consistency_facts(table, consistency)
    return evaluate(SCHEME, table, consistency, today=TODAY, **kwargs)


def by_id(evaluation, rule_id):
    return next(rule for rule in evaluation.rules if rule["rule_id"] == rule_id)


def test_full_pass_is_likely_eligible():
    evaluation = run(base())
    assert evaluation.outcome == OUTCOME_ELIGIBLE
    # Soft rules may fail; they only change the ranking, never the outcome.
    assert all(rule["result"] != "FAIL" for rule in evaluation.rules if rule["severity"] == "HARD")


@pytest.mark.parametrize(
    "income, expected",
    [(250000, "PASS"), (249999, "PASS"), (250001, "FAIL"), (700000, "FAIL")],
)
def test_income_boundary(income, expected):
    evaluation = run(base(annual_income=fact(income)))
    assert by_id(evaluation, "income")["result"] == expected
    if expected == "FAIL":
        assert evaluation.outcome == OUTCOME_INELIGIBLE
        assert "Rs" in (by_id(evaluation, "income")["delta"] or "")


def test_income_missing_is_unknown_then_review():
    facts = base()
    facts.pop("annual_income")
    evaluation = run(facts)
    assert by_id(evaluation, "income")["result"] == "UNKNOWN"
    assert evaluation.outcome == OUTCOME_REVIEW
    assert any("income certificate" in item.lower() for item in evaluation.what_would_change)


@pytest.mark.parametrize("marks, expected", [(60.0, "PASS"), (60.01, "PASS"), (59.99, "FAIL")])
def test_percentage_boundary(marks, expected):
    evaluation = run(base(percentage=fact(marks)))
    assert by_id(evaluation, "marks")["result"] == expected


def test_cgpa_is_converted_with_a_stated_factor():
    facts = build_facts([], {"cgpa": 8.0}, cutoff="07-01")
    percentage = facts["percentage"][0]
    assert percentage.value == pytest.approx(76.0)
    assert "CGPA 8.0" in (percentage.note or "")


def test_derived_age_hits_the_cutoff_exactly():
    # 16th birthday on the cut-off date itself is inside the range.
    facts = build_facts([], {"dob": "2010-07-01"}, cutoff="07-01", application_year=2026)
    assert facts["age_on_cutoff"][0].value == 16
    evaluation = run(base(age_on_cutoff=fact(facts["age_on_cutoff"][0].value)))
    assert by_id(evaluation, "age")["result"] == "PASS"

    # One day short of the 16th birthday is outside the range.
    facts = build_facts([], {"dob": "2010-07-02"}, cutoff="07-01", application_year=2026)
    assert facts["age_on_cutoff"][0].value == 15
    evaluation = run(base(age_on_cutoff=fact(15)))
    assert by_id(evaluation, "age")["result"] == "FAIL"

    # 25th birthday on the cut-off date is still inside; 26 is not.
    facts = build_facts([], {"dob": "2001-07-01"}, cutoff="07-01", application_year=2026)
    assert facts["age_on_cutoff"][0].value == 25
    assert by_id(run(base(age_on_cutoff=fact(25))), "age")["result"] == "PASS"
    assert by_id(run(base(age_on_cutoff=fact(26))), "age")["result"] == "FAIL"


def test_age_missing_is_unknown():
    facts = base()
    facts.pop("age_on_cutoff")
    evaluation = run(facts)
    assert by_id(evaluation, "age")["result"] == "UNKNOWN"
    assert evaluation.outcome == OUTCOME_REVIEW


@pytest.mark.parametrize("days, expected", [(365, "PASS"), (366, "FAIL")])
def test_income_certificate_freshness(days, expected):
    issued = (TODAY - timedelta(days=days)).isoformat()
    evaluation = run(base(issue_date=fact(issued)))
    assert by_id(evaluation, "income_certificate_fresh")["result"] == expected


def test_low_confidence_value_goes_to_review_not_rejection():
    evaluation = run(base(annual_income=fact(250001, confidence=45.0)))
    income = by_id(evaluation, "income")
    assert income["result"] == "UNKNOWN"
    assert "confidence" in income["reason"]
    assert evaluation.outcome == OUTCOME_REVIEW


def test_conflicting_documents_are_unknown():
    facts = base()
    facts["annual_income"] = [
        Fact(value=180000, doc_type="income_certificate", doc_id="a", confidence=95),
        Fact(value=400000, doc_type="income_certificate", doc_id="b", confidence=95),
    ]
    evaluation = run(facts)
    assert by_id(evaluation, "income")["result"] == "UNKNOWN"
    assert "disagree" in by_id(evaluation, "income")["reason"]
    assert evaluation.outcome == OUTCOME_REVIEW


def test_duplicate_application_is_blocked():
    evaluation = run(base(), duplicate_hash="abc123")
    assert evaluation.outcome == OUTCOME_BLOCKED


def test_required_document_group_and_identity_any_of():
    facts = base(documents_present=fact(["marksheet", "category_certificate"]))
    evaluation = run(facts)
    assert by_id(evaluation, "identity_document")["result"] == "FAIL"
    assert by_id(evaluation, "required_documents")["result"] == "FAIL"


def test_or_and_not_groups_nest():
    scheme = parse_scheme(
        {
            "scheme": "group-test",
            "name": "Group test",
            "rules": [
                {
                    "id": "either_a_or_b",
                    "description": "A or B",
                    "op": "OR",
                    "severity": "HARD",
                    "rules": [
                        {"id": "a", "description": "a", "field": "annual_income", "op": "<=", "value": 100000},
                        {"id": "b", "description": "b", "field": "percentage", "op": ">=", "value": 90},
                    ],
                },
                {
                    "id": "not_sc",
                    "description": "not SC",
                    "op": "NOT",
                    "severity": "HARD",
                    "rules": [
                        {"id": "is_sc", "description": "sc", "field": "category", "op": "in", "value": ["SC"]}
                    ],
                },
                {
                    "id": "nested",
                    "description": "nested",
                    "op": "AND",
                    "severity": "HARD",
                    "rules": [
                        {
                            "id": "inner_or",
                            "description": "inner",
                            "op": "OR",
                            "rules": [
                                {"id": "c", "description": "c", "field": "state", "op": "in", "value": ["Punjab"]},
                                {"id": "d", "description": "d", "field": "state", "op": "in", "value": ["Haryana"]},
                            ],
                        }
                    ],
                },
            ],
        },
        version=1,
    )
    facts = {
        "annual_income": fact(150000),
        "percentage": fact(92),
        "category": fact("OBC"),
        "state": fact("Haryana"),
    }
    table = dict(facts)
    report = ConsistencyReport(passed=True, name_score=0.9, dob_match=True)
    add_consistency_facts(table, report)
    evaluation = evaluate(scheme, table, report, today=TODAY)

    # The OR passes through its child b (92% >= 90).
    assert by_id(evaluation, "b")["result"] == "PASS"
    assert by_id(evaluation, "a")["result"] == "FAIL"
    # NOT inverts its child, so the negated rule reads PASS for a non-SC applicant.
    assert by_id(evaluation, "is_sc")["result"] == "PASS"
    assert by_id(evaluation, "is_sc")["negated"] is True
    # The nested OR resolved through child c (Punjab/Haryana logic).
    assert by_id(evaluation, "c")["result"] == "FAIL"
    assert by_id(evaluation, "d")["result"] == "PASS"
    assert evaluation.outcome == OUTCOME_ELIGIBLE


def test_consistency_failure_never_rejects():
    evaluation = run(base(), consistency=FAILING_CONSISTENCY)
    assert evaluation.outcome == OUTCOME_REVIEW
    assert any("identity" in item.lower() for item in evaluation.what_would_change)


def test_scheme_b_and_c_route_on_category_and_gender():
    scheme_b = parse_scheme(POST_MATRIC, version=1)
    facts_b = {
        "category": fact("ST"),
        "annual_income": fact(200000),
        "course_level": fact("UG"),
        "percentage": fact(55),
        "documents_present": fact(["marksheet", "category_certificate", "aadhaar"]),
    }
    table_b = dict(facts_b)
    add_consistency_facts(table_b, PASSING_CONSISTENCY)
    assert evaluate(scheme_b, table_b, PASSING_CONSISTENCY, today=TODAY).outcome == OUTCOME_ELIGIBLE

    scheme_c = parse_scheme(GIRL_MERIT, version=1)
    facts_c = {
        "gender": fact("F"),
        "percentage": fact(80),
        "annual_income": fact(500000),
        "age_on_cutoff": fact(21),
        "documents_present": fact(["marksheet", "income_certificate", "pan"]),
    }
    table_c = dict(facts_c)
    add_consistency_facts(table_c, PASSING_CONSISTENCY)
    assert evaluate(scheme_c, table_c, PASSING_CONSISTENCY, today=TODAY).outcome == OUTCOME_ELIGIBLE

    facts_c["gender"] = fact("M")
    table_c = dict(facts_c)
    add_consistency_facts(table_c, PASSING_CONSISTENCY)
    assert evaluate(scheme_c, table_c, PASSING_CONSISTENCY, today=TODAY).outcome == OUTCOME_INELIGIBLE


def test_versions_keep_old_evaluations_untouched(tmp_path):
    store = SchemeStore(str(tmp_path))
    store.seed_if_empty([MERIT_CUM_MEANS])
    assert store.active_version("merit-means-sample") == 1

    edited = dict(MERIT_CUM_MEANS)
    edited["rules"] = [dict(rule) for rule in MERIT_CUM_MEANS["rules"]]
    for rule in edited["rules"]:
        if rule["id"] == "income":
            rule["value"] = 100000

    version_two = store.create_version("merit-means-sample", edited)
    assert version_two.version == 2

    v1 = store.get("merit-means-sample", 1)
    v2 = store.get("merit-means-sample", 2)
    assert next(r.value for r in v1.walk() if r.id == "income") == 250000
    assert next(r.value for r in v2.walk() if r.id == "income") == 100000

    # The same facts give a different outcome under the old and the new limits.
    table = base(annual_income=fact(150000))
    add_consistency_facts(table, PASSING_CONSISTENCY)
    assert evaluate(v1, table, PASSING_CONSISTENCY, today=TODAY).outcome == OUTCOME_ELIGIBLE
    assert evaluate(v2, table, PASSING_CONSISTENCY, today=TODAY).outcome == OUTCOME_INELIGIBLE

    changes = store.diff("merit-means-sample", 1, 2)
    assert any(change["change"] == "changed" for change in changes)

    store.activate("merit-means-sample", 1)
    assert store.active_version("merit-means-sample") == 1
    with pytest.raises(SchemeError):
        store.activate("merit-means-sample", 99)


def test_bad_rule_is_rejected_with_a_readable_message():
    with pytest.raises(SchemeError, match="unknown operator"):
        parse_scheme(
            {
                "scheme": "bad",
                "name": "Bad",
                "rules": [
                    {"id": "x", "description": "x", "field": "y", "op": "approximately", "value": 1}
                ],
            }
        )
