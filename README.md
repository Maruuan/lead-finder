# IG Lead Finder & Content Intelligence

Internal tool for a marketing agency. Enter an Instagram username (a "seed"
brand) and it:

1. scrapes the profile and recent posts/reels through a custom Apify actor,
2. dissects every post with AI (images directly; reels via keyframes + local
   transcript + caption),
3. ranks content with a normalized engagement score,
4. writes a content-strategy report (UI + branded PDF),
5. discovers lookalike business accounts (Instagram + Google dorks),
6. qualifies leads (fit, opportunity, contact info, pitch angle),
7. manages leads (status, notes, CSV export).

Design priority: **minimal running cost**. Everything is cached, nothing is
re-scraped or re-analyzed unless you click Refresh, every expensive job shows a
cost estimate first, and hard budget caps stop runs cleanly.

## Status

| Phase | Scope | State |
|---|---|---|
| 0 | Plan: architecture, schema, job flows, cost model | done |
| 1 | Skeleton + auth | done |
| 2 | Custom Apify actor `ig-lead-finder` | **built and tested offline; platform runs pending an Apify token** |
| 3 | App ↔ actor integration | — |
| 4 | Content dissection | — |
| 5 | Ranking system | — |
| 6 | Account report + PDF | — |
| 7 | Lead discovery | — |
| 8 | Lead qualification | — |
| 9 | Polish & ops | — |

## Quick start (local, Docker)

Requirements: Docker with Compose v2.

```bash
cp .env.example .env
# Edit .env: set POSTGRES_PASSWORD and INTERNAL_API_TOKEN to long random values,
# e.g. the output of: openssl rand -base64 32
docker compose up -d --build
docker compose logs worker-api | grep -A3 "admin account created"
```

Open http://localhost:3000 and sign in as `admin` (or your `ADMIN_USERNAME`)
with the printed password. The password is generated on first start, printed
**once**, and must be changed at first login. If you lose it before changing
it, reset by deleting the user row (`docker compose exec db psql -U leadfinder
-c "DELETE FROM users"`) and restarting `worker-api`.

Services:

| Service | What it does | Health |
|---|---|---|
| `web` | Next.js UI + API, auth | `curl localhost:3000/api/health` |
| `worker-api` | internal API; runs migrations and creates the admin on start | `docker compose exec worker-api python -m app.healthcheck api` |
| `worker` | RQ worker for all pipelines | `docker compose exec worker python -m app.healthcheck worker` |
| `db` | PostgreSQL 16 (schema owned by Alembic) | `docker compose ps` |
| `redis` | queues + login rate-limit counters | `docker compose ps` |

`docker compose ps` should show every service as `healthy`.

## Development

**Worker** (Python 3.12, [uv](https://docs.astral.sh/uv/)):

```bash
cd worker
uv sync
uv run pytest            # needs Postgres + Redis, see below; skips integration tests otherwise
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Integration tests use `TEST_DATABASE_URL` (default
`postgresql://leadfinder:devpass@localhost:5432/leadfinder_test`, recreated on
each run) and `TEST_REDIS_URL` (default `redis://localhost:6379/15`). Throw-away
servers for that:

```bash
docker run -d --name lf-dev-db -e POSTGRES_USER=leadfinder -e POSTGRES_PASSWORD=devpass -e POSTGRES_DB=leadfinder -p 5432:5432 postgres:16-alpine
```

```bash
docker run -d --name lf-dev-redis -p 6379:6379 redis:7-alpine
```

**Schema changes** (Alembic owns the schema; DECISIONS D-03):

```bash
cd worker
export DATABASE_URL=postgresql://leadfinder:devpass@localhost:5432/leadfinder
uv run alembic revision --autogenerate -m "describe the change"   # then review the file
uv run alembic upgrade head
cd ../web && pnpm db:pull     # regenerate prisma/schema.prisma + client from the database
```

CI fails if the models and migrations disagree (`alembic check`) or if
`prisma/schema.prisma` differs from the database (`pnpm db:check`).

**Web** (Node 22, pnpm):

```bash
cd web
pnpm install
pnpm test && pnpm lint && pnpm typecheck && pnpm build
```

## Security notes (Phase 1)

- Single admin user; Argon2id hashes; server-side sessions (only the token's
  SHA-256 is stored) in an `httpOnly`, `Secure`, `SameSite=Lax` cookie.
- Every page and API route needs a session, except `/login`, `/api/health` and
  `/api/webhooks/apify` (Phase 3, secret-verified).
- Login limit: 5 failed attempts per IP per 15 minutes, plus a global backstop.
- The web port is bound to 127.0.0.1; on a VPS only caddy is public.
- Secrets live only in `.env`; worker logs redact any configured secret.

## Deploying to a VPS (preview; full guide in Phase 9)

Point a DNS record at the server, set `DOMAIN` in `.env`, then:

```bash
docker compose -f docker-compose.yml -f docker-compose.vps.yml up -d --build
```

Caddy obtains a TLS certificate for `DOMAIN` and proxies to `web`.

## Documents

- [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md): the full product spec (source of requirements)
- [docs/architecture.md](docs/architecture.md): system diagram, services, cross-cutting design
- [docs/db-schema.md](docs/db-schema.md): every table and column
- [docs/job-flows.md](docs/job-flows.md): pipeline flows (analyze, find, qualify, webhooks)
- [docs/cost-model.md](docs/cost-model.md): verified unit prices and per-workflow estimates
- [DECISIONS.md](DECISIONS.md): technical choices and reasons

## Repository layout

```
/web      Next.js app (UI, auth, API routes; Prisma client introspected from the DB)
/worker   Python worker: internal API, RQ worker, DB models + Alembic migrations
/actor    Apify actor "ig-lead-finder" (see actor/README.md)
/prompts  editable, versioned AI prompt templates (Phase 4+)
/deploy   Caddyfile for the VPS
/docs     plan and guides
```
