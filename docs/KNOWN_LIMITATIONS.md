# Known limitations

Written while building, not after. Anything measured is labelled with how it was
measured; anything unmeasured is labelled as unmeasured.

## OCR

- **No accuracy claim yet.** The full 468-run benchmark (156 documents × clean /
  scanned / photo) has not finished. Only per-document spot checks exist so far,
  and those are reported in the final report, not here.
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
- **Speed.** A scanned page takes roughly 9–13 seconds and a phone photo 5–8
  seconds on this machine, because each page is read with several
  page-segmentation modes and two preprocessing variants. This is a
  single-user demonstration service, not tuned for throughput.
- **Page and size caps.** 10 pages and 5 MB per document, enforced in the API.

## Hosting

- The OCR service runs in Docker on the project owner's machine and is published
  through a tunnel. **The live URL only exists while that machine is awake and
  the tunnel process is running.** This is not a 24/7 service.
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
