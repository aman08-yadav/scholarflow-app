"""Rule and scheme model for the eligibility engine.

A scheme is a versioned list of rules. A rule is either a leaf test on a field,
or a group (AND / OR / NOT) of child rules. Every object here can round-trip to
the JSON that an admin edits, because the JSON *is* the stored format.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SAMPLE_LABEL = "SAMPLE SCHEME - illustrative thresholds"

# Operations a leaf rule may use. contains_all / contains_any work on sets of
# document types, which is how "marksheet and income certificate" or
# "Aadhaar OR PAN" is expressed.
OPERATORS = (
    "<=",
    "<",
    ">=",
    ">",
    "==",
    "!=",
    "in",
    "not_in",
    "between",
    "date_within_days",
    "date_after",
    "matches_regex",
    "contains_all",
    "contains_any",
)

SEVERITIES = {"HARD", "SOFT"}
ON_MISSING = {"UNKNOWN", "FAIL", "PASS"}
GROUP_OPS = {"AND", "OR", "NOT"}


class SchemeError(ValueError):
    """A rule set a person can fix, described in words."""


@dataclass
class Rule:
    id: str
    description: str
    field: str
    op: str
    value: Any = None
    source_doc: str | None = None
    severity: str = "HARD"
    weight: int = 1
    on_missing: str = "UNKNOWN"
    cutoff: str | None = None

    def to_dict(self) -> dict:
        data: dict[str, Any] = {
            "id": self.id,
            "description": self.description,
            "field": self.field,
            "op": self.op,
            "value": self.value,
            "source_doc": self.source_doc,
            "severity": self.severity,
            "weight": self.weight,
            "on_missing": self.on_missing,
        }
        if self.cutoff:
            data["cutoff"] = self.cutoff
        return data


@dataclass
class Group:
    op: str
    children: list[Any] = field(default_factory=list)
    # Groups are hard conditions unless a scheme says otherwise; a soft group
    # would only affect ranking, and that is clearer written as single rules.
    severity: str = "HARD"

    def to_dict(self) -> dict:
        return {"op": self.op, "rules": [child.to_dict() for child in self.children]}


@dataclass
class Scheme:
    scheme: str
    name: str
    version: int
    rules: list[Any]
    label: str = SAMPLE_LABEL
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "scheme": self.scheme,
            "name": self.name,
            "version": self.version,
            "label": self.label,
            "notes": self.notes,
            "rules": [rule.to_dict() for rule in self.rules],
            "disclaimer": (
                "Sample thresholds for demonstration. Copy the limits from the official "
                "scheme guidelines before any real use. A human decides every application."
            ),
        }

    def walk(self):
        """Yield every leaf rule, in document order."""

        def visit(node):
            if isinstance(node, Group):
                for child in node.children:
                    yield from visit(child)
            else:
                yield node

        for rule in self.rules:
            yield from visit(rule)


def parse_rule(raw: dict, path: str = "rule") -> Any:
    if not isinstance(raw, dict):
        raise SchemeError(f"{path}: expected an object, got {type(raw).__name__}")

    if "op" in raw and raw["op"] in GROUP_OPS and "rules" in raw:
        children = [parse_rule(child, f"{path}.{raw['op']}") for child in raw["rules"]]
        if not children:
            raise SchemeError(f"{path}: group {raw['op']} has no rules")
        if raw["op"] == "NOT" and len(children) != 1:
            raise SchemeError(f"{path}: NOT takes exactly one rule, got {len(children)}")
        severity = str(raw.get("severity", "HARD")).upper()
        if severity not in SEVERITIES:
            raise SchemeError(f"{path}: group severity must be HARD or SOFT")
        return Group(op=raw["op"], children=children, severity=severity)

    for required in ("id", "description", "field", "op"):
        if not str(raw.get(required, "")).strip():
            raise SchemeError(f"{path}: missing '{required}'")

    op = str(raw["op"]).strip()
    if op not in OPERATORS:
        raise SchemeError(
            f"{path} ({raw['id']}): unknown operator {op!r}. Use one of {sorted(OPERATORS)}"
        )
    severity = str(raw.get("severity", "HARD")).upper()
    if severity not in SEVERITIES:
        raise SchemeError(f"{path} ({raw['id']}): severity must be HARD or SOFT")
    on_missing = str(raw.get("on_missing", "UNKNOWN")).upper()
    if on_missing not in ON_MISSING:
        raise SchemeError(f"{path} ({raw['id']}): on_missing must be UNKNOWN, FAIL or PASS")

    weight = raw.get("weight", 1)
    if not isinstance(weight, int) or not 0 <= weight <= 10:
        raise SchemeError(f"{path} ({raw['id']}): weight must be a whole number 0-10")

    if op in {"between"} and not (
        isinstance(raw.get("value"), list) and len(raw["value"]) == 2
    ):
        raise SchemeError(f"{path} ({raw['id']}): 'between' needs [low, high]")
    if op in {"in", "not_in", "contains_all", "contains_any"} and not isinstance(
        raw.get("value"), list
    ):
        raise SchemeError(f"{path} ({raw['id']}): {op} needs a list value")
    if op in {"date_within_days", "date_after", "matches_regex", "<=", "<", ">=", ">"} and (
        raw.get("value") in (None, "") and op != "date_after"
    ):
        raise SchemeError(f"{path} ({raw['id']}): {op} needs a value")

    return Rule(
        id=str(raw["id"]).strip(),
        description=str(raw["description"]).strip(),
        field=str(raw["field"]).strip(),
        op=op,
        value=raw.get("value"),
        source_doc=raw.get("source_doc"),
        severity=severity,
        weight=weight,
        on_missing=on_missing,
        cutoff=raw.get("cutoff"),
    )


def parse_scheme(raw: dict, version: int | None = None) -> Scheme:
    for key in ("scheme", "name", "rules"):
        if key not in raw:
            raise SchemeError(f"scheme: missing '{key}'")
    if not isinstance(raw["rules"], list) or not raw["rules"]:
        raise SchemeError("scheme: 'rules' must be a non-empty list")

    rules = [parse_rule(entry, f"rule[{index}]") for index, entry in enumerate(raw["rules"])]

    ids: set[str] = set()
    for rule in Scheme(
        scheme=str(raw["scheme"]), name=str(raw["name"]), version=0, rules=rules
    ).walk():
        if rule.id in ids:
            raise SchemeError(f"scheme: duplicate rule id {rule.id!r}")
        ids.add(rule.id)

    return Scheme(
        scheme=str(raw["scheme"]),
        name=str(raw["name"]),
        version=int(version if version is not None else raw.get("version", 1)),
        rules=rules,
        label=str(raw.get("label", SAMPLE_LABEL)),
        notes=str(raw.get("notes", "")),
    )
