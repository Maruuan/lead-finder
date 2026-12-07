# Job flows (Phase 0)

Common rules for every job:
- The web creates a `jobs` row (`queued`) and calls `worker-api /jobs/{id}/enqueue`.
- The worker sets `running`, updates `progress`/`stage`/`heartbeat_at`, and records `api_usage` per call.
- `CostMeter` checks `spent_usd + next_estimate <= budget_cap_usd` before each paid call.
  If the check fails, the job stops with status `aborted_budget` and partial results are kept.
- Per-item failures are logged in `result.errors[]`. Only infrastructure errors fail the job.
- Each external call has a timeout, 3 retries with exponential backoff plus jitter, and retries only on 429/5xx/timeouts.

## 1. Analyze account (seed)

```mermaid
sequenceDiagram
  participant U as UI
  participant W as web
  participant Q as worker
  participant A as Apify actor
  U->>W: Add account "@brand" (Refresh? no)
  W->>W: cache check: last_scraped_at within window → just open page
  W->>Q: job analyze_account (est. shown first if > confirm threshold)
  Q->>A: run analyze_account {seedUsername, maxPostsPerAccount:30, downloadMedia:true, maxBudgetUsd}
  Note over Q,A: ≤ ~60s expected → run-sync-get-dataset-items<br/>else async run + webhook (fallback: poll run status)
  A-->>Q: dataset item (profile + posts + mediaKeys)
  Q->>Q: upsert accounts/posts; media_assets(pending)
  Q->>A: GET KV records → /data/media (sha256 dedupe)
  Q->>Q: enqueue child: score_account → dissect_posts
```

Then `dissect_posts` runs one sub-task per post on the `media`/`ai` queues:
1. **image / carousel**: all slides are downscaled (max 1024px) and go to the vision model.
2. **reel / video**:
   - ffmpeg scene detection (`select='gt(scene,0.3)'`) plus forced frames at 0s, 1s, 2s (the hook rule: ≥1 per
     second in the first 3s). Cap at 12 frames, evenly thinned if more. Save as 512px JPEG thumbnails.
   - Extract audio (16 kHz mono wav) and run faster-whisper (`small`, int8, CPU) to get the transcript and language.
   - Optional "native video" mode (Gemini only): upload the mp4 instead of keyframes.
   - Delete the raw mp4 and wav. Keep the keyframes.
3. Build the metrics JSON (the post's score vs the account median, from `post_scores`). Render `post_analysis.md`.
4. Call `AnalysisProvider`, then validate against the JSON Schema. If invalid, retry once with the validation error.
   If it is still invalid, store `post_analyses.status=failed`.
5. When all posts are done, the parent job finishes and the UI offers "Generate report".

## 2. Scoring (`score_account`, pure SQL + Python, no external cost)
Exclude posts younger than 72h (`is_maturing`). Compute per-metric medians, the normalized ratios and the weighted
composite with null re-weighting, then upsert `post_scores`. Aggregates (by format, pillar, hook_type,
weekday/hour, all with n) are computed on read. Runs after every ingest and every analysis.

## 3. Report (`build_report` → `render_pdf`)
Gather analyses + scores + aggregates and render `account_report.md` into the report model. Validate, store `reports`,
then render the PDF with WeasyPrint using HTML/CSS branding from Settings and charts drawn as server-side SVG.
Analyses are cached, so regenerating a report only costs the synthesis call.

## 4. Find leads (Channel A — Instagram)
1. **Keyword suggestion** (cheap AI call): from the seed's analyses, propose nicheKeywords,
   hashtags, regionKeywords and language. The user edits them in the UI.
2. **Estimate**: `worker-api /estimate` computes the actor + AI cost. If it is above `confirm_above_usd`, the user must confirm.
3. Async actor run `find_leads` with `excludeUsernames = all known usernames`, filters,
   `maxLeads`, `relatedDepth` and `maxBudgetUsd = per-job cap − AI reserve`. Apify calls the webhook at
   `/api/webhooks/apify`. The web verifies the secret and enqueues `ingest_actor_run`.
   Without a public URL in local dev, the worker polls the run instead.
4. Ingest: upsert accounts (light posts, `is_light=true`), create or merge `leads`
   (the unique account_id dedupes across searches and channels), write `lead_search_hits`.
5. Enqueue `qualify_leads`.

## 5. Find leads (Channel B — Google dorks)
1. Render the dork templates with {{niche}}, {{city}}, … The user can edit them, then the estimate step.
2. `SearchProvider.search(q, pages)` with `serp_cache` lookup first.
3. Parse result URLs to usernames: keep `instagram.com/{user}/` only, drop
   `p|reel|reels|explore|stories|tv|accounts|about|legal|…`, normalize and validate against `^[a-z0-9._]{1,30}$`.
4. Dedupe against known accounts/leads, then actor `enrich_leads` for the new ones (batched, capped by `maxLeads`).
5. Ingest, then qualify, the same as A.4–A.5.

## 6. Lead qualification (`qualify_leads`)
For each new or stale lead: take the profile plus its last 9 posts' metrics (no media) and compute light
scores (median ER, cadence, format mix). Render `lead_qualification.md` and call the cheap model. Validate,
then store on `leads`. Batch about 5 leads per call to cut prompt overhead. Each lead is still validated separately.
**Deep analyze** (button) = run flow 1 for that username with `force_refresh`.

## 7. Scheduled
- `purge_contacts` (daily 03:00): retention.
- `reap_stuck_jobs` (every 5 min): heartbeat older than 10 min → `failed`. A retry button appears in the UI.
- `sweep_media` (weekly): files with no DB row, and raw videos older than 24h.

## 8. Clinic research (`research_clinic`, `research_clinics`, queue `ai`) — M2

```
clinic → SiteReader (public IPs only, robots.txt, ≤4 pages) → sources rows (one per page)
       + linked Instagram stats (accounts/posts already in the DB; no new scrape)
       → EvidenceSet [web:1..n, web:links, ig:profile]
       → prompts/clinic_research.md → Ollama /api/chat (format = BRIEF_SCHEMA)  — guard: P+B ⇒ local only
       → jsonschema check (1 retry) → enforce_citations (uncited → hypotheses)
       → research_profiles (version+1, details = evidence/services/marketing/signals/ai_status)
       → contact_points (website email/phone, class B) · contacts (named people, class P, unverified) · accounts (IG link)
       → lead_scores (deterministic, with reasons) · status new → researching · audit "clinic_researched"
```
If the AI fails (not reachable, invalid twice, or a guard refusal), the facts-only brief is saved and scored anyway.
`research_clinics` takes `clinic_ids` or `status` + `limit` (default `new`, 50). One clinic's error never stops the batch.

## 9. Rescore (`score_clinics`, queue `default`) — M2
Recomputes `lead_scores` for every clinic from saved data (`clinic_scoring` settings). No network, no AI, $0.

## 10. Plan field visits (`plan_field_visits`, queue `ai`) — M3
Params: `day`, `city` + optional `area`, `max_visits` (≤30), or `clinic_ids`; `assigned_to`.
```
branches in city/area ⨝ clinics → exclusions (suppressed · already planned · status · visited <21 d unless follow-up due)
→ priority (follow-up due, score) → top N → group by area → nearest-neighbour order
→ per stop: facts (branch, score, research, people, IG, history) + local-AI script (prompts/visit_brief.md; standard script fallback)
→ field_visits(status planned, route_cluster "day · area", brief_snapshot frozen) → audit "field_visits_planned"
```
The outcome is recorded in the web app (`recordOutcomeAction`) in one transaction. See DECISIONS D-56/57.

## 11. Outreach (M5)
- `draft_outreach` (ai): approved campaign + latest approved template → permissions on channel (active, unexpired) ⨝ clinics (status, cities, min score) − suppressed − already in campaign → render template (+ local-AI personal line from cited findings) → `outreach_messages` state `drafted`.
- `outreach_gate` (default): `mode=check` runs `gate.check` (approved → eligible, or reasons saved). `mode=send_manual` runs `gate.attempt_send` with a no-op sender → `sent` (permission retention +3 years, outbound interaction) or `blocked` (reasons + audit `send_blocked`). Only approved/eligible/blocked messages are touched.
- `classify_reply` (ai): stores `ai_suggestion` + `ai_note` on the reply. A person confirms it in the web app, which applies the effects.

## 12. Analytics (M6) — no job

Analytics runs no worker jobs. The `/analytics` page reads the database directly:
- `research_profiles`, `lead_scores`, `field_visits`, `permissions`, `outreach_messages`, `interactions`, `api_usage` joined to `jobs`;
- opportunities joined to `opportunity_stage_history`, which a trigger keeps up to date.

Settings key `analytics` holds the cost assumptions and targets. Changes are saved from the page and audited as `settings_changed`. Recording a retainer end writes `opportunities.retainer_ended_at`, sets the clinic status to `closed`, and audits it as `retainer_ended`.
