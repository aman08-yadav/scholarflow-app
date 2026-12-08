"""Send corpus files to a running OCR service and print what came back."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
import uuid


def post(base_url: str, path: str, timeout: float) -> tuple[dict | None, float, str | None]:
    boundary = f"----sf{uuid.uuid4().hex}"
    with open(path, "rb") as handle:
        payload = handle.read()
    content_type = "application/pdf" if path.lower().endswith(".pdf") else "image/jpeg"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{os.path.basename(path)}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + payload + f"\r\n--{boundary}--\r\n".encode()

    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/ocr",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode()), time.time() - started, None
    except urllib.error.HTTPError as error:
        detail = error.read().decode()
        return None, time.time() - started, f"HTTP {error.code}: {detail}"
    except Exception as error:  # noqa: BLE001
        return None, time.time() - started, str(error)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--text-chars", type=int, default=240)
    args = parser.parse_args()

    for path in args.files:
        print(f"=== {path}")
        result, wall, error = post(args.base_url, path, timeout=300)
        if error:
            print(f"  FAILED after {wall:.1f}s: {error[:400]}")
            continue
        assert result is not None
        page = (result.get("pages") or [{}])[0]
        quality = page.get("quality", {})
        print(
            f"  status={result.get('status')} engine={result.get('engine')} "
            f"conf={result.get('confidence')} server={result.get('elapsed_ms')}ms wall={wall:.1f}s"
        )
        print(
            f"  quality: score={quality.get('score')} blur={quality.get('blur')} "
            f"brightness={quality.get('brightness')} skew={quality.get('skew_deg')} "
            f"dpi={quality.get('dpi_estimate')}"
        )
        print(f"  issues: {result.get('issues')}")
        for line in (result.get("guidance") or [])[:2]:
            print(f"  guidance: {line}")
        words = page.get("words", [])
        print(f"  words: {len(words)}")
        text = (result.get("text") or "").replace("\n", " | ")
        print(f"  text: {text[: args.text_chars]}")


if __name__ == "__main__":
    sys.exit(main())
