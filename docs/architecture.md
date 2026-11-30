# Architecture

Status: **Phase 0 plan, awaiting approval.** Nothing here is built yet.

## 1. System diagram

```mermaid
flowchart LR
  subgraph Browser
    UI[Admin UI<br/>Next.js pages]
  end

  subgraph VPS["VPS / local — docker compose"]
    direction LR
    PROXY[caddy<br/>TLS reverse proxy<br/>VPS profile only]
    WEB[web<br/>Next.js App Router<br/>UI + API routes + auth]
    WAPI[worker-api<br/>FastAPI, internal only<br/>health, enqueue, estimates]
    WRK[worker<br/>RQ workers<br/>pipelines, ffmpeg, whisper, AI, PDF]
    PG[(db<br/>PostgreSQL 16)]
    RD[(redis<br/>RQ queues, rate limits)]
    VOL[/data/media<br/>docker volume/]
    OLL[ollama<br/>optional profile]
  end

  subgraph Apify["Apify platform"]
    ACT[ig-lead-finder<br/>my custom actor]
    OFF[official IG actors<br/>profile / post / reel /<br/>search / hashtag]
    KV[(actor key-value store<br/>downloaded media)]
    DS[(actor dataset<br/>versioned items)]
  end

  subgraph External
    SERP[SERP provider<br/>Serper / SerpAPI / Decodo]
    LLM[Gemini / Anthropic]
  end

  UI -->|HTTPS, session cookie| PROXY --> WEB
  WEB -->|Prisma, read + light writes| PG
  WEB -->|enqueue / estimate<br/>shared secret| WAPI
  WEB -->|login rate limit| RD
  WAPI --> PG
  WAPI -->|enqueue| RD
  RD --> WRK
  WRK -->|SQLAlchemy, writes| PG
  WRK --> VOL
  WEB -->|serve thumbnails<br/>auth-checked| VOL
  WRK -->|Apify API| ACT
  ACT -->|Actor.call| OFF
  ACT --> KV
  ACT --> DS
  ACT -.->|webhook on finish| WEB
  WRK -->|fetch items + media| DS
  WRK --> KV
  WRK --> SERP
  WRK --> LLM
  WRK --> OLL
```

The worker never scrapes Instagram itself. It talks only to **my actor**, which
calls the official Apify actors behind a `Source` interface (spec §5.1).

## 2. Services

| Service | Tech | Responsibilities | Exposed |
|---|---|---|---|
| `web` | Next.js (App Router, TS strict), Tailwind, shadcn/ui, Prisma Client | All UI pages. Auth (login, logout, change password, sessions, rate limit). API routes for the UI: CRUD on leads (status/notes), settings, CSV export, job progress over SSE, auth-checked media serving. Receives the Apify webhook at `/api/webhooks/apify`, verifies `APIFY_WEBHOOK_SECRET`, hands it to `worker-api`. `/api/health`. | 3000 (behind caddy on VPS) |
| `worker-api` | Python 3.12, FastAPI, same image as `worker` | Internal-only HTTP surface: `/health`, `POST /jobs` (validates, writes `jobs` row, enqueues to RQ), `POST /estimates` (cost estimate before confirmation), `POST /webhooks/apify` (called by web). On startup: runs Alembic migrations, then creates the admin user if none exists. | internal network only |
| `worker` | Python 3.12, RQ, ffmpeg, faster-whisper, SQLAlchemy 2, httpx, WeasyPrint | Runs all pipelines (§ job-flows.md). Owns every external call: Apify, SERP, LLMs. Logs each to `api_usage`. Enforces budget caps. Writes media to `/data/media` and deletes raw video after analysis. Scheduled jobs (retention purge) via `rq-scheduler`-style cron entry. | none |
| `db` | PostgreSQL 16 | System of record. Schema owned by Alembic. | internal |
| `redis` | Redis 7 | RQ queues (`default`, `media`, `ai`), login rate-limit counters, short-lived locks (one scrape per username at a time). Not a system of record. | internal |
| `caddy` | Caddy 2 | TLS (automatic HTTPS) + reverse proxy to `web`. Compose profile `vps`; not used locally. | 80/443 |
| `ollama` | Ollama | Optional local, free vision/text model. Compose profile `ollama`. | internal |
| `/actor` | Apify Python SDK | Custom actor `ig-lead-finder`, deployed to Apify with `apify push`. Not a compose service; runs on Apify (or locally with `apify run`). | Apify |

### Why two Python processes from one image
`worker-api` is small and always responsive (health, enqueue, estimate);
`worker` runs long CPU-bound jobs (whisper, ffmpeg). Splitting them means a
20-minute transcription never blocks a health check or an enqueue. Same Docker
image, different command.

## 3. Repository layout

```
/web          Next.js app (UI, auth, API routes, Prisma client — introspected, no migrations)
/worker       Python package: api/ (FastAPI), jobs/ (RQ tasks), pipelines/, providers/
              (analysis, search, scraper client), scoring/, reports/, db/ (SQLAlchemy + Alembic)
/actor        Apify actor: .actor/{actor.json,input_schema.json,dataset_schema.json},
              src/{main.py, modes/, sources/, detect/, budget.py}
/prompts      post_analysis.md, account_report.md, lead_qualification.md,
              keyword_suggestions.md, dorks/*.txt — versioned via front-matter
/docs         architecture, db-schema, job-flows, cost-model, deploy guides
docker-compose.yml   docker-compose.vps.yml (overrides)   .env.example
DECISIONS.md  README.md
```

## 4. Cross-cutting design

**Source of truth for job state.** The `jobs` table. RQ only moves job IDs.
If Redis is flushed, a reconciler re-enqueues `queued` jobs whose RQ job is
missing. The UI never reads RQ.

**Progress.** Worker updates `jobs.progress` / `progress_message` (throttled to
≤1 write/sec). Web streams it with SSE (`/api/jobs/:id/events`), polling the row
every second server-side; the client falls back to polling if SSE drops.

**Caching (spec top priority).**
- Every IG account lives once in `accounts` (seed or lead). `last_scraped_at`
  plus `settings.cache_window_days` (default 7) decides whether a scrape is
  allowed; only an explicit `force_refresh` job param bypasses it.
- Posts are upserted by `ig_post_id`; analyses are keyed by
  `(post_id, prompt_version, model)` and never redone unless Refresh is clicked.
- Discovery runs always pass every known username as `excludeUsernames`.
- SERP results are cached by `(provider, query_hash)` in `serp_cache` for the
  cache window, so re-running the same dork costs nothing.

**Cost control.** Every job gets an estimate (`POST /estimates`) before it runs.
Above `settings.confirm_threshold_usd` the UI requires a confirmation click
(job sits in `awaiting_confirmation`). Each job carries `budget_cap_usd`
(≤ the per-job cap from Settings); the worker checks accumulated
`api_usage` for the job before every billable call and stops cleanly with
partial results at the cap. A monthly cap blocks new billable jobs when hit.
The actor receives `maxBudgetUsd` and enforces it on its side as well.

**Provider interfaces (worker).**
- `ScraperClient` — the only caller of the Apify API; talks only to my actor.
- `AnalysisProvider` — `analyze_post`, `synthesize_report`, `qualify_lead`,
  `suggest_keywords`; implementations Gemini, Anthropic, Ollama. Model chosen per
  stage from Settings.
- `SearchProvider` — `search(query, page) -> [SerpResult]`; Serper, SerpAPI, Decodo.
- `Source` (actor) — `get_profiles`, `get_posts`, `get_reels`, `search_accounts`,
  `get_hashtag_posts`; implementations wrap official actors today, in-house
  Crawlee scrapers later, without changing the actor's input/output contract.

Each provider call goes through one wrapper that applies a timeout, retry with
exponential backoff and jitter (retrying only on transient errors), and writes
an `api_usage` row with estimated (and, when available, actual) USD.

**Prompts.** Files in `/prompts` with YAML front-matter (`name`, `version`,
`output_schema`). Loaded at runtime (no rebuild to edit). The worker stores the
content in `prompt_versions` keyed by SHA-256 the first time it is used, and
each analysis references that row, so every result can be traced to the exact
prompt text.

**Security.**
- Argon2id password hash; first-boot password printed once to `worker-api`
  logs (the only process that creates it — avoids a race between services).
- Opaque session token in an `httpOnly`, `Secure`, `SameSite=Lax` cookie; only
  its SHA-256 is stored (`sessions`). Next.js middleware guards every page and
  API route except `/login`, `/api/health`, `/api/webhooks/apify`.
- Login limit: 5 failures / 15 min / IP via a Redis counter (behind caddy, the
  client IP comes from a trusted `X-Forwarded-For` only).
- CSRF: SameSite cookie + Origin header check on state-changing API routes.
- Secrets only in `.env`; a log filter redacts known secret values. The UI shows
  key status as "set · …last4" only.
- `worker-api` is not published on any host port; web authenticates to it with
  `INTERNAL_API_TOKEN`.

**Media.** Actor downloads media to its key-value store immediately (CDN URLs
expire) and returns stable KV keys. Worker copies them to
`/data/media/<account>/<post>/…`, analyzes, deletes raw video/audio, keeps
keyframe thumbnails (WebP, ≤ 480 px) and the analysis JSON. Web serves media
only through an auth-checked route.
