"""Every operator, including the awkward inputs it will meet in real documents."""

from datetime import date, timedelta

import pytest

from app.rules.operators import compare, to_date, to_number


def test_to_number_reads_indian_formats():
    assert to_number("2,50,000") == 250000
    assert to_number("Rs 1,75,000") == 175000
    assert to_number("₹250000") == 250000
    assert to_number("2.5 lakh") == 250000
    assert to_number("1 crore") == 10_000_000
    assert to_number("") is None
    assert to_number(None) is None
    assert to_number(True) is None


def test_to_date_reads_common_layouts():
    assert to_date("05/06/2004") == date(2004, 6, 5)
    assert to_date("5-6-2004") == date(2004, 6, 5)
    assert to_date("2004-06-05") == date(2004, 6, 5)
    assert to_date("not a date") is None


@pytest.mark.parametrize(
    "op, actual, expected, want",
    [
        ("<=", 250000, 250000, True),
        ("<=", 250001, 250000, False),
        ("<", 249999, 250000, True),
        (">=", 60, 60, True),
        (">=", 59.99, 60, False),
        (">", 61, 60, True),
        ("==", "SC", "SC", True),
        ("==", 60.0, 60, True),
        ("==", "Punjab ", "punjab", True),
        ("!=", "OBC", "SC", True),
        ("in", "Punjab", ["Punjab", "Haryana"], True),
        ("in", "Bihar", ["Punjab", "Haryana"], False),
        ("not_in", "Bihar", ["Punjab", "Haryana"], True),
        ("between", 16, [16, 25], True),
        ("between", 25, [16, 25], True),
        ("between", 15.99, [16, 25], False),
        ("between", 25.01, [16, 25], False),
        ("matches_regex", "ABCDE1234F", r"^[A-Z]{5}[0-9]{4}[A-Z]$", True),
        ("matches_regex", "ABC123", r"^[A-Z]{5}[0-9]{4}[A-Z]$", False),
        ("contains_all", ["marksheet", "income_certificate"], ["marksheet"], True),
        ("contains_all", ["marksheet"], ["marksheet", "income_certificate"], False),
        ("contains_any", ["pan"], ["aadhaar", "pan"], True),
        ("contains_any", ["marksheet"], ["aadhaar", "pan"], False),
    ],
)
def test_compare_table(op, actual, expected, want):
    assert compare(op, actual, expected, today=date(2026, 7, 1)) is want


def test_date_operators():
    today = date(2026, 7, 1)
    assert compare("date_within_days", (today - timedelta(days=365)).isoformat(), 365, today) is True
    assert compare("date_within_days", (today - timedelta(days=366)).isoformat(), 365, today) is False
    assert compare("date_after", (today - timedelta(days=1)).isoformat(), "today", today) is False
    assert compare("date_after", (today + timedelta(days=1)).isoformat(), "today", today) is True
    assert compare("date_within_days", "not a date", 365, today) is None


def test_dynamic_year():
    assert compare(">=", 2025, "current_year-1", date(2026, 1, 1)) is True
    assert compare(">=", 2024, "current_year-1", date(2026, 1, 1)) is False


def test_incomparable_values_are_unknown():
    assert compare("<=", "unknown", 250000) is None
    assert compare("between", None, [16, 25]) is None
    assert compare("in", "Punjab", "Punjab") is None  # a string is not a list of options
