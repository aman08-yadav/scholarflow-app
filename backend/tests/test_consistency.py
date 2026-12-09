"""Name and date-of-birth matching, including the cases where matching is unsafe."""

from app.consistency import check, name_similarity, script_of
from app.extraction import DocFacts, FieldValue


def doc(doc_id: str, name: str | None = None, dob: str | None = None) -> DocFacts:
    facts = DocFacts(doc_id=doc_id, doc_type="marksheet", type_confidence=0.9)
    if name is not None:
        facts.fields["name"] = FieldValue("name", name, name, 95.0, 0, None, "marksheet", doc_id)
    if dob is not None:
        facts.fields["dob"] = FieldValue("dob", dob, dob, 95.0, 0, None, "marksheet", doc_id)
    return facts


def test_script_detection():
    assert script_of("Aman Kumar") == "latin"
    assert script_of("अमन कुमार") == "devanagari"
    assert script_of("ਅਮਨ ਕੁਮਾਰ") == "gurmukhi"


def test_identical_names_score_one():
    assert name_similarity("Rajinder Singh", "rajinder  singh") == 1.0


def test_initial_is_recognised_but_not_enough_to_pass_the_gate():
    # 'R. Singh' is plausible, so the score is high enough to be recognised and
    # deliberately below the 0.85 gate: a person should look at it.
    score = name_similarity("R. Singh", "Rajinder Singh") or 0
    assert 0.5 <= score < 0.85


def test_shortened_name_is_far_below_the_gate():
    # Two initials for two full words cannot pass 0.85, whatever the ratio says.
    assert (name_similarity("Rajinder Singh", "R. S.") or 0) < 0.7


def test_names_in_different_scripts_are_not_compared():
    assert name_similarity("Aman Kumar", "अमन कुमार") is None


def test_gate_passes_when_names_and_dob_agree():
    report = check([doc("a", "Rajinder Singh", "2004-05-01"), doc("b", "Rajinder Singh", "2004-05-01")])
    assert report.passed is True
    assert report.name_score == 1.0
    assert report.dob_match is True


def test_low_name_score_goes_to_review_not_rejection():
    report = check([doc("a", "Rajinder Singh", "2004-05-01"), doc("b", "Sunita Devi", "2004-05-01")])
    assert report.passed is False
    assert report.name_score is not None and report.name_score < 0.85
    assert any("mismatch" in issue.lower() for issue in report.issues)


def test_mismatched_dob_fails_the_gate():
    report = check([doc("a", "Rajinder Singh", "2004-05-01"), doc("b", "Rajinder Singh", "2005-05-01")])
    assert report.dob_match is False
    assert report.passed is False


def test_single_document_cannot_be_cross_checked():
    report = check([doc("a", "Rajinder Singh", "2004-05-01")])
    assert report.passed is False
    assert report.name_score is None
    assert any("cross-checked" in issue for issue in report.issues)
