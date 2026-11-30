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
| 0 | Plan: architecture, schema, job flows, cost model | **awaiting approval** |
| 1 | Skeleton + auth | — |
| 2 | Custom Apify actor `ig-lead-finder` | — |
| 3 | App ↔ actor integration | — |
| 4 | Content dissection | — |
| 5 | Ranking system | — |
| 6 | Account report + PDF | — |
| 7 | Lead discovery | — |
| 8 | Lead qualification | — |
| 9 | Polish & ops | — |

## Documents

- [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md): the full product spec (source of requirements)
- [docs/architecture.md](docs/architecture.md): system diagram, services, cross-cutting design
- [docs/db-schema.md](docs/db-schema.md): every table and column
- [docs/job-flows.md](docs/job-flows.md): pipeline flows (analyze, find, qualify, webhooks)
- [docs/cost-model.md](docs/cost-model.md): verified unit prices and per-workflow estimates
- [DECISIONS.md](DECISIONS.md): technical choices and reasons

## Stack (planned)

Docker Compose: `web` (Next.js, TypeScript, Tailwind, shadcn/ui) · `worker-api`
+ `worker` (Python 3.12, FastAPI, RQ, ffmpeg, faster-whisper, WeasyPrint) ·
`db` (PostgreSQL 16, Alembic migrations) · `redis` · `caddy` (VPS) · optional
`ollama`. The custom actor in `/actor` is deployed to Apify with `apify push`.

## Repository layout

```
/web      Next.js app
/worker   Python worker (API, jobs, pipelines, providers, scoring, reports)
/actor    Apify actor "ig-lead-finder"
/prompts  editable, versioned AI prompt templates
/docs     plan and guides
```

Setup, environment variables, deployment and per-workflow costs will be
documented here as each phase lands.
