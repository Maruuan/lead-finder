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
| M2: website + Instagram research, cited AI briefs, 100-point score (local AI via Ollama) | done (tested with a fake Ollama; real Ollama not yet tried) |
| M3: field visits — plan by area, routes, visit briefs, phone outcome form, permission capture with evidence | done |
| M4: founder desk (prepared decisions) + sales pipeline board | done |
| M5: outreach — campaigns, versioned templates, approvals, drafts to permitted contacts, gate, replies (sending stays OFF) | done |
| M6: analytics — the 12 KPIs from the plan, pilot targets, field / remote / inbound funnels side by side | done |

## Repository layout

```
web/        Next.js app (UI, auth, API), Prisma schema + migrations
worker/     Python worker: jobs, Apify client, clinic import, research + scoring, AI providers, compliance gate, scheduler
prompts/    Versioned AI prompts (mounted into the worker; edit without rebuilding)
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

## Research and scoring (M2)

On a clinic page, **Research this clinic** runs a job that:
1. reads up to 4 pages of the clinic's own website (home + about/services/contact/team pages). It respects robots.txt and only fetches public addresses, never the server's own network;
2. adds the linked Instagram account's numbers if it was analysed (followers, posts in the last 30 days, days since the last post, median engagement);
3. asks the **local AI (Ollama)** for a brief. Every finding must cite an evidence id (`web:1`, `ig:profile`…), and the code checks the citations: a claim without valid evidence is moved to *hypotheses (unverified)*;
4. saves the brief as a new version, adds website emails/phones as business listings, adds named people as **unverified** contacts, links the Instagram account it found, and computes the score.

If Ollama is not running, the research is still saved with the facts the code collected, and it is scored. The job page says the AI was not used and why.

**Research all new** does this for up to 50 clinics with status `new`. **Recompute scores** re-scores every clinic from saved data, with no network and no AI. Use it after changing `clinic_scoring` (target cities/areas, specialty values) in settings.

Ollama setup on your computer: install Ollama, then run `ollama pull gpt-oss:20b`. If you use a different model, set `OLLAMA_MODEL` in `.env`. The worker reaches it at `http://host.docker.internal:11434` (`OLLAMA_BASE_URL`).

## Field visits (M3)

**Field operations → Plan visits**: choose a city, optionally an area, a day and how many visits. The worker:
- picks the highest-scoring clinics there. A follow-up that is due outranks score;
- skips clinics on the do-not-contact list, clinics already planned, clinics that aren't in an open status, and clinics visited in the last 3 weeks (or that said "not interested");
- makes **one route per area**, with stops ordered by distance when the branches have coordinates, and a "Route in Google Maps" link;
- writes a **brief** for each visit: address and Maps link, why the clinic was selected, what we know (findings, unverified ideas, people), history, and a suggested introduction and questions. The local AI writes the script, or a standard script is used if Ollama is off. The brief is frozen at planning time.

You can also plan a single clinic from its page ("Plan a visit").

Open a visit on your phone and record **what happened**, choosing one of the 7 outcomes. Saving does the following in one step:
- **Permission obtained** requires the person, channel, number/email, purpose and written evidence. It is stored as a permission kept for 3 years, and the person's role is marked as verified by the visit.
- **Asked not to be contacted** puts the clinic and all its known numbers/emails on the do-not-contact list and withdraws its permissions. It won't be planned again.
- Every outcome is logged as an interaction and in the audit log, and it updates the clinic status (qualified / deprioritized / closed).

## Founder desk and pipeline (M4)

- **A positive field visit** (met the decision-maker, referred to marketing, or permission obtained) opens a deal (source: field visit) and puts it in **Founder approvals**. The app prepares the context and freezes it at that moment: clinic, score, the visit, people and how they were verified, every permission with its evidence, research, and a **suggested** decision with the reason. You decide:
  - approve a meeting → stage *Meeting*;
  - approve a proposal → *Proposal*;
  - request more research → starts a research job;
  - return to follow-up (needs a date);
  - reject / close (needs a reason) → *Lost*.
- **Sales pipeline**: a board with the stages Qualified → Meeting → Audit → Proposal → Negotiation → Won / Lost. It shows EGP totals, days in stage, the next step (red when overdue), and a filter by source (remote / field / inbound). Only a person moves a deal. *Won* needs a value and sets the clinic to client. *Lost* needs a reason.
- **Add to pipeline** on a clinic page is for leads that didn't come from a visit, such as an inbound call.
- Every decision and stage change is in the audit log and in the deal's history. The database also enforces one open deal per clinic, a value on won deals, a reason on lost deals, and who/when on every decided approval.

## Remote outreach (M5)

Sending is **off** and stays off until you turn it on in Compliance after the legal/licensing check. You can still prepare everything.

1. **Campaign**: a name, a channel (WhatsApp, email, phone script, Instagram DM, LinkedIn), what recipients agreed to hear about, and optional filters (minimum score, cities).
2. **Template versions** (English or Arabic). Variables: `{{clinic_name}} {{contact_name}} {{area}} {{specialty}} {{personal_line}} {{sender_name}}`. Every template must include an opt-out line ("Reply STOP…"). Saving always creates a new version. Approved versions can never change, and the database enforces this.
3. **Submit for approval**: the campaign and its new template versions go to Founder approvals. You see how many contacts it could reach.
4. **Create drafts**: one draft per contact point that has an **active, evidenced permission on that channel**. Clinics that are suppressed, already in the campaign, or outside the filters are skipped. `{{personal_line}}` is one sentence the local AI writes from **cited research findings** only.
5. **Approve drafts**, then **Check the gate** (a dry run that lists everything still missing). **Record as sent** is for messages you sent yourself. It goes through the same gate as any future automatic sender, so it is blocked while sending is off, and every blocked attempt is logged.
6. **Replies**: paste or summarise a reply. The local AI suggests a classification, and nothing happens until you confirm it:
   - *Asked us to stop* adds the contact to the do-not-contact list and withdraws its permissions;
   - *Interested / asked for info / referred* opens a deal on the Founder desk;
   - everything else just marks the message as replied.

There are no automatic senders (WhatsApp Business API, SMTP) yet. Adding one later means plugging it into `attempt_send`, the gate's single send path.

## Analytics (M6)

**Analytics** (in the sidebar) shows the twelve KPIs from the plan for a period: this month, last month, the last 90 days, or all time.

- **Research**:
  - cost per researched clinic;
  - decision-maker identification rate;
  - verified contact rate.
- **Field**:
  - cost per visit;
  - decision-maker access rate;
  - permission acquisition rate.
- **Sales**:
  - meeting conversion;
  - proposal conversion;
  - close rate;
  - customer acquisition cost;
  - time to close (median);
  - retainer retention.
- **Pilot targets**: monthly targets from the plan (300 researched, 40–60 high priority, 20 visits, 5 clients), scaled to the period's length.
- **Funnels, reported separately**: field, remote and inbound, side by side and never blended. Field starts at a visit; remote starts at a message you recorded as sent.
- **Small samples**: any rate based on fewer than 10 cases carries a "Too few to judge" badge.
- **Activity counts** (drafts, blocked drafts, permissions) appear separately, labelled as not goals.

**How the numbers are counted**
- **Deal conversion** follows the deals opened in the period up to today.
- **Stage history** is written by a database trigger (`opportunity_stage_history`), so a deal that went meeting → lost still counts as having reached a meeting.
- **Costs**:
  - tool spend is logged automatically in USD;
  - field costs (per visit and per field day) and other monthly acquisition costs are your own figures, entered under *Cost assumptions* on the page, along with the USD→EGP rate;
  - until you enter field costs, *Cost per field visit* shows "Not set".
- **Retention**: when a client stops, open the won deal and use **Record retainer ended**. The clinic becomes "closed", and retention counts clients won at least N days ago (default 90) who were still clients N days after signing.
