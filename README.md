# Menes Lab — Acquisition Platform

Internal tool for finding and winning clinic clients:
- **Market intelligence:** clinic records, branches and their sources.
- **Social research:** Instagram scraping and analysis through our own Apify actor.
- **Field operations, founder approvals, sales pipeline.**
- **A compliance gate:** nothing is sent to anyone without approval and evidenced permission.

The full plan is in [docs/MENES_LAB_PLAN.md](docs/MENES_LAB_PLAN.md), and the choices and reasons are in [DECISIONS.md](DECISIONS.md).

> Status: early internal build. Parts of the roadmap are still screens-to-come (see below).

## Status

| Milestone | State |
|---|---|
| Foundation: auth, jobs, budgets, cost log | done |
| Instagram actor (Apify) + app integration | done, verified live on Apify |
| M0: schema, sending gate, AI data-class guard, audit log, Compliance page | done |
| M1: CSV clinic import (Arabic/English), dedupe, branches, provenance | done |
| M2: website + Instagram research, scoring (local AI via Ollama) | next |
| M3: field visits · M4: approvals + pipeline · M5: outreach (sending stays off) · M6: analytics | planned |

## Repository layout

```
web/        Next.js app (UI, auth, API), Prisma schema + migrations
worker/     Python worker: jobs, Apify client, clinic import, compliance gate, scheduler
actor/      Apify actor "ig-lead-finder" (Python SDK), deployed with `apify push`
deploy/     Server setup: Caddy (HTTPS) + install/update scripts
docs/       Plan, architecture, schema, job flows, cost model, deploy guides
docker-compose*.yml   Local / production / demo stacks
start-local.ps1 / start-local.sh   One-command start on your own computer
```

## Run it

**On your own computer (recommended):** install and start Docker Desktop. On Windows, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-local.ps1
```

On Mac or Linux, run:

```bash
bash start-local.sh
```

The script creates `.env` with random secrets, starts everything, prints the one-time admin password and opens http://localhost:3000. Keep `.env`: the database password is in it.

Other ways to run it:
- **On a server with an HTTPS link:** see [docs/DEPLOY.md](docs/DEPLOY.md).
- **As an online demo on Vercel, with fictional data and the website only:** see [docs/VERCEL_DEMO.md](docs/VERCEL_DEMO.md).

## Develop and test

### Web
```bash
cd web && npm ci && npx prisma generate
```

```bash
npx tsc --noEmit && npx vitest run
```

### Worker
The tests that need a database expect a migrated Postgres and a Redis:

```bash
cd worker && python3.12 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
```

```bash
DATABASE_URL=... REDIS_URL=... pytest && mypy app
```

### Actor
```bash
cd actor && pip install -r requirements-dev.txt && pytest && mypy src tests
```

### Schema changes
Prisma owns the migrations:

```bash
cd web && npx prisma migrate dev --name <change>
```

After that, update `worker/app/models*.py`. A drift test catches any mismatch.

## Safety rules, enforced in code
- Outbound sending ships **off**. A send needs four things: the switch on, an approved campaign and template, an evidenced permission for that exact contact, and no do-not-contact match.
- Personal data (class P) goes to **local AI only**. Cloud AI for public business data is off by default.
- The audit log is append-only (database trigger). The do-not-contact list stores hashes only.

These are design constraints, not legal advice. Apply your lawyer's conclusions through the Compliance page and the code.
