# Cost model

## Measured on the real platform (2026-12-06, FREE plan)
| Run | Result | Real cost |
|---|---|---|
| `analyze_account`, 5 posts (natgeo) | 5 posts, 13 media files, 54 s | **$0.017** (profile $0.0026 + 5 posts $0.0135 + actor $0.0008) |
| `find_leads`, related profiles only | 0 leads: **Instagram no longer shows related profiles to logged-out visitors** | $0.003 |
| `find_leads`, 1 keyword + 1 hashtag, maxLeads 10 | 37 candidates → 4 leads (33 were personal/creator accounts), 2 min | **$0.149** |

**50 leads, extrapolated:** about $0.6–1.0 for a niche where most accounts are businesses (clinics), and about $1.9 for a creator-heavy niche (the measured pass rate was 4/37). A clinic-niche run is still to be done (see the plan, Q2).


> Phase 2 update: the per-event prices below come from each actor's public pricing record (Free tier, 2026-11-29). The actor reads them live at start. A measured 50-lead run will replace the estimates once an Apify token is available.

## Phase 0 assumptions

All numbers are **estimates to be replaced by measurements** in Phase 2 (actor) and Phase 4 (AI).
Prices were read from official pages on 2026‑11‑29. None are hard-coded in code: they live in
`settings.model_prices` / `settings.apify_prices` and can be edited in the UI.

## Unit prices used

| Item | Price | Source / note |
|---|---|---|
| apify/instagram-profile-scraper | $2.60 / 1k profiles (Free) · $2.30 (Starter) · "from $1.60" on higher plans | PPE, no platform usage charged. Returns `relatedProfiles`, `latestPosts` (12), `isBusinessAccount` |
| apify/instagram-post-scraper | **$1.70 / 1k basic + $1.00 / 1k `post-details`** = $2.70 detailed (Free) | per the actor's pricing record, read 2026-11-29. `likesCount = -1` when hidden → we store null |
| apify/instagram-reel-scraper | $2.60 / 1k (Free) **+ $0.001 per run (`actor-start`)** | transcript/video-download add-ons are extra → **we don't use them** (local whisper) |
| apify/instagram-search-scraper | $2.70 / 1k (Free) · $2.30 (Starter) · from $1.50 | max 250 results/keyword |
| apify/instagram-hashtag-scraper | $2.60 / 1k (Free) · $2.30 (Starter) · from $1.90 | returns `ownerUsername`. **Free plan: first page of results only** |
| My orchestrator actor compute | ~$0.3–0.4 per CU (1 GB·h); run at 512 MB | mostly idle waiting on sub-runs |
| Gemini 3.8 Flash | $0.75 in / $3.75 out per 1M tokens **until 2026‑12‑31**, then $1.50 / $7.50 | default for per-post analysis + report |
| Gemini 3.5 Flash-Lite | $0.30 in / $2.50 out per 1M | cheap option for lead qualification and keywords |
| Gemini 3.1 Pro (preview) | $2.00 in / $12.00 out per 1M (≤200k) | optional for reports |
| Anthropic Claude | per Settings table | prices entered when the provider is configured |
| Ollama (local) | $0 marginal | slow on a CPU-only VPS; fallback only |
| faster-whisper (local, `small` int8) | $0 marginal | ~10–20 s CPU per 30 s reel on 4 vCPU |
| Serper.dev | ~$1.00 / 1k queries (50k pack); 2,500 free | |
| SerpAPI | $25/mo for 1,000 searches (= $0.025/query); free 250/mo | |
| Decodo SERP | ~$1.25 / 1k requests (entry tier) | |

Token assumptions: ~560 tokens per image/keyframe at medium resolution (to verify per model), prompt plus
caption plus transcript ~1.5k tokens, output ~800 tokens plus ~500 thinking (thinking budget set low).

## Per-workflow estimates

### A. Analyze one account (30 posts: 15 reels, 10 images, 5 carousels) → report
| Step | Cost |
|---|---|
| Apify: 1 profile + 30 posts (post-scraper covers reels; reel-scraper only if play counts are missing, see D-11) | ≈ $0.085 |
| Orchestrator compute + KV media (~150–300 MB, kept briefly) | ≈ $0.02–0.05 |
| Per-post AI, Gemini Flash (reel ≈ $0.011, image ≈ $0.006, carousel ≈ $0.008) | ≈ $0.27 (≈ $0.54 after Jan 2027) |
| Report synthesis, Flash (~24k in / 6k out) | ≈ $0.04 (Pro ≈ $0.12) |
| **Total** | **≈ $0.40–0.45** (Flash-Lite everywhere ≈ $0.25; Ollama ≈ $0.12, Apify only) |
| Re-opening, re-scoring, re-rendering PDF | $0 (cached) |

### B. Find 50 leads, Channel A (Instagram), relatedDepth 1
| Step | Cost |
|---|---|
| Seed profile → relatedProfiles (~60 candidates) → profile-scraper enrich (latestPosts give the light metrics) | ≈ $0.16 |
| 4 keywords × 30 users via search-scraper (results already include bio, followers, latestPosts) | ≈ $0.32 |
| 3 hashtags × 40 posts → ~80 unique owners → profile enrich | ≈ $0.31 + $0.21 |
| Orchestrator compute (~10 min) | ≈ $0.03 |
| Keyword suggestion + qualification (Flash, 5 leads per call) | ≈ $0.12 |
| **Total** | **≈ $1.0–1.3 (~$0.02–0.03 per qualified lead)**. If filter pass-rates are low it can reach ~$2, and the hard cap stops it |

The actor stops early once `maxLeads` passing accounts exist, so the real cost is often lower.

### C. Channel B (Google dorks), 10 dorks × 1 page → ~60 new usernames
SERP ≈ $0.01 (Serper) / $0.25 (SerpAPI) / $0.0125 (Decodo), plus enrichment of 60 profiles ≈ $0.16, plus
qualification ≈ $0.15. **Total ≈ $0.3–0.6.**

### D. Example month
20 seed analyses + 1,000 leads ≈ 20 × $0.45 + 20 × $1.2 ≈ **$33/mo variable**, plus VPS (~$10–20/mo for
4 vCPU / 8 GB), plus the Apify subscription if not on Free.

## Budget enforcement
- `budget.per_job_cap_usd` → passed to the actor as `maxBudgetUsd` (minus the AI reserve) and enforced by `CostMeter`.
- `budget.confirm_above_usd` → the UI shows the estimate and requires a click to confirm.
- `budget.monthly_cap_usd` → jobs refuse to start once the month's `api_usage` sum plus the estimate is above the cap.
- After each Apify run the worker reads the run's real usage (to be verified in Phase 2) and stores it as
  `api_usage.actual_usd`. The dashboard shows estimated vs actual.
