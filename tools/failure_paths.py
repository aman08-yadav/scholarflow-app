"""Exercise the failure paths the OCR gate requires.

Every case is posted to a running service over HTTP and both the request and the
response are printed. Nothing is mocked or assumed.

Three service ports are used because the timeout paths need a very small budget:

* ``--base-url``    normal limits (8000)
* ``--timeout-url`` budget almost gone, so nothing can be read (8001)
* ``--partial-url`` budget smaller than one page (8002)

Usage:
    python tools/failure_paths.py --doc corpus/out/in-en-001/clean.pdf
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

import cv2
import numpy as np
import pymupdf

DEFAULT_DOC = "corpus/out/in-en-001/clean.pdf"
MAX_OK_BYTES = 5 * 1024 * 1024


def render_page(pdf_path: str, dpi: int = 200) -> np.ndarray:
    document = pymupdf.open(pdf_path)
    pixmap = document[0].get_pixmap(dpi=dpi)
    buffer = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, pixmap.n
    )
    document.close()
    if buffer.shape[2] == 3:
        buffer = cv2.cvtColor(buffer, cv2.COLOR_RGB2BGR)
    return buffer


def encode_jpeg(image: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    assert ok
    return encoded.tobytes()


def expected_fields(doc: str) -> list[str]:
    """Field values from the corpus truth file next to the document."""
    path = os.path.join(os.path.dirname(doc), "truth.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        truth = json.load(handle)
    fields = truth.get("fields", truth)
    return [str(value) for value in fields.values() if isinstance(value, (str, int))]


def case_blurry(doc: str) -> tuple[str, bytes, str]:
    """A photo shot out of focus: gaussian blur wide enough to merge strokes."""
    image = cv2.GaussianBlur(render_page(doc), (0, 0), sigmaX=6.0, sigmaY=6.0)
    return "blurry.jpg", encode_jpeg(image), "image/jpeg"


def case_rotated(doc: str) -> tuple[str, bytes, str]:
    """A page photographed sideways, 90 degrees clockwise."""
    image = cv2.rotate(render_page(doc), cv2.ROTATE_90_CLOCKWISE)
    return "rotated.jpg", encode_jpeg(image), "image/jpeg"


def case_wrong_type() -> tuple[str, bytes, str]:
    """A text file renamed to look like a document."""
    return "notes.txt", b"This is a plain text note, not a scanned document.\n", "text/plain"


def case_oversize(doc: str) -> tuple[str, bytes, str]:
    """A real PDF padded past the 5 MB limit, as a big scan would be."""
    with open(doc, "rb") as handle:
        base = handle.read()
    padding = b"\n%" + b"0" * (MAX_OK_BYTES + 512 * 1024)
    return "huge.pdf", base[:-5] + padding + b"\n%%EOF\n", "application/pdf"


def case_empty_page() -> tuple[str, bytes, str]:
    """A blank page: valid PDF, no text layer, nothing printed on it."""
    document = pymupdf.open()
    document.new_page(width=595, height=842)
    data = document.tobytes()
    document.close()
    return "blank.pdf", data, "application/pdf"


def case_corrupt_pdf() -> tuple[str, bytes, str]:
    """The bytes are not a PDF at all, whatever the extension says."""
    body = b"%PDF-1.7\n" + bytes(range(256)) * 40
    return "damaged.pdf", body, "application/pdf"


def case_truncated_pdf(doc: str) -> tuple[str, bytes, str]:
    """An interrupted download: a real header, a body that stops mid-object."""
    with open(doc, "rb") as handle:
        base = handle.read()
    return "truncated.pdf", base[:1200], "application/pdf"


def case_three_pages(doc: str) -> tuple[str, bytes, str]:
    """Three pages of real work, so a small budget runs out between pages."""
    source = pymupdf.open(doc)
    out = pymupdf.open()
    for _ in range(3):
        out.insert_pdf(source, from_page=0, to_page=0)
    data = out.tobytes()
    out.close()
    source.close()
    return "three-pages.pdf", data, "application/pdf"


def post(base_url: str, filename: str, body: bytes, content_type: str) -> tuple[int, dict, str]:
    boundary = f"----scholarflow{uuid.uuid4().hex}"
    payload = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + body + f"\r\n--{boundary}--\r\n".encode()

    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/ocr",
        data=payload,
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return response.status, json.loads(response.read().decode()), ""
    except urllib.error.HTTPError as error:
        raw = error.read().decode()
        try:
            return error.code, json.loads(raw), ""
        except json.JSONDecodeError:
            return error.code, {}, raw[:400]


def summarise(status: int, payload: dict) -> str:
    if "pages" not in payload:
        parts = [f"error={payload.get('error')}", f"message={payload.get('message')!r}"]
        if payload.get("guidance"):
            parts.append(f"guidance={payload['guidance']!r}")
        return "  ".join(parts)

    text = " ".join(payload.get("text", "").split())[:120]
    parts = [
        f"status={payload.get('status')}",
        f"engine={payload.get('engine')}",
        f"conf={payload.get('confidence')}",
        f"issues={payload.get('issues')}",
        f"ms={payload.get('elapsed_ms')}",
    ]
    if payload.get("error"):
        parts.append(f"error={payload['error']!r}")
    if payload.get("guidance"):
        parts.append(f"guidance={payload['guidance']}")
    parts.append(f"text={text!r}")
    return "  ".join(parts)


def verdict(name: str, status: int, payload: dict, fields: list[str]) -> tuple[bool, str]:
    code = payload.get("error") if "pages" not in payload else None
    issues = payload.get("issues", [])
    doc_status = payload.get("status")
    text = " ".join(payload.get("text", "").split())
    lowered = text.lower()

    if status >= 500 and code != "OCR_TIMEOUT":
        return False, f"server error {status} (a person cannot act on this)"
    if status == 200 and not payload:
        return False, "empty body"

    if name == "blurry":
        if status != 200 or doc_status != "NEEDS_REVIEW" or "BLURRY" not in issues:
            return False, "blur was accepted silently"
        if "ROTATED" in issues:
            return False, "blurred page was wrongly reported as sideways"
        return True, "flagged for retake with blur guidance only"
    if name == "rotated":
        found = [value for value in fields if value.lower() in lowered]
        if status == 200 and found and doc_status in {"EXTRACTED", "NEEDS_REVIEW"}:
            return True, f"sideways page read; recovered {len(found)}/{len(fields)} truth fields"
        return False, f"text lost on rotation ({len(found)}/{len(fields)} fields found)"
    if name == "wrong type":
        ok = status == 415 and code == "UNSUPPORTED_TYPE"
        return (ok, "rejected as unsupported type") if ok else (False, f"got {status} {code}")
    if name == "oversize":
        ok = status == 413 and code == "FILE_TOO_LARGE"
        return (ok, "rejected with 413") if ok else (False, f"got {status} instead of 413")
    if name == "empty page":
        if status != 200 or doc_status != "FAILED":
            return False, f"blank page not reported as failed ({status} {doc_status})"
        if "BLANK_PAGE" not in issues:
            return False, f"wrong diagnosis: {issues}"
        noisy = {"BLURRY", "OVEREXPOSED", "LOW_CONTRAST"} & set(issues)
        if noisy:
            return False, f"blank page got capture advice: {sorted(noisy)}"
        return True, "reported as a blank page, no camera advice"
    if name == "corrupt pdf":
        ok = status == 422 and code == "CORRUPT_PDF"
        return (ok, "rejected as corrupt") if ok else (False, f"got {status} {code}")
    if name == "truncated pdf":
        if status == 422 and code == "CORRUPT_PDF":
            return True, "rejected as corrupt"
        if status == 200 and doc_status == "FAILED" and not text:
            return True, "parser repaired the file, then reported no readable text"
        return False, f"got {status} {code or doc_status}"
    if name == "timeout":
        ok = status == 504 and code == "OCR_TIMEOUT"
        return (ok, "timed out with 504 before any page was read") if ok else (
            False,
            f"got {status} {code}",
        )
    if name == "timeout partial":
        if status == 200 and doc_status == "NEEDS_REVIEW" and "TIMEOUT" in issues and text:
            return True, "kept the pages it read and said so"
        return False, f"got {status} {code or doc_status} issues={issues}"
    return False, "unhandled case"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout-url", default="http://127.0.0.1:8001")
    parser.add_argument("--partial-url", default="http://127.0.0.1:8002")
    parser.add_argument("--doc", default=DEFAULT_DOC)
    parser.add_argument("--only", default="", help="comma-separated case names")
    args = parser.parse_args()

    fields = expected_fields(args.doc)
    cases = [
        ("blurry", lambda: case_blurry(args.doc), args.base_url),
        ("rotated", lambda: case_rotated(args.doc), args.base_url),
        ("wrong type", case_wrong_type, args.base_url),
        ("oversize", lambda: case_oversize(args.doc), args.base_url),
        ("empty page", case_empty_page, args.base_url),
        ("corrupt pdf", case_corrupt_pdf, args.base_url),
        ("truncated pdf", lambda: case_truncated_pdf(args.doc), args.base_url),
        ("timeout", lambda: case_rotated(args.doc), args.timeout_url),
        ("timeout partial", lambda: case_three_pages(args.doc), args.partial_url),
    ]
    wanted = {part.strip() for part in args.only.split(",") if part.strip()}
    if wanted:
        cases = [case for case in cases if case[0] in wanted]

    failures = 0
    for name, build, base_url in cases:
        filename, body, content_type = build()
        print(f"\n=== {name} ===")
        print(
            f"REQUEST  POST {base_url}/ocr  file={filename}  "
            f"declared={content_type}  bytes={len(body)}  magic={body[:8]!r}"
        )
        try:
            status, payload, raw = post(base_url, filename, body, content_type)
        except Exception as error:  # noqa: BLE001 - a transport failure is a result too
            print(f"RESPONSE <no response: {error}>")
            print("VERDICT  FAIL  (service unreachable)")
            failures += 1
            continue

        print(f"RESPONSE {status}")
        print(f"  {raw}" if raw else f"  {summarise(status, payload)}")
        ok, note = verdict(name, status, payload, fields)
        print(f"VERDICT  {'PASS' if ok else 'FAIL'}  ({note})")
        if not ok:
            failures += 1

    print(f"\n{len(cases) - failures}/{len(cases)} cases acceptable")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
