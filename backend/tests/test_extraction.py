"""Field extraction from OCR text, including the cases that must be flagged."""

from app.extraction import classify, extract

MARKSHEET = """Statement of Marks
Name: Kavya Iyer
Roll number: 2023/8585
Date of birth: 08/09/2005
English 68
Mathematics 73
Science 79
Social Studies 74
Punjabi 87
Total: 381"""

INCOME = """Income Certificate
Name: Priya Nair
Father's name: Aman Kumar
Annual income: 2,50,000
Certificate number: INC/2004/34795
Issued on: 25/05/2005"""


def facts_for(text: str, **kwargs):
    return extract(text, [], doc_id="doc", page_confidence=92.0, **kwargs)


def test_marksheet_recomputes_percentage_and_flags_a_bad_total():
    facts = facts_for(MARKSHEET)
    assert facts.doc_type == "marksheet"
    assert facts.fields["percentage"].value == 76.2
    assert facts.fields["total"].value == 381
    assert facts.fields["subject_marks"].value == [68, 73, 79, 74, 87]
    assert facts.issues == []


def test_marksheet_with_wrong_printed_total_is_flagged():
    facts = facts_for(MARKSHEET.replace("Total: 381", "Total: 400"))
    assert any("printed total 400" in issue for issue in facts.issues)


def test_income_certificate_reads_indian_digits_and_dates():
    facts = facts_for(INCOME)
    assert facts.doc_type == "income_certificate"
    assert facts.fields["annual_income"].value == 250000
    assert facts.fields["issue_date"].value == "2005-05-25"
    assert facts.fields["name"].value == "Priya Nair"
    assert facts.fields["guardian_name"].value == "Aman Kumar"


def test_monthly_income_is_converted_to_annual():
    facts = facts_for(INCOME.replace("Annual income: 2,50,000", "Monthly income: 20,000"))
    assert facts.fields["annual_income"].value == 240000
    assert "monthly" in (facts.fields["annual_income"].note or "")


def test_hindi_and_punjabi_labels_and_gender():
    hindi = facts_for("पहचान पत्र\nनाम: अंजली मेनन\nजन्म तिथि: 12/09/2004\nलिंग: महिला")
    assert hindi.fields["name"].value == "अंजली मेनन"
    assert hindi.fields["gender"].value == "F"
    punjabi = facts_for("ਪਛਾਣ ਪੱਤਰ\nਨਾਮ: ਹਰਪ੍ਰੀਤ ਸਿੰਘ\nਜਨਮ ਤਾਰੀਖ: 12/09/2004\nਲਿੰਗ: ਪੁਰਸ਼")
    assert punjabi.fields["gender"].value == "M"


def test_identity_numbers():
    aadhaar = facts_for("Identity Card\nAadhaar number: XXXX XXXX 4978")
    assert aadhaar.fields["aadhaar_last4"].value == "4978"
    pan = facts_for("Income Tax PAN Card\nPAN: ABCDE1234F")
    assert pan.fields["pan"].value == "ABCDE1234F"
    assert pan.doc_type == "pan"


def test_category_words_map_to_codes():
    assert facts_for("Category: Scheduled Tribe").fields["category"].value == "ST"
    assert facts_for("Category: economically weaker section").fields["category"].value == "EWS"


def test_unknown_document_type_is_not_guessed():
    doc_type, confidence, _ = classify("Random shop receipt 450")
    assert doc_type == "unknown"
    assert confidence == 0.0


def test_confidence_comes_from_the_words_that_carry_the_value():
    words = [
        {"text": "Annual", "confidence": 91.0, "x": 0, "y": 0, "w": 10, "h": 5},
        {"text": "income:", "confidence": 90.0, "x": 12, "y": 0, "w": 10, "h": 5},
        {"text": "250000", "confidence": 62.0, "x": 24, "y": 0, "w": 20, "h": 5},
    ]
    facts = extract("Annual income: 250000", words, doc_id="doc", page_confidence=99.0)
    # The weakest word decides, so one bad digit lowers the whole value.
    assert facts.fields["annual_income"].confidence == 62.0
    assert facts.fields["annual_income"].bbox is not None
