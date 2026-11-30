# Cost model (assumptions as of 2026-11-30)

All prices were checked against official pages on 2026-11-30 (sources below).
Prices change, so the app keeps them in `worker/pricing.yaml`, not in code, and
`api_usage` stores both the estimate and, where the provider reports it, the
actual charge. **Phase 2 replaces these estimates with the measured cost of a
real 50-lead run.**

## Unit prices

| Item | Price | Source |
|---|---|---|
| Apify IG actors (profile, post, reel, search, hashtag) | pay-per-result, **$2.60/1k (Free plan), $2.30/1k (Starter)**; platform usage included | each actor's README pricing section on apify.com/apify/… |
| Apify compute (my orchestrator actor) | $0.20 per CU (1 CU = 1 GB·h) on Free/Starter | apify.com/pricing |
| Apify plan | Free $0 incl. $5 credit · Starter $19/mo incl. $19 credit; credit doesn't roll over | apify.com/pricing |
| Serper.dev | 2,500 free queries, then $1.00/1k (50k pack, valid 6 months) | serper.dev |
| SerpAPI | 250 free/month; Starter $25/mo for 1,000 searches ($25/1k) | serpapi.com/pricing |
| Decodo SERP | **unverified**: Web Data API ≈ $0.50/1k at the lowest paid tier | decodo.com/scraping/serp/pricing |
| Gemini 3.5 Flash-Lite | $0.30 in / $2.50 out per 1M tokens | aistudio.google.com/docs/pricing |
| Gemini 3.6 / 3.8 Flash | $0.75 / $3.75 until 2026-12-31 → **$1.50 / $7.50 from 2027-01-01** | same |
| Gemini image / video / audio tokens | 258 per image tile (≤768×768) · ≈263/s video · 32/s audio | aistudio.google.com/docs/tokens |
| Claude Haiku 5.5 | $0.10 in / $0.50 out per 1M (prompts ≤100k tokens) | platform.claude.com pricing |
| Claude Sonnet 5.5 | $2 in / $10 out per 1M | same |
| Claude image tokens | ≈ width×height/750 → ≈786 per 768×768 frame | Anthropic vision docs (to be checked in Phase 4) |
| faster-whisper, ffmpeg, Ollama | $0 (runs on the VPS CPU) | — |
| VPS | ≈ $10–25/mo for 4 vCPU / 8 GB (enough for whisper `small` int8) | — |

faster-whisper `small` int8 on an 8-thread desktop CPU transcribes 13 min of
audio in ~1m42s (≈0.13× real time). Expect ~2–3× slower on a mid-range VPS.

## Per-step assumptions

**Scraping (Starter prices; Free is ~13% higher)**
- Profile: 1 result. Its `latestPosts` gives up to 12 recent posts with
  metrics, which is enough for **light lead metrics without any post-scraper
  call** (DECISIONS D-11).
- Posts: 1 result per post. Reels may need the reel scraper for play counts —
  worst case 2 results per reel (verified in Phase 2).
- My orchestrator actor: 256 MB, ~10 min wall-clock → 0.04 CU ≈ $0.01 per run.
- Media in the actor's key-value store: deleted after the worker copies it;
  storage cost is negligible (verified in Phase 2).

**Per-post AI analysis**
- Reel: 12 keyframes + ~400-token transcript + ~1.5k-token prompt/caption/metrics;
  output ~800 tokens.
- Carousel: average 4 slides.
- Gemini 3.5 Flash-Lite: reel ≈ 5k in → **≈ $0.0035**, carousel ≈ $0.0028.
  Native video (30 s) adds ≈ 7.9k tokens → +$0.0024.
- Claude Haiku 5.5: reel ≈ 11.4k in (Claude image tokens are larger) → **≈ $0.0015**.
- Ollama: $0, slower and lower quality.

**Report synthesis**: 30 analyses × ~700 tokens + aggregates ≈ 25k in, 4k out.
Sonnet 5.5 ≈ $0.09 · Gemini 3.6 Flash ≈ $0.03 (≈ $0.07 from Jan 2027) · Haiku 5.5 ≈ $0.005.

**Lead qualification**: text only, ~2k in / 400 out per lead.
Haiku 5.5 ≈ $0.0004 · Gemini 3.5 Flash-Lite ≈ $0.0016.

**Keyword suggestions**: one call, ~3k in / 500 out → < $0.01.

## Per-workflow estimates

| Workflow | Scraping | AI | Total |
|---|---|---|---|
| Analyze 1 account, 30 posts (mix of reels and carousels), report on Sonnet | $0.07–0.14 | per-post $0.05–0.11 + report $0.09 | **≈ $0.21–0.34** |
| Same, report on Gemini Flash / Haiku | $0.07–0.14 | $0.05–0.14 | **≈ $0.12–0.28** |
| Re-open / re-render that report inside the cache window | $0 | $0 | **$0** |
| Find 50 leads, Instagram channel: ~150 candidate profiles (relatedProfiles + search) → filters → 50 | ≈ $0.35 profiles + ≈ $0.25–0.60 search results + $0.01 compute | keywords < $0.01 | **≈ $0.60–1.00** |
| Find leads, Google channel: 20 dorks × 1 page + enrich 100 usernames | Serper $0.02 (free for the first 2,500) + $0.23 | — | **≈ $0.25** |
| Qualify 50 leads (light) | $0 if fresh, else ≈ $0.12 | $0.02–0.08 | **≈ $0.02–0.20** |
| Deep analyze 1 lead | as "Analyze 1 account" | | **≈ $0.12–0.34** |

**A typical month** (10 seed accounts analyzed, 500 leads found and qualified):
≈ $3 analyses + ≈ $8 discovery + ≈ $1 qualification ≈ **$12 in usage**, plus
the VPS and either Apify Free (if usage stays under $5) or Starter ($19, which
includes $19 of usage).

## Biggest cost risks and mitigations
1. **Candidate fan-out in find_leads**: relatedProfiles at depth 2 can grow
   ~80× per level. Mitigation: depth 1 by default; the actor stops queuing
   candidates at `maxLeads × 3`; `maxBudgetUsd` passed to each `Actor.call` as
   `max_total_charge_usd`.
2. **Re-scraping**: cache window + `excludeUsernames` (spec §6).
3. **Gemini Flash price doubling on 2027-01-01**: the per-stage model setting
   lets you switch; Flash-Lite or Haiku are the cheap defaults.
4. **Paid-only actor options**: some inputs (`includeAboutSection`, music data,
   share counts, hashtag pagination beyond the first page) need a paid Apify plan.
