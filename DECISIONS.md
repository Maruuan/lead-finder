# DECISIONS

| ID | Decision | Reason | Status |
|---|---|---|---|
| D-01 | **Queue: RQ** (Redis) | Every job runs Python (ffmpeg, whisper, AI SDKs, WeasyPrint). RQ is the simplest mature Python queue and has a built-in cron scheduler (RQ ≥ 2.x) for retention jobs. BullMQ's strength is Node, and its Python port is less mature. Node never enqueues directly: it calls an internal `worker-api`, so no cross-language job serialization is needed. | proposed |
| D-02 | Small internal **FastAPI `worker-api`** in the worker image | Gives the web one typed entry point for enqueue and cost estimates. Keeps all third-party keys out of the web container. | proposed |
| D-03 | **Migrations: Prisma** (schema owned in `/web/prisma`) | The web needs generated TS types the most, and Prisma's schema file is the clearest single source of truth. The worker uses hand-written SQLAlchemy 2.0 typed models. A CI test (`test_models_match_db`) migrates a scratch DB and compares columns to catch drift. Alembic was rejected because the TS side would then need introspection (two steps per change). | proposed |
| D-04 | Usernames stored **normalized** (lowercase, no `@`) with a DB `CHECK` + plain unique index | Case-insensitive dedupe without the citext extension (Prisma 7 extension support is preview-only). | **done (P1)** |
| D-05 | Seeds and leads share **one `accounts` table**, and `leads` is a 1:1 CRM layer | A lead can be deep-analyzed with the exact seed pipeline. Cross-channel dedupe is a unique constraint. | proposed |
| D-06 | **Progress via SSE** from web, backed by DB reads every 1 s | No websocket infra. Works through Docker and a reverse proxy. Polling is the fallback. | proposed |
| D-07 | **Sessions in DB** (not JWT), argon2id hashes | One admin, revocable sessions, "log out everywhere" on password change. | proposed |
| D-08 | **Admin bootstrap runs in the web container** at startup (Next.js `instrumentation.ts`), guarded by a Postgres advisory lock | Spec allows web or worker logs. The web owns auth, and the lock prevents double creation. The password is printed once and only the hash is stored. | proposed |
| D-09 | **PDF: WeasyPrint** (HTML/CSS → PDF) in worker | No headless Chrome needed (lighter image). Branding is plain CSS variables. Charts are server-rendered SVG. | proposed |
| D-10 | **Whisper: faster-whisper `small` int8 on CPU**, setting-switchable | Good accuracy/speed on a 4 vCPU VPS. Language detection is included. | proposed |
| D-11 | Actor uses **post-scraper for all posts**. Reel-scraper is called only for reels missing play counts | Avoids paying twice for the same reel. To verify with real output in Phase 2. | to verify |
| D-12 | **Contact info comes from the scraper when it provides it** (owner decision). Phase 2 checks the real outputs of the profile-scraper (incl. `includeAboutSection`) and search-scraper for business email/phone fields. Bio/link parsing is only a fallback, and `matchReasons` records which source was used. | Owner: "contact data if possible through the scraper". | owner-approved, verify in P2 |
| D-13 | **Native-video mode only for Gemini**. Other providers always get keyframes + transcript | Only Gemini accepts video input. | proposed |
| D-14 | **Default model: Gemini Flash (`gemini-3.8-flash`) for every stage**, configurable per stage in Settings | Owner approved Gemini Flash. Flash-Lite / Pro remain selectable. Flash price doubles on 2027‑01‑01 (prices live in settings). | owner-approved |
| D-15 | **Prices live in `settings`**, never in code | Provider prices change. The cost estimate stays editable. | proposed |
| D-16 | **SERP default: Serper** | Cheapest per query for our low volume (2.5k free queries). | proposed |
| D-17 | **Own repository** (`ig-lead-finder`), separate from VC Pulse | Owner decision. | done |
| D-18 | **Apify on-demand (pay-as-you-go, no subscription)**: cost estimates use Free-plan PPE rates | Owner: "scrapers on demand". Rates editable in `settings.apify_prices`. | owner-approved |
| D-19 | **Webhooks optional**: if `PUBLIC_BASE_URL` is empty, the worker polls Apify runs instead | No public domain decided yet. Polling costs nothing extra on Apify. | done (design) |
| D-20 | **Next.js 16 `proxy.ts` = optimistic gate only** (cookie presence). Real checks: `requireUser()` in every page/action and `authed()` on every API route, enforced by a unit test that scans the app folder | Next.js docs: Proxy is not a full authorization layer. | done (P1) |
| D-21 | **Prisma 7.10 (stable)** with the `prisma-client` generator + `@prisma/adapter-pg` (no Rust query engine). Prisma 8 is still RC | Smaller image. Avoid pre-release. | done (P1) |
| D-22 | **RQ 3 with the JSON serializer**; jobs carry only our job UUID; `unique=True` prevents double enqueue; `rq cron` runs maintenance | No pickle deserialization. Idempotent enqueue. | done (P1) |
| D-23 | Login limit counts **failed** attempts (5 / 15 min / IP); success resets it. Client IP is read from `X-Forwarded-For` only when `TRUST_PROXY=true`, otherwise all clients share one bucket | Forwarded headers can't be spoofed to bypass the limit, and the limit fails closed. | done (P1) |
| D-24 | Change-password is also rate-limited, and on success **revokes every session** and reissues one | Stolen-session containment. | done (P1) |
| D-25 | Next.js `instrumentation.register()` seeds default `settings` rows (incl. prices) on start, insert-if-missing | Settings always exist and user edits are never overwritten. | done (P1) |
