# Decisions

Each entry records what was chosen, what was rejected, and the reason. Dates are
when the decision was made, not when it was documented.

## D1 — React + Vite instead of Next.js (2026-12-08)

The brief specified Next.js. The project owner asked for React instead, so the
frontend is React 19 on Vite 7 as a single-page app.

Consequences, stated plainly:

- The Next.js security pitfall in the brief (pin `>= 15.5.29`) no longer applies.
- A SPA ships an empty HTML shell. Lighthouse SEO and first paint on the landing
  page will be worse than a server-rendered page unless the landing route is
  prerendered at build time. Plan: prerender the landing page to static HTML at
  build time and hydrate it, keeping the dashboards client-rendered.
- There is no Node server in production, so the app is static hosting plus the
  separately deployed OCR API.

## D2 — OCR runs on the owner's machine behind a tunnel (2026-12-08)

Free-tier research (see `FREE_TIER_LIMITS.md`) removed every free 16 GB cloud
host:

- Hugging Face Docker Spaces now require a paid PRO plan (HTTP 402 otherwise).
- Modal requires a payment method on file.
- Koyeb requires a card with a $29 pre-authorisation hold.
- Render and Railway are free but cap at 512 MB, which the brief itself rules
  out for OCR.

The owner chose "my PC + Cloudflare Tunnel", and separately chose never to enter
card details. So the OCR service runs as a Docker container on this machine and
is published through a tunnel.

Trade-off, not hidden: the live URL works only while that machine is awake and
the tunnel is running. This is a demonstration deployment, not a 24/7 service.

## D3 — Tesseract is the primary engine; RapidOCR is optional (2026-12-08)

Tesseract with `eng+hin+pan` is the only freely available engine here that reads
Devanagari and Gurmukhi. RapidOCR (ONNX) is wired as the low-confidence fallback
but ships Latin models only, so it is deliberately not installed in the base
image; `/health` reports it as unavailable rather than pretending it works.

## D4 — Corpus pages are built with PyMuPDF's HTML engine (2026-12-08)

Tested on this machine: Pillow has no Raqm, so it shapes Devanagari and Gurmukhi
incorrectly. MuPDF's HTML layout engine produced a real text layer containing the
expected Hindi and Punjabi words, so the corpus uses it.

Known limitation: conjuncts render mechanically (जन्म shows an explicit halant
instead of the ligature a printed form would use). The corpus is therefore a
slightly harder and slightly different target than real print, and results are
reported with that caveat.

## D5 — Magic-byte sniffing, not the browser's Content-Type (2026-12-08)

The upload endpoint trusts only the file's own signature. A PDF renamed `.jpg`
is detected as a PDF; a random blob is rejected with `UNSUPPORTED_TYPE` before
any engine runs.

## D6 — Quality gate asks for a retake instead of guessing (2026-12-08)

A page is flagged when blur, brightness, contrast, resolution or skew cross
documented thresholds, or when word confidence drops below 60. Flagged documents
return `NEEDS_REVIEW` with a reason and retake guidance. They are never silently
accepted and never auto-rejected.

## D7 — Free-tier claims are only made after reading the provider's own page (2026-12-08)

Every row in `FREE_TIER_LIMITS.md` carries the date it was checked. Services not
yet checked are marked as unchecked rather than assumed free.

## D8 — A text layer is trusted only when its script extracts in reading order (2026-12-08)

Devanagari and Gurmukhi layers come back in visual glyph order, which breaks
field matching. Any page whose layer holds Indic codepoints is read by the engine
from the rendered page instead; English keeps the instant layer. The layer is
used only if the engine finds no words at all. Measured effect: clean Punjabi
80.8% to 100%, clean Hindi 76.3% to 93.4%, clean PDFs overall 87.2% to 97.7%.

## D9 — One time budget per request, checked between pages (2026-12-08)

`SF_OCR_TIMEOUT_SECONDS` (default 90) is checked before each page and between
engine attempts. If nothing was read the request returns `504 OCR_TIMEOUT`; if
some pages were read, they are returned as `NEEDS_REVIEW` with a `TIMEOUT` issue.
A single page already inside Tesseract is not interrupted, and the docs say so.

## D10 — Failure paths get their own status codes and plain guidance (2026-12-09)

413 for size (with the file's real size in the message), 415 for an unsupported
type, 422 for corrupt or password-protected files, 504 for a timeout. An
unexpected exception is logged and returned as `500 INTERNAL` with one sentence
a person can act on, never a stack trace. A page with under 0.2% ink coverage is
reported as `BLANK_PAGE` instead of being blamed on blur or glare.

## D11 — A sideways page is retried, but only on evidence (2026-12-09)

When the upright read is weak, the page is tried at 90, 180 and 270 degrees and
the word boxes are mapped back to the uploaded image. A rotated read wins only if
it beats the upright read by 10 confidence points, which keeps a blurry page from
being mislabelled as rotated.

## D12 — A refactor pass before phase 3 (2026-12-09)

Five real faults were fixed, each measured:

- Tesseract ran twice per page-segmentation mode: `image_to_data` for boxes and
then `image_to_string` for the same text. The text is now rebuilt from the data
call. Mean page time fell from 6.9 s to 4.6 s on scans and 6.4 s to 3.9 s on
photos, with field accuracy at 98.8% and 96.2% on the 20-document samples.
- Engine availability was probed once per page, and each probe runs two
subprocesses. It is now probed once per process, and providers are cached.
- `SF_OCR_ENGINE` was ignored: the factory hardcoded Tesseract. The setting now
selects the engine, and an unknown name stops the service at startup with a
clear message instead of failing per page.
- A PDF page with a trusted text layer was rendered at 300 dpi and then never
read. It now renders at 150 dpi for layout numbers only. An English digital page
takes about 50 ms.
- Dead weight removed: `PdfPage.zoom`, `Preprocessed.scale`, `border_corrected`
and `original_size`, `Document.to_json`, a duplicated page-scoring function, a
second Hough skew pass per page, and a corpus branch that re-ran the same code
for odd and even indices.
