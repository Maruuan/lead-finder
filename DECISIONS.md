# Decisions

Running log of technical choices and why. Status: **P** = proposed (Phase 0,
awaiting approval), **A** = accepted, **R** = replaced.

| # | Decision | Status |
|---|---|---|
| D-01 | Stack as specified, plus `caddy` (VPS only) and optional `ollama` compose profiles | P |
| D-02 | Python 3.12 for worker and actor | P |
| D-03 | Alembic owns migrations; web uses an introspected Prisma Client | P |
| D-04 | RQ, not BullMQ | P |
| D-05 | Worker split into `worker-api` (FastAPI) and `worker` (RQ), one image | P |
| D-06 | Job progress over SSE backed by the `jobs` table | P |
| D-07 | Argon2id; admin created only by `worker-api` | P |
| D-08 | Server-side sessions table | P |
| D-09 | API keys only in `.env`; Settings only picks among configured providers | P |
| D-10 | PDF with WeasyPrint; UI charts with shadcn/Recharts | P |
| D-11 | Light lead metrics from the profile's `latestPosts` | P |
| D-12 | Contact info from bio parsing + the account's own website | P — needs your OK |
| D-13 | Hidden likes (`-1` from Apify) stored as `null` | P |
| D-14 | Gemini default model is 3.5 Flash-Lite (2.5 Flash is deprecated) | P — needs your OK |
| D-15 | Budget enforced in the worker and in the actor (`max_total_charge_usd`) | P |
| D-16 | pnpm for web, uv for Python | P |

## Details

**D-01 Stack.** As in the spec. `caddy` provides automatic HTTPS on the VPS,
which the `Secure` cookie and the Apify webhook both need. `ollama` is an
opt-in profile so the default stack stays light.

**D-02 Python 3.12.** The spec requires ≥3.11, and the Apify Python SDK 4.x
requires ≥3.11. 3.12 is well supported by faster-whisper, WeasyPrint and
SQLAlchemy.

**D-03 Alembic owns the schema.** Two languages touch one database, so exactly
one tool must own migrations. The worker does almost all writes (scrape
upserts, analyses, scores, reports), so the schema lives next to it as Alembic
migrations and SQLAlchemy models. Web gets fully typed queries from
`prisma db pull` + `prisma generate`; it never runs `prisma migrate`. A CI step
fails if introspection drifts from the committed `schema.prisma`. Rejected:
Prisma Migrate as owner, because the Python side would then hand-maintain
models against SQL it doesn't control.

**D-04 RQ.** Every job runs Python code (Apify client, ffmpeg, whisper, AI
SDKs, WeasyPrint). RQ is mature, simple and native there. BullMQ is
Node-first; its Python port is younger. Web never touches RQ directly: it calls
`worker-api`, which writes the `jobs` row and enqueues. Postgres stays the
source of truth for job state, so a Redis flush loses nothing (a reconciler
re-enqueues).

**D-05 worker-api / worker split.** Health checks, enqueue and cost estimates
must answer instantly even while a worker spends minutes on whisper. One
image, two commands.

**D-06 SSE.** One-way progress is all the UI needs. The web route polls the
`jobs` row each second and streams changes; the client falls back to plain
polling. No extra infrastructure.

**D-07 Argon2id, single creator.** Argon2id is the current OWASP
recommendation. Only `worker-api` creates the first user (after migrations),
using `INSERT … ON CONFLICT DO NOTHING`, so the password is generated and
printed exactly once. The user is forced to change it on first login.

**D-08 Sessions table.** Logout and password change can revoke every session;
only the token's SHA-256 is stored.

**D-09 Keys in .env only.** The spec says secrets live only in `.env`, and
Settings also has a "provider + key selectable" requirement. To satisfy both,
each provider's key is an env var (`SERPER_API_KEY`, `SERPAPI_API_KEY`,
`DECODO_…`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `APIFY_TOKEN`). Settings
shows each as "set · …last4" or "missing" and lets me pick which configured
provider and model each stage uses. Keys are never written to the DB.

**D-10 PDF and charts.** WeasyPrint renders a Jinja2 HTML template with the
branding from Settings. Charts in the PDF are SVG generated server-side
(matplotlib); charts in the UI use shadcn's Recharts-based components.

**D-11 Light lead metrics from `latestPosts`.** The profile scraper already
returns up to 12 recent posts with likes, comments and views. That covers the
spec's "last 9 posts" without a post-scraper call, which roughly halves
discovery cost.

**D-12 Contact info (needs approval).** Checked 2026-11-30: none of the
official Apify IG actors returns email or phone (the profile scraper README
says it doesn't extract emails). The spec's output has `email` and `phone`, and
`requireContact` filters on them. Proposal: the actor (1) parses email/phone
from the bio, and (2) if `externalUrl` is set, fetches that website's homepage
and an obvious contact page (≤3 pages, robots.txt respected, no Instagram
involved) and extracts `mailto:`, `tel:` and visible emails. Each contact
records where it came from in `matchReasons`. Cost: a few seconds of compute
per lead.

**D-13 Hidden likes.** Apify's post and hashtag scrapers return
`likesCount = -1` when likes are hidden. The actor maps any negative count to
`null` (spec §5.5); scoring treats `null` as missing and reweights.

**D-14 Gemini model (needs approval).** `gemini-2.5-flash` is deprecated
(calls are routed to 3.5 Flash-Lite from 2026-12-01). Per-post default:
**Gemini 3.5 Flash-Lite** ($0.30 / $2.50 per 1M). Claude Haiku 5.5 looks
cheaper per post in the estimate (cost-model.md); Phase 4 will compare both on
the same 10 posts before fixing the default.

**D-15 Two budget guards.** The worker checks job and monthly caps before every
billable call. The actor also receives `maxBudgetUsd`, passes the remaining
budget to each `Actor.call(max_total_charge_usd=…)`, keeps a running total from
each sub-run's reported usage, and stops cleanly with partial results.

**D-16 Package managers.** pnpm (fast, strict lockfile) for `/web`; uv (fast,
lockfile, manages the Python version) for `/worker` and `/actor`.
