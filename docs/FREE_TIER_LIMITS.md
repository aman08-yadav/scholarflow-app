# Free-tier limits

Every row was read from the provider's own documentation or pricing page on the
date shown. Figures change; re-check before relying on them.

## Checked 2026-12-08

### Hugging Face Spaces — rejected

| Item | Limit |
|---|---|
| CPU Basic hardware | 2 vCPU, 16 GB RAM, 50 GB non-persistent disk, $0/hour |
| Creating a Gradio or Docker Space | **Requires a paid plan** (PRO, $9/month). Without it the API returns HTTP 402 |
| Static Spaces | Free for everyone (no compute) |
| ZeroGPU Spaces, free personal account | Up to 2, requires verified email **and an account older than 30 days** |
| Idle behaviour | Sleeps after 48 hours without visitors; a visitor wakes it |
| Networking | Only ports 80, 443 and 8080 are reachable |

Source: `huggingface.co/docs/hub/spaces-overview`, `huggingface.co/docs/hub/spaces-zerogpu`,
`huggingface.co/docs/huggingface_hub/guides/manage-spaces`, `huggingface.co/pricing`.

Why rejected: the 16 GB machine is free but may not be used by a Docker Space
without PRO, which violates the Rs 0 rule.

### Modal — rejected

| Item | Limit |
|---|---|
| Starter plan | $0/month plus compute, includes **$30/month** recurring credit |
| Payment method | **Required.** "You must have a payment method on file in order to use Modal" |
| Container defaults | 0.125 CPU, 128 MiB memory; larger requests allowed |
| Web request ceiling | 150 seconds, then requests switch to a poll pattern |
| Image support | `apt_install` and `pip_install` in the image definition; layer-cached |

Source: `modal.com/pricing`, `modal.com/docs/guide/billing`, `modal.com/docs/guide/images`.

Why rejected: requires card details on file, which the owner declined.

### Koyeb — rejected

| Item | Limit |
|---|---|
| Free web service | 1 per organisation, Frankfurt or Washington DC, 0.1 vCPU, **512 MB**, 2 GB SSD |
| Card | Required, with a $29 pre-authorisation hold |
| Idle | Scales to zero after 1 hour |

Source: `koyeb.com/docs/faqs/pricing`.

Why rejected: card requirement, and 512 MB cannot run this OCR stack.

### Render — too small

| Item | Limit |
|---|---|
| Free web service | 0.1 CPU, **512 MB**, 750 instance-hours/month per workspace |
| Idle | Spins down after 15 minutes without traffic, ~1 minute to wake |
| Card | Not required |

Source: `render.com/pricing`, `render.com/docs/free`.

Why rejected: 512 MB. Tesseract plus OpenCV plus PyMuPDF does not fit, and 0.1
CPU would make a single page take tens of seconds.

### Cloudflare Workers — cannot run OCR

| Item | Limit |
|---|---|
| Requests | 100,000/day |
| CPU time | **10 ms per invocation** |
| Memory | 128 MB |
| Static assets | Free and unlimited |
| R2 | 10 GB-month storage, 1M Class A, 10M Class B operations per month |

Source: `developers.cloudflare.com/workers/platform/limits`,
`developers.cloudflare.com/workers/platform/pricing`,
`developers.cloudflare.com/r2/pricing`.

Why this matters: 10 ms of CPU and 128 MB of memory cannot run Tesseract. These
limits do make Cloudflare suitable for the static frontend and for the tunnel.

Note: enabling R2 requires billing details on the account even for the free tier.
The owner declined cards, so documents are stored on the OCR host's disk instead.

## Not yet checked

These are planned but have **not** been verified against the provider's page, so
no free-tier claim is made for them yet. Each must be checked before use:

- Vercel Hobby (static frontend hosting)
- Neon or Supabase (Postgres)
- Resend or Brevo (email)
- Sentry (errors)
- UptimeRobot (uptime)
- Upstash Redis (rate limiting)
- GitHub Actions (CI)

## What happens when a limit is hit

To be filled in per service once integrated. For the OCR container the hard
limits are enforced in code, not by the platform: 5 MB per file, 10 pages per
document, and page-by-page processing so a large PDF cannot exhaust memory.
