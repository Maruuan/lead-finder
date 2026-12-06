# Architecture (Phase 0)

## 1. System diagram

```mermaid
flowchart LR
  subgraph Browser
    UI[Admin UI<br/>Next.js pages]
  end

  subgraph VPS["VPS — docker compose"]
    WEB["web<br/>Next.js App Router<br/>UI + /api routes + auth<br/>/api/webhooks/apify"]
    WAPI["worker-api<br/>FastAPI (internal only)<br/>enqueue + /health"]
    WRK["worker<br/>RQ workers (Python 3.12)<br/>ffmpeg · faster-whisper · AI · PDF"]
    SCH["scheduler<br/>RQ cron: retention, stuck-job reaper"]
    DB[(PostgreSQL 16)]
    RDS[(Redis 7<br/>RQ queues + rate limits)]
    VOL[/"volume /data/media<br/>thumbs · keyframes · analysis JSON · PDFs"/]
    MIG["migrate (one-shot)<br/>prisma migrate deploy"]
  end

  subgraph Apify["Apify platform"]
    ACT["my actor: ig-lead-finder<br/>(Python SDK, orchestrator)"]
    OFF["official actors<br/>profile · post · reel · search · hashtag"]
    KV[("actor key-value store<br/>downloaded media")]
    DS[("dataset<br/>one item per account")]
  end

  SERP["SERP provider<br/>Serper · SerpAPI · Decodo"]
  AI["AI providers<br/>Gemini · Anthropic · Ollama (local)"]

  UI -- HTTPS, session cookie --> WEB
  WEB -- SQL (Prisma) --> DB
  WEB -- "POST /jobs (shared secret)" --> WAPI
  WEB -- login rate-limit counters --> RDS
  WAPI -- enqueue --> RDS
  WRK -- dequeue --> RDS
  WRK -- SQL (SQLAlchemy) --> DB
  WRK -- files --> VOL
  WEB -- serves media (auth'd) --> VOL
  SCH --> RDS
  MIG --> DB

  WRK -- "run-sync / async run (Apify API)" --> ACT
  ACT -- Actor.call --> OFF
  ACT --> KV
  ACT --> DS
  ACT -. "webhook RUN.SUCCEEDED/FAILED" .-> WEB
  WRK -- fetch dataset + KV media --> DS
  WRK --> KV
  WRK --> SERP
  WRK --> AI
```

The worker is the only service that talks to third parties. The web service never holds
Apify, SERP or AI keys. It verifies the Apify webhook and forwards it as a job.

## 2. Service responsibilities

| Service | Responsibilities | Does NOT |
|---|---|---|
| **web** (Next.js, TS strict, Tailwind, shadcn/ui) | UI. Auth (login, sessions, rate limit, change password, logout). Read-mostly API routes over Postgres. Creates `jobs` rows and calls `worker-api` to enqueue them. Shows job progress (SSE stream backed by DB polling). Lead status/notes edits. CSV export. Serves media files from `/data/media` behind auth. Receives `/api/webhooks/apify` (checks the secret) and enqueues an `ingest_actor_run` job. `/api/health`. | Call Apify, SERP or AI. Run heavy work. |
| **worker-api** (FastAPI, same image as worker) | Internal HTTP only, not exposed outside the Docker network. `POST /jobs/{id}/enqueue` (shared-secret header). `POST /estimate` (cost estimates for the confirm dialog). `GET /health` checks DB, Redis and ffmpeg. | Serve the public. |
| **worker** (RQ, Python 3.12, typed, mypy) | All pipelines: scrape via `ScraperClient`, ingest, media download, keyframes (ffmpeg), transcription (faster-whisper), AI analysis (`AnalysisProvider`), scoring, report synthesis, PDF (WeasyPrint), SERP dorks (`SearchProvider`), lead qualification. Writes progress to `jobs`, each external call to `api_usage`, and enforces budgets. First-run admin bootstrap (see DECISIONS D-08). | Render UI. |
| **scheduler** (`rq` cron, same image) | Daily data-retention purge. Reaping stuck jobs (heartbeat older than 10 min → failed). Orphaned-media sweep. | — |
| **db** (Postgres 16) | System of record. | — |
| **redis** (Redis 7) | RQ queues (`default`, `media`, `ai`). Login rate-limit counters. Short-lived locks (one scrape per username at a time). | Durable state. Everything important lives in Postgres. |
| **migrate** (one-shot) | `prisma migrate deploy` before web and worker start. | — |
| **actor** (`/actor`, Apify Python SDK) | Orchestrates the official IG actors behind a `Source` interface. Modes `analyze_account`, `find_leads`, `enrich_leads`. Filtering, dedupe, region/language detection, media download into its KV store, budget tracking. Versioned output contract. | Know anything about the app's DB. |

### Queues
- `default`: scrape, ingest, scoring, lead discovery, qualification. Concurrency 2.
- `media`: video download, ffmpeg, whisper. Concurrency 1, because CPU-bound whisper must not starve the VPS.
- `ai`: per-post analysis calls. Concurrency 3–4 (IO-bound, provider rate limits).

## 3. Key internal interfaces (worker)

```text
ScraperClient          → only talks to MY actor (run_sync | start_async + wait/webhook)
SearchProvider         → SerperProvider | SerpApiProvider | DecodoProvider
AnalysisProvider       → GeminiProvider | AnthropicProvider | OllamaProvider
                         .analyze_post(media[], transcript, caption, metrics, prompt) -> dict
                         .complete_json(prompt, schema) -> dict   (report, keywords, qualification)
Transcriber            → FasterWhisperTranscriber (local)
PromptStore            → loads /prompts/*.md, front-matter `version:`, renders {{vars}}
CostMeter              → estimate() before a job, record() after each call → api_usage, enforce caps
```

Actor side:

```text
Source (abstract)      → profile(usernames) · posts(username, n) · reels(username, n)
                         · search_users(keyword, n) · hashtag_posts(tag, n)
ApifyOfficialSource    → Actor.call(apify/instagram-*-scraper)
(later) CrawleeSource  → in-house Crawlee + residential proxy, same return types
```

## 4. Caching & "never pay twice"
- **Profiles/posts**: `accounts.last_scraped_at`. Inside the cache window (setting, default 7 days)
  a username is never re-requested unless the job has `force_refresh=true` (the "Refresh" button).
- **Discovery**: every `find_leads` run passes all known usernames (accounts + leads + an
  exclusion list) as `excludeUsernames`.
- **Media**: content-addressed (`sha256`). Already-downloaded assets are skipped.
- **AI analyses**: unique on `(post_id, stage, provider, model, prompt_version)`. A rerun with the same
  model and prompt is a no-op unless forced. Changing the prompt or model makes a new row and keeps the old one.
- **Transcripts**: stored on `media_assets.transcript`. They are never recomputed once present.
- **SERP**: `serp_cache` keyed by `(provider, query_hash)` for 30 days.

## 5. Security notes
- One admin. Argon2id hash. DB-backed sessions (`sessions` table) with a random 256-bit
  token in an httpOnly, Secure, SameSite=Lax cookie. Rotated on login and on password change, which
  kills all other sessions.
- Next.js middleware gates every page and `/api/*` route except `/login`, `/api/health`
  and `/api/webhooks/apify` (that one is verified by secret instead).
- Login rate limit: 5 failed attempts / 15 min / IP in Redis. Postgres is the fallback if Redis is down.
- CSRF: SameSite cookie, plus an Origin-header check on mutating routes.
- Secrets only in `.env`. Settings UI shows `••••abcd` (last 4) and a "set / missing" status.
  API keys entered in the UI are encrypted at rest (AES-GCM with `APP_ENCRYPTION_KEY`).
- Structured JSON logs with a redaction filter for keys, tokens, emails and phones.
