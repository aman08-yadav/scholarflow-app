"""Report which expected field values the service failed to recover.

Filters the manifest by language, document type and condition, then prints each
missing value next to a snippet of the text that was returned.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from benchmark import FIELD_KEYS, normalise, post_file  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="corpus/out/manifest.jsonl")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--language", default="hi")
    parser.add_argument("--doc-type", default="")
    parser.add_argument("--condition", default="clean")
    parser.add_argument("--show", type=int, default=6)
    args = parser.parse_args()

    entries = []
    with open(args.manifest, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                entries.append(json.loads(line))

    root = os.path.dirname(os.path.abspath(args.manifest))
    shown = 0
    total_fields = 0
    missing_fields = 0

    for entry in entries:
        if entry["language"] != args.language:
            continue
        if args.doc_type and entry["doc_type"] != args.doc_type:
            continue

        path = os.path.join(root, entry["files"][args.condition])
        result = post_file(args.base_url, path)
        text = normalise(result.get("text", ""))

        misses = []
        for key in FIELD_KEYS[entry["doc_type"]]:
            expected = normalise(str(entry["fields"].get(key, "")))
            if not expected:
                continue
            total_fields += 1
            if expected not in text:
                missing_fields += 1
                misses.append((key, expected))

        if misses and shown < args.show:
            shown += 1
            print(f"--- {entry['doc_id']} ({entry['doc_type']}) conf={result.get('confidence')}")
            for key, expected in misses:
                print(f"    missing {key}: {expected!r}")
            print(f"    text: {text[:260]}")

    if total_fields:
        print(
            f"\n{args.language}/{args.condition}: {total_fields - missing_fields}/{total_fields} "
            f"fields recovered ({(total_fields - missing_fields) / total_fields * 100:.1f}%)"
        )


if __name__ == "__main__":
    main()
