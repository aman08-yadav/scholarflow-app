# Rule DSL

> **The thresholds in every seeded scheme are SAMPLE values.** They are not the
> rules of any government or institutional scholarship. An admin must copy the
> limits, age ranges and percentages from the official scheme guidelines before
> any real use, and a legal reviewer must read them. Every scheme carries the
> label `SAMPLE SCHEME - illustrative thresholds` in the API, the interface and
> the PDF report.

## Where rules live

Rules are versioned JSON. Each scheme is a directory under `rules_dir`
(`/data/schemes` in the container):

```
/data/schemes/merit-means-sample/
  v1.json        immutable once written
  v2.json
  active.json    {"active": 2}
```

An evaluation records the version it used, so editing a scheme never changes an
old result. Creating a version validates the whole document first; a bad
operator or a missing field is rejected with a message naming the rule.

## A rule

| Key | Meaning |
|---|---|
| `id` | unique within the scheme |
| `description` | one sentence, shown to applicants and reviewers |
| `field` | the value to test (see derived fields) |
| `source_doc` | which document the value should come from: `marksheet`, `income_certificate`, `aadhaar`, `pan`, `category_certificate`, `identity` |
| `op` | one of the operators below |
| `value` | the expected value; `current_year-1` is resolved at evaluation time |
| `severity` | `HARD` decides the outcome; `SOFT` only changes the ranking score |
| `weight` | 0–10, used for `SOFT` rules only |
| `on_missing` | `UNKNOWN` (default), `FAIL` or `PASS` when the value is absent |
| `cutoff` | for age rules, the `MM-DD` date the age is measured on |

Operators: `<=`, `<`, `>=`, `>`, `==`, `!=`, `in`, `not_in`, `between`,
`date_within_days`, `date_after`, `matches_regex`, `contains_all`,
`contains_any`.

`contains_all` and `contains_any` test `documents_present`, which is the list of
document types actually found. That is how "marksheet and income certificate" or
"Aadhaar OR PAN" is written.

## Groups

A group has `op` of `AND`, `OR` or `NOT` and a `rules` list. `NOT` takes exactly
one child. Groups nest:

```json
{"op": "AND", "rules": [
  {"op": "OR", "rules": [
    {"id": "has_aadhaar", "description": "Aadhaar present", "field": "documents_present",
     "op": "contains_all", "value": ["aadhaar"], "severity": "HARD"},
    {"id": "has_pan", "description": "PAN present", "field": "documents_present",
     "op": "contains_all", "value": ["pan"], "severity": "HARD"}
  ]},
  {"op": "NOT", "rules": [
    {"id": "is_sc", "description": "SC category", "field": "category",
     "op": "in", "value": ["SC"], "severity": "HARD"}
  ]}
]}
```

Only a failing **top-level** condition can make an application ineligible. A
child that fails inside an OR that passes changes nothing.

## Derived fields

| Field | How it is produced |
|---|---|
| `age_on_cutoff` | from `dob` and the rule's `cutoff` (`07-01`), in whole years |
| `percentage` | from subject marks when a marksheet lists them: `sum / (count × 100) × 100`. The printed total is compared with the sum, and a difference is flagged |
| `percentage` from CGPA | only when no percentage is printed: `cgpa × 9.5`, and the note says so |
| `annual_income` | from an income certificate. `2,50,000`, `Rs 2.5 lakh`, `₹250000` all parse; a monthly figure is multiplied by 12 and the note says so |
| `documents_present` | the document types found in the application |
| `name_score` | lowest name similarity across documents, from 0 to 1 |
| `dob_equal` | whether every document that carries a date of birth agrees |

## Missing and uncertain values

A rule returns exactly one of `PASS`, `FAIL`, `UNKNOWN`. `UNKNOWN` is returned
when the field is absent, when the words were read below the confidence
threshold, when two documents disagree, or when the value cannot be compared.
Next to every result the engine keeps the value, the document it came from, the
OCR confidence, the cross-document status and `EXTRACTED` / `CONSISTENT` /
`SIMULATED`.

## The outcome

| Outcome | When |
|---|---|
| `LIKELY_ELIGIBLE` | every HARD rule passes on well-read values and the identity gate passed |
| `LIKELY_INELIGIBLE` | a HARD rule failed on a value at or above the decisive confidence, with no conflicting document |
| `NEEDS_REVIEW` | a HARD rule is UNKNOWN, a value is weak, a document is missing, identity does not match, or documents disagree |
| `BLOCKED_DUPLICATE` | the same masked identity already applied to this scheme |

A cross-document mismatch, a missing document or a low-confidence read never
rejects. They always send the application to a person. `SOFT` rules only change
the 0–100 ranking score.

The interface, the API and the PDF say "likely". A human decides, with a reason.

## Scheme A, exactly as seeded

```json
{
  "scheme": "merit-means-sample",
  "name": "Merit-cum-Means Scholarship (SAMPLE)",
  "version": 1,
  "label": "SAMPLE SCHEME - illustrative thresholds",
  "rules": [
    {"id": "income", "description": "Annual family income at most Rs 2,50,000",
     "field": "annual_income", "source_doc": "income_certificate", "op": "<=",
     "value": 250000, "severity": "HARD", "on_missing": "UNKNOWN"},
    {"id": "marks", "description": "At least 60% in the last qualifying exam",
     "field": "percentage", "source_doc": "marksheet", "op": ">=",
     "value": 60, "severity": "HARD", "on_missing": "UNKNOWN"},
    {"id": "age", "description": "Age 16 to 25 on 1 July of the application year",
     "field": "age_on_cutoff", "cutoff": "07-01", "source_doc": "identity",
     "op": "between", "value": [16, 25], "severity": "HARD", "on_missing": "UNKNOWN"},
    {"id": "domicile", "description": "Domicile in Punjab", "field": "state",
     "source_doc": "identity", "op": "in", "value": ["Punjab"],
     "severity": "HARD", "on_missing": "UNKNOWN"},
    {"id": "year_of_passing", "description": "Passed in the current year or the year before",
     "field": "year_of_passing", "source_doc": "marksheet", "op": ">=",
     "value": "current_year-1", "severity": "HARD", "on_missing": "UNKNOWN"},
    {"id": "income_certificate_fresh", "description": "Income certificate issued within the last 365 days",
     "field": "issue_date", "source_doc": "income_certificate", "op": "date_within_days",
     "value": 365, "severity": "HARD", "on_missing": "UNKNOWN"},
    {"id": "required_documents", "description": "Marksheet and income certificate are both present",
     "field": "documents_present", "op": "contains_all",
     "value": ["marksheet", "income_certificate"], "severity": "HARD", "on_missing": "UNKNOWN"},
    {"id": "identity_document", "description": "One identity document: Aadhaar or PAN",
     "field": "documents_present", "op": "contains_any", "value": ["aadhaar", "pan"],
     "severity": "HARD", "on_missing": "UNKNOWN"},
    {"id": "identity_consistency", "description": "Name and date of birth agree across documents",
     "op": "AND", "severity": "HARD", "rules": [
       {"id": "identity_name_match", "description": "The name matches across the documents",
        "field": "name_score", "source_doc": "identity", "op": ">=", "value": 0.85,
        "severity": "HARD", "on_missing": "UNKNOWN"},
       {"id": "identity_dob_match", "description": "The date of birth matches across the documents",
        "field": "dob_equal", "source_doc": "identity", "op": "==", "value": true,
        "severity": "HARD", "on_missing": "UNKNOWN"}
     ]},
    {"id": "high_marks", "description": "Higher marks rank an application higher",
     "field": "percentage", "source_doc": "marksheet", "op": ">=", "value": 75,
     "severity": "SOFT", "weight": 3, "on_missing": "UNKNOWN"},
    {"id": "low_income", "description": "Lower income ranks an application higher",
     "field": "annual_income", "source_doc": "income_certificate", "op": "<=",
     "value": 100000, "severity": "SOFT", "weight": 2, "on_missing": "UNKNOWN"}
  ]
}
```

## Admin workflow

| Step | Request |
|---|---|
| read | `GET /schemes/{id}` |
| new version | `POST /schemes/{id}/versions` with the full scheme body |
| compare | `GET /schemes/{id}/diff?from_version=1&to_version=2` |
| try before activating | `POST /schemes/{id}/test-run` with typed values |
| activate | `POST /schemes/{id}/activate` `{"version": 2}` |
| roll back | `POST /schemes/{id}/activate` `{"version": 1}` |

A test run answers from typed values only, marked `SIMULATED`. It cannot produce
a document-based result and is never stored as an application.

## Before real use

1. Replace every threshold with the value from the official scheme guidelines,
   and record the guideline name and date in `notes`.
2. Have a legal reviewer read the wording of each `description`.
3. Decide with the scheme owner which rules are `HARD` and which are `SOFT`.
4. Confirm the age cut-off date and the CGPA conversion factor for the scheme.
5. Check the identity threshold: 0.85 is a starting point, not a decision.
