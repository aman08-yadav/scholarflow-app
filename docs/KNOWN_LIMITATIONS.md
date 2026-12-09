# Known limitations

Written while building, not after. Anything measured is labelled with how it was
measured; anything unmeasured is labelled as unmeasured.

## OCR

- **Measured so far on 60 of 156 documents** (marksheets and Aadhaar-type IDs,
  all three languages, 180 runs):

  | Condition | CER | Field accuracy | Mean confidence | ms/page | Documents |
  |---|---|---|---|---|---|
  | clean PDF | 0.058 | 97.7% | 95.8 | 2073 | 60 |
  | scanned PDF | 0.052 | 98.8% | 93.8 | 4601 | 20 |
  | phone photo | 0.112 | 96.2% | 90.9 | 3856 | 20 |

  All three rows were re-measured after the Indic text-layer fix and the engine
  refactor. The clean row covers 60 documents (English, Hindi, Punjabi); the
  scanned and photo rows cover the first 20, so they are a smaller sample and
  not directly comparable with the earlier 60-document figures. The full-corpus
  run is still pending, so none of these are final numbers.

- **Digital Indic PDFs are now re-read from the rendered page** (a text layer
  holding Devanagari or Gurmukhi is no longer trusted, because PyMuPDF returns
  glyph order for shaped text). Measured on the same 60 documents: English
  stayed at 100%, Punjabi went 80.8% to 100%, Hindi went 76.3% to 93.4%. Clean
  PDFs overall went from 87.2% to 97.7%.
- **Hindi still trails the 95% bar on its own** at 93.4%. The misses are names
  with conjuncts: `काव्या अय्यर` came back as `काव्या AAR` and `अमन` as `जमन`. The
  cause is the engine's Devanagari conjunct handling combined with the
  mechanical conjuncts the corpus font produces; it is not a layout problem.
- **Indic conjuncts render mechanically in the corpus.** MuPDF's HTML engine
  prints `जन्म` with an explicit halant rather than the ligature a printed form
  uses. Real Hindi and Punjabi print will therefore differ from this corpus.
- **Text-layer extraction of shaped Indic text is imperfect.** PyMuPDF returns
  glyph order, not logical order, for Devanagari and Gurmukhi. A digital PDF
  therefore yields slightly scrambled Hindi/Punjabi text even though its
  field values are intact. English is unaffected.
- **RapidOCR fallback covers Latin scripts only.** It is not installed in the
  base image; `/health` reports it unavailable. For Hindi and Punjabi there is
  no second engine, so a low-confidence read goes to review instead of to a
  fallback.
- **Speed.** Measured means: 2.1 s per clean page, 4.6 s per scanned page and
  3.9 s per phone photo on this machine. A digital PDF page with an English text
  layer takes about 50 ms because no engine runs. Each page is still read with
  several page-segmentation modes and two preprocessing variants. This is a
  single-user demonstration service, not tuned for throughput.
- **Digital pages are not quality-checked like photos.** A page read from its own
  text layer is rendered at 150 dpi only to report layout numbers; the retake
  advice is suppressed, because a PDF was never photographed.
- **Uploads are stored on disk.** Each accepted upload is written to
  `.data/uploads/` under a content hash; the original filename is not kept and no
  delete endpoint exists yet. Set `SF_STORE_UPLOADS=0` to keep nothing. A real
  Aadhaar or PAN card must not be uploaded to this demonstration build.
- **Page and size caps.** 10 pages and 5 MB per document, enforced in the API,
  plus a whole-request budget of 90 seconds (`SF_OCR_TIMEOUT_SECONDS`).
- **The timeout cannot interrupt a single page.** It is checked before each page
  and between engine attempts. A document that runs out of budget keeps the
  pages it already read and is marked `NEEDS_REVIEW` with a `TIMEOUT` issue; if
  no page was read at all the request returns `504 OCR_TIMEOUT`. A page that
  hangs inside Tesseract is not cut short.
- **Sideways pages cost more.** When an upright read is weak the page is retried
  at three right angles, which adds a few seconds. A rotated read is accepted
  only if it beats the upright read by 10 confidence points, so a blurry page is
  not mislabelled as rotated.

## Hosting

- The OCR service runs in Docker on the project owner's machine and is published
  through a tunnel. **The live URL only exists while that machine is awake and
  the tunnel process is running.** This is not a 24/7 service.
- The tunnel is a Cloudflare quick tunnel: the address is random and changes on
  every restart, and it has **no access control**. Anyone who has the address can
  upload a file. Only synthetic documents are safe to send.
- Free 16 GB cloud hosting was unavailable without a paid plan or card details;
  see `FREE_TIER_LIMITS.md`.

## Corpus

- 156 documents, 13 per document type per language, generated from a seeded RNG
  so runs are reproducible.
- Degradations are synthetic (JPEG 62–72, 3–7 px Gaussian blur, −38% to −5%
  brightness, ±4.5° rotation, corner jitter). Real phone photos include motion
  blur, fingerprints and folded paper that this corpus does not simulate.

## Not built yet

Phases 3 to 8 of the brief — classification, field extraction UI, consistency
checks, verification providers, rules engine, auth/RBAC, reviewer workspace,
admin console, audit log, landing page, hardening — are **not** implemented. Only
the OCR vertical slice and the upload screen exist, because the brief makes the
OCR gate a hard stop before anything else.
