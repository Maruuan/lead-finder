# PROJECT_SPEC.md — IG Lead Finder & Content Intelligence Platform

> Source of requirements, as provided by the project owner on 2026-11-30.
> Changes to scope are recorded in DECISIONS.md, not by editing this file.

## 0. How you (Claude Code) must work

- You are a senior full-stack engineer building a low-cost, production-quality
  internal tool for a marketing agency.
- Work strictly phase by phase. At the end of EVERY phase: stop, summarize what
  you built, list exact commands to run and test it, note known limitations and
  estimated cost per run, then WAIT for my "OK" before the next phase.
- Never assume third-party schemas. Before writing any integration, read the
  current official docs: Apify SDK + API docs, each Apify actor's Input/Output
  schema, Serper/SerpAPI/Decodo docs, Gemini/Anthropic/Ollama API docs.
- If anything is ambiguous, ask me. Do not silently invent requirements.
- Keep a running DECISIONS.md (choices + reasons) and update README.md as you go.
- Commit to git at the end of each phase with a clear message.

## 1. Product overview

I enter an Instagram username (a "seed" brand). The system:

1. Scrapes the profile and recent posts/reels (via my own custom Apify actor).
2. Dissects every post with AI: images directly; reels/videos via keyframes +
   audio transcript + caption.
3. Ranks content with a normalized engagement scoring system.
4. Generates a content-strategy report (UI + PDF).
5. Discovers lookalike business accounts via two channels:
   A) Instagram (relatedProfiles, keyword/hashtag search) through my actor
   B) Google dork search via a pluggable SERP provider
6. Qualifies leads (fit score, opportunity score, contact info, pitch angle).
7. Manages leads (status, notes) and exports CSV.

Top priority: minimal running cost. Cache everything, never re-scrape or
re-analyze unless I explicitly click "Refresh". Show cost estimates before
expensive jobs and enforce hard budget caps.

## 2. Tech stack (propose changes only with strong justification)

- Docker Compose for all services (local dev + VPS deploy).
- web: Next.js (App Router, TypeScript strict), Tailwind, shadcn/ui.
- worker: Python 3.11+ (typed), job processing, ffmpeg, faster-whisper,
  AI calls, PDF generation.
- db: PostgreSQL (migrations via Prisma or Alembic — choose one, document it).
- queue: Redis + one queue lib (RQ or BullMQ — choose one, justify it).
- storage: local Docker volume /data/media (raw media deleted after analysis;
  keep keyframe thumbnails + analysis JSON only).
- actor: separate folder /actor — custom Apify Actor (Python SDK preferred).
- Secrets only in .env; ship a complete .env.example.

Repo layout:
`/web /worker /actor /prompts /docs docker-compose.yml .env.example`

## 3. Phase 0 — Plan (no code yet)

Deliver: architecture diagram (text/mermaid), service responsibilities, full DB
schema, job flow for each pipeline, cost model assumptions. Wait for OK.

## 4. Phase 1 — Skeleton + Auth

- Docker Compose with web, worker, db, redis; /health endpoints.
- DB tables (minimum): users, accounts, posts, media_assets, post_analyses,
  post_scores, reports, lead_searches, leads, lead_events, jobs, api_usage,
  settings.
- Auth: single admin user.
  - On first startup, if no user exists: generate a random 24-char password,
    print it ONCE to worker/web logs, store only a bcrypt/argon2 hash.
    Username from env ADMIN_USERNAME.
  - Login page, httpOnly + secure + sameSite session cookie, every page and
    API route protected, login rate limit (5 attempts / 15 min / IP),
    change-password page, logout.
- Empty dashboard shell: Accounts, Leads, Jobs, Costs, Settings.

## 5. Phase 2 — Custom Apify Actor "ig-lead-finder" (/actor)

Built with the Apify Python SDK, deployable with `apify push`, runnable locally
with `apify run`.

### 5.1 Architecture: orchestrator first

The actor orchestrates official Apify actors via Actor.call():

- apify/instagram-profile-scraper (profile, business fields, relatedProfiles)
- apify/instagram-post-scraper
- apify/instagram-reel-scraper
- apify/instagram-search-scraper
- apify/instagram-hashtag-scraper

Verify each one's current input/output schema first. Put every data source
behind a `Source` interface so any step can later be replaced by an in-house
scraper (Crawlee + Apify residential proxy) WITHOUT changing the actor's
input/output contract.

### 5.2 Modes (input "mode")

1. analyze_account — seedUsername → profile + N posts/reels with full metrics;
   media downloaded immediately (CDN URLs expire) into the actor's key-value
   store; return stable media URLs.
2. find_leads — seedUsername + filters → lookalikes via relatedProfiles
   (recursive, depth 1–2) + keyword/hashtag search → filtered, deduped business
   accounts with light metrics (last 9 posts, no media download).
3. enrich_leads — usernames[] → profile + light metrics.

### 5.3 Input schema (.actor/input_schema.json, UI editors + defaults)

mode, seedUsername, usernames[], excludeUsernames[], regionKeywords[],
languages[], nicheKeywords[], hashtags[], businessOnly (true), minFollowers,
maxFollowers, activeWithinDays, requireContact (false),
maxPostsPerAccount (30), maxLeads (100), relatedDepth (1),
downloadMedia (true for analyze_account, false otherwise), maxBudgetUsd.

### 5.4 Output (one dataset item per account, versioned)

```
{ schemaVersion, username, fullName, bio, followers, following, postsCount,
  isBusiness, category, email, phone, externalUrl, detectedRegion,
  detectedLanguage, matchReasons[], source: relatedProfiles|search|hashtag,
  posts: [{ id, shortcode, type: image|carousel|reel|video, caption,
  timestamp, likes, comments, views, mediaKeys[] }],
  scrapedAt }
```

Also write a run summary to key-value store key OUTPUT:
`{ counts, skipped (private/deleted/filtered + reasons), errors, estimatedCostUsd }`.

### 5.5 Actor rules

- Logged-out scraping only. Never use Instagram login credentials/cookies.
- Hidden likes → null, not 0. Private accounts → skip + log.
- Region/language detection from bio, captions, location tags, external URL
  TLD, phone country code; record which signals matched in matchReasons.
- Dedupe within a run; honor excludeUsernames.
- Retries with exponential backoff on sub-actor failures; one failed account
  never kills the run.
- Track spend continuously; abort cleanly at maxBudgetUsd and return partial
  results.
- Store-ready README.md with example inputs for every mode.

Stop after all 3 modes work locally AND on the Apify platform. Show sample
output and the real cost of a 50-lead find_leads run.

## 6. Phase 3 — App ↔ Actor integration

- `ScraperClient` in worker calls ONLY my actor via Apify API:
  - small jobs: run-sync-get-dataset-items
  - large jobs: async run + Apify webhook to /api/webhooks/apify
    (verify APIFY_WEBHOOK_SECRET), then fetch dataset.
- Upsert results into Postgres; download media from the actor's key-value
  store into /data/media.
- Cache window (setting, default 7 days): never re-request a username inside
  it unless "Refresh" is clicked. Always pass known usernames as
  excludeUsernames for discovery runs.
- Log every external call to api_usage (provider, units, estimated USD).
- UI: "Add account" form → job created → live progress (polling or SSE) →
  account page with profile + posts grid + metrics.

## 7. Phase 4 — Content dissection

### 7.1 Media processing

- Images/carousels: every slide → vision model.
- Reels/videos: ffmpeg scene-detection keyframes (max 12, min 1 per 3s for
  first 3s to capture the hook) + audio extract → faster-whisper (local)
  transcript with language detection.
- Delete raw video after analysis; keep keyframe thumbnails.

### 7.2 AI provider layer

`AnalysisProvider` interface with implementations: Gemini (Flash for
per-post; option to send native video), Anthropic Claude, Ollama (local free
fallback, e.g. a Qwen-VL class model). Model choice configurable per stage in
Settings (per-post analysis, report synthesis, lead qualification).
All prompts live in /prompts as editable templates with {{variables}}, loaded
at runtime, versioned (store prompt version with each analysis).

### 7.3 Per-post analysis — /prompts/post_analysis.md

```
You are an expert social media content strategist. Analyze this Instagram
post using ONLY the provided visuals (images or video keyframes in order),
transcript, caption, and metrics. Return ONLY valid JSON, no prose:
{
"format": "image|carousel|reel|video",
"hook": { "description": "", "hook_type": "question|bold_claim|visual_shock|problem|trend|face_to_camera|text_overlay|other", "strength_1_10": 0 },
"visual_style": { "dominant_colors": [], "composition": "", "people_present": true, "text_overlay": "", "production_quality": "low|mid|high", "aesthetic_tags": [] },
"audio": { "type": "voiceover|music|trending_audio|dialogue|none", "language": "", "key_message": "" },
"content_pillar": "", "topic": "", "emotion_triggered": "",
"cta": { "present": false, "type": "" },
"caption_analysis": { "length": "short|medium|long", "tone": "", "hashtag_count": 0, "emoji_use": "none|light|heavy", "structure": "" },
"why_it_performed": "",
"what_could_be_better": "",
"replicable_pattern": ""
}
Metrics: {{metrics_json}} (includes this post's score vs the account median).
Base "why_it_performed" on the metrics. Do not invent anything not visible.
```

Validate JSON against a schema; on failure retry once with the error; then
mark analysis as failed (never crash the job).

## 8. Phase 5 — Ranking system

Per post:

- engagement_rate = (likes + comments [+ saves if available]) / followers
- view_rate (reels/videos) = views / followers
- conversation_ratio = comments / likes
- Normalize each as ratio to the account's median for that metric.
- composite_score 0–100, weights configurable (defaults: engagement 50%,
  views 30%, conversation 20%; reweight automatically when a metric is null).
- Posts < 72h old: flagged "maturing", excluded from medians and rankings.

Aggregates: by format, content_pillar, hook_type, posting weekday/hour —
show averages WITH sample counts.
Unit tests for all scoring math, including null/hidden metrics.

## 9. Phase 6 — Account report

/prompts/account_report.md receives all post analyses + scores + aggregates
and returns structured JSON with:
executive_summary, brand_identity_and_style, content_pillars (with share %),
top_5_posts (with reasons), bottom_5_posts (with reasons), whats_working,
whats_not_working, format_comparison, posting_cadence, caption_patterns,
recommendations (5, concrete and specific to this account).
UI: report page with thumbnails, metrics, charts (format comparison, score
distribution, cadence). Export to branded PDF (my logo + colors from Settings).

## 10. Phase 7 — Lead discovery

Channel A — Instagram (actor mode find_leads)

- AI generates a suggested keyword + hashtag list from the seed's analysis
  (niche, region, language); I can edit it before running.

Channel B — Google dorks

- `SearchProvider` interface: Serper.dev, SerpAPI, Decodo (SERP).
  Provider + key selectable in Settings.
- Dork generator (editable templates), e.g.:
  `site:instagram.com "{{niche}}" "{{city}}" -inurl:p -inurl:reel -inurl:explore`
  `site:instagram.com "{{niche}}" "{{city}}" "@gmail.com"`
- Parse usernames from result URLs, normalize, then enrich via actor mode
  enrich_leads.

Shared

- Filters: region keywords, language, business only, follower range, category,
  has email/phone, active within N days.
- Dedupe across channels and against existing leads.
- Before running: show estimated cost (actor + SERP); require confirmation
  above a threshold; hard per-job budget cap from Settings.

## 11. Phase 8 — Lead qualification

Light analysis per lead (profile + last 9 posts metrics; no video dissection
unless I click "Deep analyze", which runs the full Phase 4 pipeline).
/prompts/lead_qualification.md returns JSON:

```
{ fit_score_0_100, fit_reasons[], opportunity_score_0_100,
  opportunity_reasons[], pitch_angle (one sentence grounded in their actual
  numbers), suggested_service }
```

Opportunity = real audience but weak/inconsistent content or engagement.
Leads table: sortable/filterable, columns for scores, contact info, source,
status (new/contacted/replied/won/lost), notes, last updated.
Export CSV (filtered view).

## 12. Phase 9 — Polish & ops

- Dashboard: recent jobs, live progress, this month's spend by provider,
  budget remaining.
- Settings: API keys status (never display full keys), model per stage,
  scoring weights, cache window, budget caps, branding.
- "Delete all data" per account and per lead (removes DB rows + media).
- Data retention setting (auto-delete leads' contact data after N days).
- Structured logging, error page for failed jobs with retry button.
- README: setup from zero, env vars, deploying to a VPS with Docker,
  deploying the actor, typical cost per workflow.

## 13. Global engineering rules

- TypeScript strict; Python with type hints + mypy-clean where practical.
- Small focused modules; no file over ~300 lines without reason.
- Every external call: timeout, retry with backoff, cost logged.
- Never hardcode or log secrets.
- Tests: scoring math, JSON validation/parsing, dork URL parsing, dedupe logic.
- Accessibility basics and a clean, minimal UI.
