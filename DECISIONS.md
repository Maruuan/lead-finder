# Decisions

Running log of technical choices and why. Status: **A** = accepted, **R** = replaced.
Phase 0 proposals were approved on 2026-11-30 ("go with your defaults").

| # | Decision | Status |
|---|---|---|
| D-01 | Stack as specified, plus `caddy` (VPS only) and optional `ollama` compose profiles | A |
| D-02 | Python 3.12 for worker and actor | A |
| D-03 | Alembic owns migrations; web uses an introspected Prisma Client | A |
| D-04 | RQ, not BullMQ | A |
| D-05 | Worker split into `worker-api` (FastAPI) and `worker` (RQ), one image | A |
| D-06 | Job progress over SSE backed by the `jobs` table | A |
| D-07 | Argon2id; admin created only by `worker-api` | A |
| D-08 | Server-side sessions table | A |
| D-09 | API keys only in `.env`; Settings only picks among configured providers | A |
| D-10 | PDF with WeasyPrint; UI charts with shadcn/Recharts | A |
| D-11 | Light lead metrics from the profile's `latestPosts` | A |
| D-12 | Contact info from bio parsing + the account's own website | A |
| D-13 | Hidden likes (`-1` from Apify) stored as `null` | A |
| D-14 | Gemini default model is 3.5 Flash-Lite (2.5 Flash is deprecated) | A |
| D-15 | Budget enforced in the worker and in the actor (`max_total_charge_usd`) | A |
| D-16 | pnpm for web, uv for Python | A |
| D-17 | Fit score is measured against an agency profile in Settings | A |
| D-18 | Default models: Gemini 3.5 Flash-Lite (posts), Sonnet 5.5 (report), Haiku 5.5 (leads) | A |
| D-19 | Cost estimates assume the Apify Starter plan (setting `apify.plan`) | A |
| D-20 | Budgets: $2 per job, $30 per month, confirm above $0.50 | A |
| D-21 | VPS needs a domain (HTTPS + webhook); local dev polls instead of webhooks | A |
| D-22 | Each phase is committed straight to `main` | A |
| D-23 | Prisma 7.10 (stable; 8 is a release candidate) and Next.js 16 `proxy.ts` | A |
| D-24 | Login limit counts failures, resets on success, has a global backstop, fails closed | A |
| D-25 | First-boot password must be changed before anything else; 12-character minimum | A |
| D-26 | `updated_at` maintained by a database trigger | A |
| D-27 | System fonts only | A |
| D-28 | Lead contact data kept 180 days by default | A — default chosen by me, change in Settings |
| D-29 | Redis runs without persistence | A |
| D-30 | Actor schemas verified from Apify's public API, recorded in actor/docs/upstream-schemas.md | A |
| D-31 | find_leads uses channels cheapest first and stops at maxLeads | A |
| D-32 | Light lead metrics come from the profile scraper's latestPosts (no post-scraper call) | A |
| D-33 | analyze_account calls the reel scraper only when videos lack play counts | A |
| D-34 | `source` also takes `seed` and `input`; extra output fields allowed | A |
| D-35 | `maxBudgetUsd` is whole dollars (Apify input schemas have no float type) | A |
| D-36 | Added input `fetchWebsites` (default on) for website contact lookup | A |
| D-37 | Accounts with undetectable language pass the language filter | A |
| D-38 | Filters also apply to enrich_leads | A |
| D-39 | Offline fixture runner for local runs and tests (env IG_LEAD_FINDER_FIXTURES) | A |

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

**D-12 Contact info (approved).** Checked 2026-11-30: none of the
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

**D-14 Gemini model (approved).** `gemini-2.5-flash` is deprecated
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

**D-17 Fit score.** Fit is scored against an `agency.profile` setting (services
offered, target niches and regions, ideal follower range, notes) rather than
similarity to the seed brand. Seeded empty in Phase 1; filled in Settings before
Phase 8.

**D-18 Default models.** Per-post: Gemini 3.5 Flash-Lite, with a side-by-side
comparison against Claude Haiku 5.5 on the same 10 posts in Phase 4 before the
default is fixed. Report: Claude Sonnet 5.5 (one call per account, ≈ $0.09).
Lead qualification: Claude Haiku 5.5 (text only, cheapest). All three are
settings (`models.*`).

**D-19 Apify plan.** Estimates use Starter prices ($2.30/1k results). The code
works on either plan; `apify.plan` only changes the estimate.

**D-20 Budgets.** `budget.per_job_usd` = 2, `budget.monthly_usd` = 30,
`budget.confirm_threshold_usd` = 0.50 (seeded settings).

**D-21 Domain.** The VPS deploy (docker-compose.vps.yml + caddy) requires
`DOMAIN`. Locally there is no public URL, so large actor runs are tracked by
polling instead of the webhook.

**D-22 Git.** One commit per phase on `main`.

**D-23 Framework versions.** Prisma's npm `latest` tag points at 8.0.0-rc, so
the stable 7.10.1 is pinned (driver adapter `@prisma/adapter-pg`, client
generated into `web/src/generated/prisma`, not committed). Next.js 16 renamed
middleware to `proxy.ts` (Node.js runtime). Following its auth guide, the proxy
only checks that the cookie exists; every page, Server Action and Route Handler
validates the session against the database (`lib/auth/dal.ts`).

**D-24 Login rate limit.** Spec: 5 attempts / 15 min / IP. Implemented as 5
**failed** attempts per IP in a fixed 15-minute window that starts at the first
failure; a successful login clears that IP's counter. A global cap of 50
failures per 15 minutes backs it up in case client IPs are misreported. If Redis
is unreachable, logins are refused (fail closed) rather than unlimited. The
client IP is the last `X-Forwarded-For` entry: set by caddy on the VPS, by
Next.js locally (where the port is bound to 127.0.0.1).

**D-25 First login.** The generated password is single-use in practice: until
it is changed, every page redirects to the change-password page. New passwords
need ≥ 12 characters. Changing the password revokes all sessions and starts a
fresh one. After a failed login the username stays filled in.

**D-26 updated_at trigger.** Prisma doesn't know about columns maintained by
another ORM, so a `set_updated_at()` trigger keeps `updated_at` correct for
writes from both web and worker.

**D-27 System fonts.** No build-time font download and no requests to Google
from the admin UI.

**D-28 Retention default.** `retention.lead_contact_days` = 180. The spec asks
for the setting but no value; 180 days is my default and can be changed in
Settings (Phase 9).

**D-29 Redis without persistence.** Redis only carries queue messages and
rate-limit counters; job state is in Postgres and a reconciler re-enqueues
queued jobs (Phase 3), so persistence is switched off.

**D-30 Upstream schemas.** Input and output fields and per-event prices of the
five official actors were read from `GET /v2/acts/apify~<name>` and its default
build (public, no token) and saved in `actor/docs/upstream-schemas.md`. Findings:
hidden likes are `-1`; no actor returns email; the post scraper's
`detailedData` level costs an extra `post-details` event; the reel scraper
charges an `actor-start` event; `searchType` is `place | user | hashtag | popular`.

**D-31 Channel order.** Related profiles are almost free (one profile lookup
per candidate), so they go first; keyword search and hashtags run only while
fewer than `maxLeads` accounts have passed. Candidates are capped at
`maxLeads × 3`, and profiles are fetched in batches sized to what is still
needed, so a run never pays for 150 lookups when 60 suffice.

**D-32 Light metrics.** The profile scraper returns ~12 `latestPosts` with
likes, comments and views, which covers "last 9 posts" at no extra cost.

**D-33 Reels.** The post scraper returns reels too. The reel scraper (an extra
$0.0026 per reel plus $0.001 per run) is called only if some videos came back
without a play count, and its numbers are merged by shortcode. Phase 2's real
runs will show whether it is ever needed.

**D-34 Output contract.** The spec's `source` enum
(`relatedProfiles|search|hashtag`) describes find_leads; analyze_account items
use `seed` and enrich_leads items use `input`. Items also carry `igUserId`,
`isVerified`, `businessAddress`, `relatedUsernames`, `profilePicUrl` and (for
analyze_account) `mediaUrls`. All spec fields are present and unchanged.

**D-35 Whole-dollar budget.** Apify's input schema supports `integer`, not
floats, so `maxBudgetUsd` is whole dollars (min 1). The app's per-job caps are
enforced by the worker as well (D-15), so cents-level control stays there.

**D-36 fetchWebsites.** The spec's input list has no switch for the website
contact lookup agreed in D-12; it gets its own input (default on) so it can be
turned off per run.

**D-37 Language filter.** Emoji-only or very short bios have no detectable
language; dropping them would lose real leads, so they pass. Accounts whose
language is detected and not in `languages` are skipped.

**D-38 Filters in enrich_leads.** Usernames from Google dorks (Phase 7) should
meet the same criteria as Instagram-found leads, so enrich_leads applies the
same filters; skipped usernames are listed with reasons.

**D-39 Fixture runner.** `IG_LEAD_FINDER_FIXTURES=<dir>` replays sample data
shaped exactly like the official actors' datasets, through the real mapping and
budget code. Used by the tests and for offline `apify run`. Never on by default.
