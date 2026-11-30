# Job flows

Every pipeline follows the same skeleton:

```
UI action → web API route (auth) → worker-api POST /estimates → UI shows cost
  → (confirm if ≥ threshold) → worker-api POST /jobs → jobs row + RQ enqueue
  → worker runs steps, updating jobs.progress, writing api_usage per call
  → succeeded | partial (budget cap) | failed (error + Retry button)
```

Budget guard (`guard.charge(job, est_usd)`) runs before every billable call:
it fails the step if `spent + est > budget_cap_usd` or the monthly cap would be
exceeded, and the job ends `partial` with whatever it already saved.

## 1. Analyze account (spec phases 3–6)

```mermaid
sequenceDiagram
  autonumber
  actor Me
  participant Web
  participant WAPI as worker-api
  participant W as worker
  participant Act as my actor
  participant DB as Postgres
  participant AI as AnalysisProvider

  Me->>Web: Add account "brand" (N posts)
  Web->>WAPI: POST /estimates {analyze_account}
  WAPI-->>Web: actor $, AI $, total, cached?
  Me->>Web: Confirm
  Web->>WAPI: POST /jobs
  WAPI->>DB: jobs(queued) ; RQ enqueue
  W->>DB: cache check: accounts.last_scraped_at within window?
  alt fresh and no force_refresh
    W->>DB: reuse posts, skip scrape
  else stale / new / Refresh
    W->>Act: run mode=analyze_account (sync ≤ 5 min, else async+webhook)
    Act-->>W: dataset item + OUTPUT summary
    W->>DB: upsert account, posts, media_assets(pending)
    W->>Act: GET media from key-value store
    W->>DB: media_assets(stored)
  end
  loop each post without analysis for (prompt_version, model)
    W->>W: image: slides → vision ; reel: ffmpeg keyframes + audio → faster-whisper
    W->>AI: post_analysis prompt
    AI-->>W: JSON → schema validate (retry once with error) → ok | failed
    W->>DB: post_analyses ; delete raw video/audio
  end
  W->>DB: compute post_scores (pure function, no cost)
  W->>AI: account_report prompt (analyses + scores + aggregates)
  W->>DB: reports(ok) ; render PDF on demand
  W->>DB: jobs(succeeded)
  Web-->>Me: SSE progress → account page, report page
```

Child jobs: `analyze_account` fans out `analyze_posts` (queue `ai`, media work
on queue `media`), then `score_account`, then `build_report`. Each child is
independently retryable; a failed post analysis never fails the parent.

Keyframes (spec §7.1): `ffmpeg` scene detection (`select='gt(scene,0.3)'`),
plus forced frames at 0 s, 1 s, 2 s (hook), capped at 12, downscaled to 768 px
for the model and 480 px WebP for storage. Audio → 16 kHz mono WAV →
faster-whisper (`small`, int8 on CPU) with language detection. When
`analysis.send_native_video` is on and the stage uses Gemini, the video file is
sent natively instead of keyframes (transcript still made locally for the
report).

## 2. Find leads (spec phase 7)

```mermaid
flowchart TD
  A[Seed account page: Find leads] --> B[AI suggests keywords + hashtags<br/>from seed analysis: niche, region, language<br/>prompt keyword_suggestions.md]
  B --> C[I edit keywords, hashtags, dork templates, filters]
  C --> D[POST /estimates: actor results × price + SERP queries × price]
  D -->|below threshold or confirmed| E[lead_searches running]
  E --> F[Channel A: actor mode=find_leads<br/>relatedProfiles depth 1–2 + keyword/hashtag search<br/>excludeUsernames = all known accounts]
  E --> G[Channel B: render dorks → SearchProvider<br/>serp_cache first → parse instagram.com/<username> URLs<br/>normalize, drop reserved paths p/ reel/ explore/ stories/]
  G --> H[new usernames − known − excluded → actor mode=enrich_leads]
  F --> I[merge both channels]
  H --> I
  I --> J[apply filters in worker too<br/>actor filters + local re-check]
  J --> K[dedupe by ig_user_id, then username<br/>against accounts + leads]
  K --> L[upsert accounts kind=lead, leads status=new,<br/>lead_search_results with source + match_reasons]
  L --> M[optional: qualify_leads job]
```

Username parsing from SERP URLs is a pure, unit-tested function: accepts
`instagram.com/<u>`, `www.`/`m.` hosts, trailing slashes and query strings;
rejects `p/`, `reel/`, `reels/`, `tv/`, `explore/`, `stories/`, `accounts/`,
`about/`, `legal/`, `directory/`, and anything not matching IG's username rule
(`[a-z0-9._]{1,30}`, no leading/trailing dot, no `..`).

## 3. Qualify leads (spec phase 8)

```
qualify_leads(lead_ids)
  for each lead:
    if account scraped within cache window → reuse, else enrich_leads batch (light: last 9 posts)
    compute light metrics: median ER, view rate, posting frequency, consistency, last post age
    guard.charge(est) → AnalysisProvider.qualify_lead(lead_qualification.md)
    validate JSON (retry once) → leads.fit_*, opportunity_*, pitch_angle, suggested_service
    lead_events(qualified)
```

"Deep analyze" on a lead runs flow 1 against that account (full dissection).

## 4. Large actor runs (async + webhook)

```
worker: POST /v2/acts/<me>~ig-lead-finder/runs with ad-hoc webhook
        (ACTOR.RUN.SUCCEEDED|FAILED|ABORTED|TIMED_OUT → https://<host>/api/webhooks/apify,
         header X-Webhook-Secret)
        → jobs.status = awaiting_webhook, jobs.apify_run_id
web:    /api/webhooks/apify → constant-time compare secret → POST worker-api /webhooks/apify
worker-api: enqueue `ingest_actor_run(job_id, run_id)`
worker: fetch dataset items (paged) + OUTPUT → same upsert path as sync runs
safety: a poller checks runs stuck in awaiting_webhook > 15 min (lost webhook)
```

Small runs (≤ ~5 min expected) use `run-sync-get-dataset-items` directly.
Local development without a public URL: the poller handles completion, so
webhooks are optional there.

## 5. Maintenance jobs

| job | trigger | does |
|---|---|---|
| `purge_retention` | nightly | null contact fields on old lead-only accounts |
| `delete_account_data` / `delete_lead_data` | UI button (confirm dialog) | rows + `/data/media/...` |
| `reconcile_queue` | worker start + every 5 min | re-enqueue `queued` jobs missing from RQ; time out stuck `running` jobs |
| `render_pdf` | UI "Export PDF" | HTML template + branding → WeasyPrint → `reports.pdf_path` |

## 6. Failure rules
- Every external call: timeout, retry with exponential backoff + jitter on
  network/5xx/429 (max 3), never on 4xx validation errors.
- One bad account/post is logged and skipped; the job continues.
- AI JSON: validate → on failure retry once with the validator error appended →
  else `post_analyses.status = failed`; job continues.
- Budget cap: stop starting new billable work, persist what exists, job `partial`.
