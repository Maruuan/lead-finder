# Menes Lab — Acquisition Platform

> Clinic acquisition for Menes Lab: market intelligence, field visits, founder approvals and pipeline, with a compliance gate. The Instagram lead finder below is now its social-research module. Plan: [docs/MENES_LAB_PLAN.md](docs/MENES_LAB_PLAN.md).

## Run it on your computer (recommended for the pilot)
1. Install and start **Docker Desktop**.
2. Start the app (Windows):
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\start-local.ps1
   ```
   On Mac or Linux:
   ```bash
   bash start-local.sh
   ```
3. The script creates `.env` with random secrets, builds, starts, prints the one-time admin password and opens http://localhost:3000.

Don't delete `.env` once the database exists. The database password is in it.

# (module) IG Lead Finder & Content Intelligence

Internal tool for a marketing agency. Give it an Instagram username and it:

1. Scrapes the account through a custom Apify actor.
2. Dissects every post with AI.
3. Ranks the content.
4. Writes a strategy report (UI + PDF).
5. Finds and qualifies lookalike business accounts as leads.

The design goal is the lowest possible running cost: everything is cached, budgets are hard caps, and you see estimates before anything expensive runs.

## Status

| Phase | State |
|---|---|
| 0 — Plan | done ([docs/](docs/)) |
| 1 — Skeleton + auth | **done**: compose stack, full DB schema, admin auth, dashboard shell, job round trip |
| 2 — Apify actor | **done, live on Apify** (actor `BhJHdtyywfaBVAwA0`), with real runs measured (docs/COST_MODEL.md) |
| M0 — Menes Lab foundation | **done**: full schema, sending gate, AI data-class guard, append-only audit, Compliance page |
| M1 — Clinic import | **done**: CSV import (Arabic/English), dedupe, branches, provenance, review list |
| 3 — App ↔ actor | **done** against a fake Apify API: Add account → live progress → account page; cache, refresh, budget caps, webhook + polling. The real-Apify check is pending a token |

## Services

```
web         Next.js 16 (App Router, TS strict, Tailwind 4, shadcn/ui-style components) — UI, auth, read APIs
migrate     one-shot `prisma migrate deploy` (Prisma 7) before web/worker start
worker-api  FastAPI, internal only — enqueue jobs, /health
worker      RQ 3 worker (queues: default, media, ai) — all pipelines, ffmpeg installed
scheduler   `python -m app.scheduler` — Apify run poller, stuck-job reaper, requeue safety net (retention later)
db          Postgres 16
redis       Redis 7 (queues + login rate-limit counters)
```

Architecture, schema, flows and costs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md),
[docs/DB_SCHEMA.md](docs/DB_SCHEMA.md), [docs/JOB_FLOWS.md](docs/JOB_FLOWS.md),
[docs/COST_MODEL.md](docs/COST_MODEL.md). Choices and reasons are in [DECISIONS.md](DECISIONS.md).

## Deploy to a server (HTTPS link)
See **[docs/DEPLOY.md](docs/DEPLOY.md)**. It's one install script on a fresh Ubuntu server, with automatic HTTPS, a firewall and a demo mode.

## Run it (Docker)

Requirements: Docker with Compose v2.

```bash
cp .env.example .env
```

Fill in `.env`. At minimum set these three:
- `POSTGRES_PASSWORD`
- `INTERNAL_API_TOKEN` (generate it with `openssl rand -hex 32`)
- `ADMIN_USERNAME`

```bash
docker compose up -d --build
```

The admin password is generated on the first start and printed **once**:

```bash
docker compose logs web | grep -A4 "admin account created"
```

Open http://localhost:3000, sign in, and change the password (Settings → Password).
If you lose the password before changing it, run the commands below. Deleting the `users` row makes the next start generate and print a new one.

```bash
docker compose exec db psql -U igl -d igl -c "DELETE FROM users;"
```

```bash
docker compose restart web
```

### Health checks

```bash
curl -s localhost:3000/api/health
```

```bash
docker compose exec worker-api python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8000/health').read().decode())"
```

```bash
docker compose ps
```

The first returns `{"status":"ok","db":true,"redis":true}`. The second also reports ffmpeg. The third should show all services as healthy or up.

### Try it without an Apify account (demo mode)
A fake Apify API (`worker/devtools/fake_apify.py`, same endpoints, canned data) can stand in for the real one:

```bash
docker compose -f docker-compose.yml -f docker-compose.fake-apify.yml up -d --build
```

Then go to Accounts → analyze any username. These usernames trigger special cases:
- `private_acc`: the account is private.
- `slow_acc`: the Apify run runs long and the worker picks it up by polling.

### Connect the real Apify actor
1. Deploy the actor (`cd actor && apify login && apify push`).
2. In `.env`, set `APIFY_TOKEN` and `APIFY_ACTOR_ID` (`<your-apify-username>/ig-lead-finder`).
3. Optional: set `PUBLIC_BASE_URL` (your HTTPS URL) and `APIFY_WEBHOOK_SECRET` so long runs report back by webhook. Without them, the worker checks Apify every minute.
4. Run `docker compose up -d`.

### Smoke test
Jobs → **Run test job**. A `ping` job goes from web to worker-api, through Redis/RQ to the worker, and back to Postgres. Its status should go queued → running (25/50/75%) → succeeded within about 2 s.

## Local development (without Docker for the apps)

Start the backing services:

```bash
docker compose up -d db redis migrate
```

Expose the DB port for local tools with a `docker-compose.override.yml` if needed.

### Web

```bash
cd web && npm ci && npx prisma generate
```

```bash
npm run dev
```

The web app reads `DATABASE_URL`, `REDIS_URL`, `ADMIN_USERNAME`, `WORKER_API_URL` and `INTERNAL_API_TOKEN` from the environment.

### Worker

```bash
cd worker && python3.12 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
```

Run each of the following in its own terminal:

```bash
uvicorn app.api:app --port 8000
```

```bash
rq worker -S json --url "$REDIS_URL" default media ai
```

```bash
python -m app.scheduler
```

## Tests

### Web
```bash
cd web && npm test
```

Covers password generation and hashing, the password policy, session tokens, the rate limiter, and a guard test that fails if any page, API route or server action is left unprotected.

```bash
cd web && npm run typecheck
```

### Worker
```bash
cd worker && DATABASE_URL=... REDIS_URL=... pytest
```

Covers log redaction and the end-to-end enqueue → run → DB update path, plus the stuck-job reaper. Tests that need the DB and Redis are skipped when they're not available.

```bash
cd worker && mypy app
```

## Schema changes
Prisma owns migrations. Edit `web/prisma/schema.prisma`, then create a migration:

```bash
cd web && npx prisma migrate dev --name <change>
```

Then update the matching SQLAlchemy mapping in `worker/app/db.py`.

## Security notes
- Single admin, argon2id hash. The generated password is printed once and only the hash is stored.
- DB-backed sessions. The cookie is a random 256-bit token (only its SHA-256 is stored), httpOnly, Secure and SameSite=Lax. Sessions are revoked on logout, and all of them are revoked on password change.
- Login is limited to 5 failed attempts per 15 minutes per IP. Behind a reverse proxy, set `TRUST_PROXY=true`. Without it, all clients share one bucket, which is stricter, never looser.
- Every page, API route and server action checks the session. Mutating API calls also require a same-origin `Origin` header.
- `COOKIE_SECURE=true` works on `http://localhost` (browsers treat localhost as secure). On a server, use HTTPS. The VPS reverse-proxy guide arrives in Phase 9.

## Layout
```
/web       Next.js app + Prisma schema/migrations
/worker    Python worker, worker-api, scheduler
/actor     Apify actor "ig-lead-finder" (Phase 2)
/prompts   AI prompt templates (Phase 4+)
/docs      design docs
```
