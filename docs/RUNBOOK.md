# Runbook

What runs on this machine, how to start it, and how to prove the OCR gate again.

## Pieces

| Piece | Where | Port |
|---|---|---|
| OCR service (FastAPI, Tesseract) | Docker container `sf-ocr` | 8000 |
| Web workbench (React + Vite) | `web/` dev server | 5173 |
| Public tunnel (cloudflared quick tunnel) | `.tools/cloudflared.exe` | — |

The web server proxies `/api/*` to port 8000, so one public URL reaches both the
page and the OCR service. The browser never talks to port 8000 directly.

## Start

```bash
# 1. OCR service. On Git Bash the -v path needs MSYS2_ARG_CONV_EXCL, or bash
#    rewrites C:/... and Docker mounts a broken path.
cd backend && docker build -q -t scholarflow-ocr:dev .
MSYS2_ARG_CONV_EXCL='*' docker run -d --name sf-ocr -p 8000:8000 \
  -v "C:/absolute/path/to/scholarflow/.data/uploads:/data/uploads" scholarflow-ocr:dev

# 2. Web workbench
cd web && npm run dev

# 3. Tunnel, then read the URL it prints
cd .. && ./.tools/cloudflared.exe tunnel --url http://127.0.0.1:5173 --no-autoupdate
# look for https://<random>.trycloudflare.com in the output
```

Vite allows `*.trycloudflare.com` hosts in `vite.config.ts`. Without that entry
the tunnel returns "Blocked request" instead of the page.

## Prove the gate

```bash
cd web
LIVE_URL=https://<random>.trycloudflare.com npx playwright test
```

With `LIVE_URL` set, the config sets `ignoreHTTPSErrors`. A local TLS inspector
replaces the tunnel certificate on this machine, so a checked run fails with
`ERR_CERT_AUTHORITY_INVALID`. Localhost runs check certificates normally.

A run over the tunnel can also fail with `ERR_NETWORK_CHANGED` when the network
interface changes mid-test. Run the spec again.

The test drives the public URL and checks, in order: the health chip reports a
passing self-test, a phone photo uploads, the upload is stored, the stored id can
be looked up again, OCR returns text and a verdict, and word boxes plus the word
list appear. It writes `evidence/gate-live-full.png`, `evidence/gate-word-boxes.png`
and `evidence/gate-live.json`.

## Uploaded files

Uploads are stored under `.data/uploads/` on the host, named by the first 16 hex
characters of their SHA-256. The original filename is never used as a path.
`GET /uploads/{id}` returns metadata and accepts a unique id prefix. Set
`SF_STORE_UPLOADS=0` to store nothing. There is no delete endpoint yet; remove
files from `.data/uploads/` by hand.

## Stop

```bash
docker rm -f sf-ocr
# Ctrl+C the cloudflared and Vite processes
```

## Limits of this setup

The public URL exists only while cloudflared runs and this machine is awake. A
quick tunnel gets a new random address every time it starts, so the old URL in a
document is dead. The tunnel has no access control: anyone with the address can
upload a file. Only synthetic corpus documents are safe to send.

## Roles and the decision loop

Two roles share one login page. The applicant sends documents; the admin reads
the queue and records the decision. Demo accounts are created on first start:
`admin / admin-demo-pass` and `aman / aman-demo-pass`. Change them with
`SF_ADMIN_PASSWORD` and `SF_DEMO_PASSWORD` before the first start.

| Endpoint | Who | What it does |
|---|---|---|
| `POST /auth/register` | anyone | Creates an applicant account |
| `POST /auth/login` | anyone | Returns a token and the role |
| `GET /notifications` | logged in | Own notifications and the unread count |
| `GET /my/applications` | logged in | Own applications with the decision |
| `GET /admin/applications` | admin | The review queue |
| `POST /admin/applications/{id}/decision` | admin | Records APPROVED, REJECTED or NEEDS_DOCUMENTS with a reason |

An application sent with a token is owned by that account, and every admin gets
a notification. A decision sends a notification to the applicant. Nothing goes
by email or SMS, so no external service and no cost are involved.

Prove the loop against the running service:

```bash
cd tools && node portal_evidence.mjs     # writes evidence/portal/*.json
cd ../web && npx playwright test         # 3 browser tests, one worker
```

The browser test `e2e/portal.spec.ts` logs in as both roles, sends applicant A,
checks the admin notification, records an approval with a reason, and checks
that the applicant sees the decision and the reason. Screenshots land in
`evidence/portal/`.
