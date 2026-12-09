"""Value coercion and the operator implementations, kept free of rule plumbing.

Every function here is pure, so the boundary tests can call them directly.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

NUMBER_PATTERN = re.compile(r"[-+]?\d[\d,]*\.?\d*")
UNIT_MULTIPLIERS = {
    "lakh": 100_000,
    "lac": 100_000,
    "crore": 10_000_000,
    "thousand": 1_000,
}

DATE_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y", "%d %b %Y", "%d %B %Y")


def to_number(value: Any) -> float | None:
    """Read '2,50,000', 'Rs 2.5 lakh', '₹175000', 250000.0 or None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower()
    if not text:
        return None
    multiplier = 1
    for unit, factor in UNIT_MULTIPLIERS.items():
        if unit in text:
            multiplier = factor
            break
    match = NUMBER_PATTERN.search(text.replace("₹", " ").replace("rs", " "))
    if match is None:
        return None
    try:
        return float(match.group(0).replace(",", "")) * multiplier
    except ValueError:
        return None


def to_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value is None:
        return None
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def to_text(value: Any) -> str:
    return " ".join(str(value).split()).strip().lower()


def to_set(value: Any) -> set[str]:
    if value is None:
        return set()
    if isinstance(value, str):
        return {part.strip().lower() for part in value.split(",") if part.strip()}
    if isinstance(value, (list, tuple, set)):
        return {str(item).strip().lower() for item in value if str(item).strip()}
    return {str(value).strip().lower()}


def resolve_dynamic(value: Any, today: date | None = None) -> Any:
    """Resolve 'current_year' and 'current_year-1' into a number.

    A scheme should not need a new version every January just because a cut-off
    moves with the calendar.
    """
    if not isinstance(value, str) or not value.startswith("current_year"):
        return value
    today = today or date.today()
    offset = value[len("current_year") :].strip()
    if offset in ("", "+"):
        return today.year
    try:
        return today.year + int(offset)
    except ValueError:
        return value


def compare(op: str, actual: Any, expected: Any, today: date | None = None) -> bool | None:
    """True / False, or None when the two sides cannot be compared at all."""
    today = today or date.today()
    expected = resolve_dynamic(expected, today)

    if op in {"<=", "<", ">=", ">"}:
        left, right = to_number(actual), to_number(expected)
        if left is None or right is None:
            return None
        return {"<=": left <= right, "<": left < right, ">=": left >= right, ">": left > right}[op]

    if op == "between":
        left = to_number(actual)
        if left is None or not isinstance(expected, (list, tuple)) or len(expected) != 2:
            return None
        low, high = to_number(expected[0]), to_number(expected[1])
        if low is None or high is None:
            return None
        return low <= left <= high

    if op in {"==", "!="}:
        left_num, right_num = to_number(actual), to_number(expected)
        if (
            left_num is not None
            and right_num is not None
            and not isinstance(actual, bool)
            and not isinstance(expected, bool)
            and str(actual).strip().replace(".", "").isdigit()
        ):
            equal = left_num == right_num
        elif isinstance(actual, bool) or isinstance(expected, bool):
            equal = bool(actual) is bool(expected)
        else:
            equal = to_text(actual) == to_text(expected)
        return equal if op == "==" else not equal

    if op in {"in", "not_in"}:
        # A list is required: a bare string here is a rule-authoring mistake, and
        # guessing what it meant would hide that mistake.
        if not isinstance(expected, (list, tuple, set)):
            return None
        options = to_set(expected)
        if not options:
            return None
        hit = to_text(actual) in options
        return hit if op == "in" else not hit

    if op == "matches_regex":
        if actual is None:
            return None
        try:
            return re.search(str(expected), str(actual)) is not None
        except re.error:
            return None

    if op == "date_within_days":
        when = to_date(actual)
        days = to_number(expected)
        if when is None or days is None:
            return None
        return when <= today and (today - when) <= timedelta(days=int(days))

    if op == "date_after":
        when = to_date(actual)
        if when is None:
            return None
        if expected in (None, "", "today"):
            return when > today
        after = to_date(expected)
        return None if after is None else when > after

    if op in {"contains_all", "contains_any"}:
        have = to_set(actual)
        need = to_set(expected)
        if not need:
            return None
        return need.issubset(have) if op == "contains_all" else bool(have & need)

    raise ValueError(f"unknown operator {op!r}")


def describe(op: str, value: Any) -> str:
    """Plain words for a rule's expectation, used in explanations."""
    if op == "between" and isinstance(value, (list, tuple)) and len(value) == 2:
        return f"between {value[0]} and {value[1]}"
    if op in {"in", "not_in"}:
        return f"{'one of' if op == 'in' else 'not'} {', '.join(str(v) for v in to_set(value))}"
    if op == "contains_all":
        return f"all of: {', '.join(str(v) for v in value)}"
    if op == "contains_any":
        return f"any of: {', '.join(str(v) for v in value)}"
    if op == "date_within_days":
        return f"dated within the last {value} days"
    if op == "date_after":
        return "still valid on today's date" if value in (None, "", "today") else f"after {value}"
    if op == "matches_regex":
        return f"matching {value}"
    return f"{op} {value}"
