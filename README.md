# ScholarFlow

Reads Indian scholarship documents, shows exactly what it read, and explains
every check. A person always makes the decision.

This repository is being built in the order the brief demanded: **OCR first**,
proven on a measured corpus, before any other feature.

## What exists today

| Piece | State |
|---|---|
| OCR service (FastAPI, Tesseract eng+hin+pan, OpenCV preprocessing) | Working, running locally in Docker |
| Word boxes, per-word confidence, per-page quality, honest failure states | Working |
| Health endpoint with a real engine self-test | Working, returns 93% confidence on its own test page |
| Synthetic corpus (156 documents, 3 scripts, 3 capture conditions) | Generated |
| React upload screen with word-box overlay | Working |
| Benchmark harness | Written; full run in progress |
| Field extraction, cross-document checks, rule engine, PDF report | Working, 69 unit tests |
| Two roles: applicant and admin, with a local login | Working |
| Admin decision with a mandatory reason and an audit trail | Working |
| In-app notifications: a new application, and a decision | Working |
| Real identity verification, email or SMS delivery | **Not built** — see `docs/KNOWN_LIMITATIONS.md` |

## Architecture

```
  Browser (React 19 + Vite)
        │  multipart upload
        ▼
  OCR service (FastAPI, Docker, Linux)
        │
        ├─ magic-byte check ──► reject wrong type / oversize
        ├─ PDF page loop ────► PyMuPDF text layer  ──┐
        │                     or render at 300 dpi    │
        ├─ preprocessing ────► border, deskew, upscale, denoise, threshold
        │                     (two variants, best read wins)
        ├─ Tesseract ────────► psm 3 / 4 / 6, best score kept
        └─ quality gate ─────► EXTRACTED | NEEDS_REVIEW + retake reason
```

## Running it

The OCR service needs Tesseract and OpenCV native libraries, so it runs in Docker:

```bash
cd backend
docker build -t scholarflow-ocr:dev .
docker run -d --name sf-ocr -p 8000:8000 scholarflow-ocr:dev
curl http://127.0.0.1:8000/health
```

The frontend proxies `/api` to that service in development:

```bash
cd web
npm install
npm run dev          # http://127.0.0.1:5173
```

## Roles

Two roles, one login page. An applicant sends documents and follows the result.
An admin reads the queue, opens an application, and records the real decision
with a reason. The applicant is told about the decision in the app.

Demo accounts, created on first start:

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin-demo-pass` |
| Applicant | `aman` | `aman-demo-pass` |

These are public demo values. Set `SF_ADMIN_PASSWORD` and `SF_DEMO_PASSWORD`
before the first start to use your own. Passwords are stored as salted PBKDF2
hashes. A new applicant can create an account from the login page; only the
seeded admin has the admin role.

The engine outcome is a suggestion. The decision is `APPROVED`, `REJECTED` or
`NEEDS_DOCUMENTS`, it needs a reason of at least 5 characters, and it is stored
with the admin's username and the time.

## Corpus

```bash
python corpus/generate.py --per-combo 13     # 156 documents, 468 files
python tools/benchmark.py --manifest corpus/out/manifest.jsonl \
    --base-url http://127.0.0.1:8000 --out corpus/out/benchmark.json
```

Every generated document carries a `SPECIMEN — synthetic data` line. Generated
files are not committed; the seeded generator reproduces them exactly.

## Honest notes

- OCR is not proof of authenticity, and this project will never present it as such.
- The current live deployment is the owner's machine behind a tunnel, because
  every free 16 GB cloud host either charges or demands card details. See
  `docs/FREE_TIER_LIMITS.md` and `docs/DECISIONS.md`.
- Measured accuracy is published in the final report. No number here is estimated.
