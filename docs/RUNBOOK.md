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
