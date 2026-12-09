"""Benchmark the OCR service against the synthetic corpus.

Two honest caveats, both reported alongside the results:

* Field accuracy means "the expected value appears verbatim in the recognised
  text after normalisation". It is a recovery measure, not a semantic parse.
* CER is computed on the full page text, so a missing space costs less than a
  wrong glyph.

Usage:
    python tools/benchmark.py --manifest corpus/out/manifest.jsonl \
        --base-url http://127.0.0.1:8000 --out corpus/out/benchmark.json
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
import urllib.request
import uuid
from collections import defaultdict

CONDITIONS = ("clean", "scanned", "photo")

FIELD_KEYS = {
    "marksheet": ("name", "dob", "roll", "total"),
    "aadhaar": ("name", "dob", "aadhaar_last4"),
    "pan": ("name", "dob", "pan"),
    "income": ("name", "income", "cert_no"),
}


def normalise(text: str) -> str:
    return " ".join(text.split())


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        for j, char_b in enumerate(b, start=1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (char_a != char_b),
                )
            )
        previous = current
    return previous[-1]


def character_error_rate(reference: str, hypothesis: str) -> float:
    reference = normalise(reference)
    hypothesis = normalise(hypothesis)
    if not reference:
        return 0.0 if not hypothesis else 1.0
    return levenshtein(reference, hypothesis) / len(reference)


def post_file(base_url: str, path: str, timeout: float = 300.0) -> dict:
    boundary = f"----scholarflow{uuid.uuid4().hex}"
    filename = os.path.basename(path)
    with open(path, "rb") as handle:
        payload = handle.read()

    content_type = "application/pdf" if path.endswith(".pdf") else "image/jpeg"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + payload + f"\r\n--{boundary}--\r\n".encode()

    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/ocr",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def score_entry(entry: dict, result: dict) -> dict:
    text = result.get("text", "")
    reference = entry.get("reference_text", "")

    matched = 0
    total = 0
    for key in FIELD_KEYS[entry["doc_type"]]:
        expected = normalise(str(entry["fields"].get(key, "")))
        if not expected:
            continue
        total += 1
        if expected in normalise(text):
            matched += 1

    return {
        "cer": character_error_rate(reference, text),
        "field_matched": matched,
        "field_total": total,
        "confidence": float(result.get("confidence", 0.0)),
        "elapsed_ms": int(result.get("elapsed_ms", 0)),
        "status": result.get("status", "FAILED"),
        "doc_type": entry["doc_type"],
        "language": entry["language"],
    }


def summarise(rows: list[dict]) -> dict:
    if not rows:
        return {"count": 0}
    fields_total = sum(row["field_total"] for row in rows)
    fields_matched = sum(row["field_matched"] for row in rows)
    return {
        "count": len(rows),
        "cer_mean": round(statistics.fmean(row["cer"] for row in rows), 4),
        "field_accuracy": round(fields_matched / fields_total, 4) if fields_total else 0.0,
        "confidence_mean": round(statistics.fmean(row["confidence"] for row in rows), 2),
        "ms_per_page_mean": round(statistics.fmean(row["elapsed_ms"] for row in rows), 1),
        "extracted_rate": round(
            statistics.fmean(1.0 if row["status"] == "EXTRACTED" else 0.0 for row in rows), 4
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="corpus/out/manifest.jsonl")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--out", default="corpus/out/benchmark.json")
    parser.add_argument("--limit", type=int, default=0, help="score only the first N documents")
    parser.add_argument(
        "--conditions",
        default=",".join(CONDITIONS),
        help="comma-separated subset of clean,scanned,photo",
    )
    args = parser.parse_args()

    entries = []
    with open(args.manifest, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                entries.append(json.loads(line))
    if args.limit:
        entries = entries[: args.limit]

    corpus_root = os.path.dirname(os.path.abspath(args.manifest))
    rows: list[dict] = []
    started = time.time()

    conditions = [part.strip() for part in args.conditions.split(",") if part.strip()]
    unknown = set(conditions) - set(CONDITIONS)
    if unknown:
        raise SystemExit(f"unknown conditions: {sorted(unknown)}")

    for index, entry in enumerate(entries, start=1):
        for condition in conditions:
            relative = entry["files"][condition]
            path = os.path.join(corpus_root, relative)
            try:
                result = post_file(args.base_url, path)
            except Exception as exc:  # noqa: BLE001 - a transport failure is a result too
                rows.append(
                    {
                        "cer": 1.0,
                        "field_matched": 0,
                        "field_total": max(1, len(FIELD_KEYS[entry["doc_type"]])),
                        "confidence": 0.0,
                        "elapsed_ms": 0,
                        "status": "ERROR",
                        "doc_type": entry["doc_type"],
                        "language": entry["language"],
                        "condition": condition,
                        "error": str(exc),
                    }
                )
                continue

            scored = score_entry(entry, result)
            scored["condition"] = condition
            rows.append(scored)

        if index % 10 == 0:
            print(f"  {index}/{len(entries)} documents", flush=True)

    by_condition = {c: summarise([r for r in rows if r["condition"] == c]) for c in conditions}

    by_type: dict[str, dict] = {}
    for doc_type in FIELD_KEYS:
        for condition in conditions:
            group = [r for r in rows if r["doc_type"] == doc_type and r["condition"] == condition]
            by_type[f"{doc_type}/{condition}"] = summarise(group)

    by_language: dict[str, dict] = {}
    for language in ("en", "hi", "pa"):
        for condition in conditions:
            group = [r for r in rows if r["language"] == language and r["condition"] == condition]
            by_language[f"{language}/{condition}"] = summarise(group)

    report = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "base_url": args.base_url,
        "documents": len(entries),
        "runs": len(rows),
        "wall_seconds": round(time.time() - started, 1),
        "overall": summarise(rows),
        "by_condition": by_condition,
        "by_type": by_type,
        "by_language": by_language,
        "rows": rows,
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)

    def line(label: str, summary: dict) -> str:
        if not summary.get("count"):
            return f"| {label} | 0 | – | – | – | – |"
        return (
            f"| {label} | {summary['count']} | {summary['cer_mean']:.3f} | "
            f"{summary['field_accuracy'] * 100:.1f}% | {summary['confidence_mean']:.1f} | "
            f"{summary['ms_per_page_mean']:.0f} |"
        )

    print("\ncondition      | runs |  CER  | field acc | conf  | ms/page")
    print("---------------|------|-------|-----------|-------|--------")
    for condition, summary in by_condition.items():
        print(line(condition, summary))

    print("\nwritten to", args.out)


if __name__ == "__main__":
    main()
