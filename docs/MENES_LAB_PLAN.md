# Menes Lab Acquisition Platform: merged plan (v1, for approval)

Owner decisions (2026-12-06):
- The IG Lead Finder **merges into** this platform.
- It moves to a **new repository**.
- Workflows run on the **app's own job system** (queue, scheduler, budget caps). n8n is optional later, through the app's API.

## 1. What carries over and what is new

| Already built (Phases 0–3) | Becomes in Menes Lab |
|---|---|
| Next.js app, single-admin auth, sessions, rate limit | The **Menes Lab dashboard** (gains roles later, see Q4) |
| Postgres + Prisma migrations, worker + queue + scheduler, budgets, `api_usage` cost log | Same core. Every workflow below is a job type |
| Apify actor (profile/posts/related/search/hashtags), media download | **Social-presence module** of clinic research (Instagram) |
| `accounts`, `posts`, `media_assets` | `social_accounts` linked to a clinic, plus its posts and media |
| Planned Phase 4–6 (post AI analysis, scoring, report) | **Marketing-activity** research for a clinic (public content only) |
| `leads`, `lead_searches`, `lead_events` | Replaced by `clinics` + `discovery_runs` + `interactions` + `opportunities` |
| Server deploy (Caddy, install script) | Kept. **Hosting location is now an open legal question (Q2)** |

## 2. Architecture

```mermaid
flowchart TB
  subgraph App["Menes Lab web app (Next.js) — the only UI"]
    MI[Market intelligence] --- DM[Decision makers] --- RO[Remote outreach]
    FO[Field operations] --- FA[Founder approvals] --- SP[Sales pipeline] --- AN[Analytics]
  end
  subgraph Jobs["Worker jobs (queue + scheduler)"]
    W1[W1 Discovery] --> W2[W2 Clinic intelligence] --> W3[W3 Scoring & routing]
    W3 --> W5[W5 Field visit queue]
    W3 --> W4[W4 Outreach drafts]
    W4 -->|"GATE: sending_enabled + permission + not suppressed + campaign approved"| SEND[(Send via approved channel)]
    W6[W6 Founder desk: approvals & pipeline]
  end
  DB[(PostgreSQL — source of truth)]
  LLM_LOCAL[Ollama — local AI: anything with personal data]
  LLM_CLOUD[Cloud AI e.g. Gemini — public business content only, if legal review allows]
  SRC[SearXNG / web / directories / Apify Instagram]
  App <--> DB
  Jobs <--> DB
  W1 & W2 --> SRC
  W2 --> LLM_LOCAL
  W2 -.optional.-> LLM_CLOUD
  W4 --> LLM_LOCAL
```

**Hard rules, enforced in code and covered by tests:**
1. **Sending gate.** No code path can send an outbound marketing message unless all four of these hold:
   - the global switch `sending_enabled` is on (it ships **off**);
   - a valid `permissions` record covers that contact point, channel and purpose;
   - the target is not on the `suppression_list`;
   - the campaign and its template version are approved.
2. **Data classes decide where data may go.**
   - **Class P (personal):** named people, personal or direct phones and emails, visit notes about people, permission records. These go to **local AI only (Ollama)** and never to a cloud API.
   - **Class B (public business):** clinic name, services, branch addresses, public posts, website text. These may use cloud AI, but only if your legal review allows it; it is a setting, off by default.
   The AI provider layer refuses a Class-P payload to any non-local provider.
3. **AI proposes, you decide.** No AI output changes an opportunity stage, sends anything, or makes a commitment. It writes drafts, research and classifications only.
4. **Provenance everywhere.** Every fact stored about a clinic or contact points to a `sources` row (URL or method, and when it was captured).
5. **Facts vs hypotheses.** Research output separates `findings` (each with evidence) from `hypotheses` (marked unverified). The UI shows them differently.
6. **Audit log.** Every state change, approval and send attempt, including blocked ones, is written to `audit_logs`.

## 3. PostgreSQL schema (first milestone)
Names follow your document. ✚ marks additions I recommend.

**Core prospect data**

| Table | Key columns |
|---|---|
| `clinics` | id, name, name_normalized, specialty[], type, website, status (`new / researching / qualified / deprioritized / client / closed`), owner_notes, created_at |
| `branches` | id, clinic_id, name, address, area, city, lat, lng, maps_url, public_phone, opening_hours, source_id |
| `contacts` | id, clinic_id, branch_id?, full_name, role, role_verified (bool), verification_method, data_class=`P`, created_at |
| ✚ `contact_points` | id, contact_id? / clinic_id?, channel (`email / phone / whatsapp / instagram_dm / linkedin`), value, is_business_listing (bool), source_id, verified_at. *Permissions attach here, not to the person.* |
| `sources` | id, kind (`website / directory / maps / instagram / searxng / field_visit / manual / import`), url, captured_at, captured_by (job/user), snapshot_ref |
| ✚ `social_accounts` | the current `accounts` table plus `clinic_id`, platform. Posts, media and analyses hang off it, as built in Phases 2–3 |
| `research_profiles` | id, clinic_id, version, findings (jsonb: `[{claim, evidence_source_ids[]}]`), hypotheses (jsonb), opportunity_summary, model, provider, prompt_version, data_classes_sent, created_at |
| ✚ `lead_scores` | id, clinic_id, commercial (0–25), marketing_opportunity (0–25), scale_growth (0–20), decision_maker_access (0–15), geography (0–15), total, band (`80+ / 60–79 / 40–59 / <40`), rationale per dimension, computed_at. *A history table: rescoring adds a row.* |
| ✚ `discovery_runs` | id, criteria (geo, type, specialties), sources used, counts, cost, job_id |

**Compliance**

| Table | Key columns |
|---|---|
| `permissions` | id, contact_point_id, channel, purpose, method (`field_visit / inbound / written / form`), obtained_at, evidence_text, evidence_file, scope, recorded_by, status (`active / withdrawn / expired`), withdrawn_at, last_communication_at, retain_until (= last communication + 3 years, per your document) |
| `suppression_list` | id, scope (`clinic / contact / contact_point`), ref_id or value_hash (for values we must not keep in clear), reason (`requested_no_contact / not_interested / bounced / legal`), source, created_at. *Checked by the sending gate and by W1, so re-discovery never revives a suppressed record.* |
| `audit_logs` | id, actor (`user:… / job:… / system`), action, entity, entity_id, before, after (jsonb), at |
| ✚ `system_flags` | key/value: `sending_enabled=false`, `cloud_ai_for_public_data=false`, … Changing one needs a founder approval and an audit entry |

**Outreach, field and sales**

| Table | Key columns |
|---|---|
| `campaigns` | id, name, channel, targeting_rules (jsonb), status (`draft / pending_approval / approved / paused / archived`), approved_by, approved_at |
| ✚ `campaign_templates` | id, campaign_id, version, language (`ar / en`), body, variables, status. *Approval is per version; editing creates a new version.* |
| ✚ `outreach_messages` | id, campaign_id, template_version_id, clinic_id, contact_point_id, state (1 `researched` → 2 `channel_checked` → 3 `drafted` → 4 `approved` → 5 `eligible` → 6 `sent` → 7 `replied` → 8 `escalated`, plus `blocked` with a reason), draft_body, sent_at |
| `interactions` | id, clinic_id, contact_id?, channel (`email / call / visit / whatsapp / meeting / inbound`), direction, summary, classification (`interested / referral_to_marketing / wrong_contact / info_request / not_interested / unsubscribe / no_response`), classified_by (`ai / user`), occurred_at |
| `field_visits` | id, clinic_id, branch_id, assigned_to, planned_for, route_cluster, brief_snapshot (jsonb, frozen at generation), status (`planned / done / cancelled`), outcome (your 7 outcomes), person_reached, next_action, follow_up_on, notes |
| `opportunities` | id, clinic_id, source_channel (`remote / field / inbound`), stage (`qualified / meeting / audit / proposal / negotiation / won / lost`), value_egp, lost_reason, owner |
| `approvals` | id, type (`campaign / template / opportunity / meeting / proposal / system_flag`), subject_ref, prepared_context (jsonb), recommended_action, status (`pending / approved / changes_requested / rejected`), decided_by, decided_at, note |

Existing tables kept as they are: `users` (gains `role`, see Q4), `sessions`, `settings`, `jobs`, `api_usage`, `posts`, `media_assets`, `post_analyses`, `post_scores`, `reports`.

## 4. Workflow map (each one is a job type)

| # | Job | Trigger | Reads | Writes | AI | Sends anything? |
|---|---|---|---|---|---|---|
| W1 | `discover_clinics` | You start a run (geo, type, specialties), or a nightly schedule | SearXNG, directories, maps, Apify IG search | `clinics`, `branches`, `sources`, `discovery_runs` | No (rules-based normalization and dedupe) | No |
| W2 | `research_clinic` | New clinic, or "Refresh" | Website (one fetch per page, robots.txt), IG module, directory pages | `research_profiles`, `contacts`*, `contact_points`*, `social_accounts` | Local AI (personal data). Cloud AI for public posts only if the flag is on | No |
| W3 | `score_clinic` | After W2, or when weights change | Research and signals | `lead_scores`, `clinics.status` | Rubric is deterministic. AI only proposes sub-scores with evidence | No |
| W4 | `draft_outreach` | You pick clinics for a campaign | Profile, permissions, suppression | `outreach_messages` (≤ state 5) | Local AI drafts | **Only through the gate**, and only when `sending_enabled` is on |
| W4b | `classify_reply` | Inbound reply logged or ingested | `interactions` | Classification, approvals for positive or unusual replies | Local AI | No |
| W5 | `plan_field_visits` | You select an area and day | Scores, branches (lat/lng), history | `field_visits` + brief (maps link, research, why selected, history, questions) | Local AI writes the brief | No |
| W6 | Founder desk | Continuous | `approvals`, `opportunities` | Your decisions (stage changes) | None decides. Summaries only | No |

\* Contacts are stored only with a source and their data class. Discovered people stay `role_verified=false` until a field visit or a reply confirms them.

## 5. Roadmap (replaces IG Phases 4–9 and your stages 0–5)

| Milestone | Delivers | Notes |
|---|---|---|
| **M0** | New repo, schema above as migrations, sending gate + data-class guard + audit log (with tests), `system_flags` | Your "first milestone", plus the guard rails, before any feature exists |
| **M1** | Import your **222 clinics** (clinics, branches, contacts, sources; dedupe report), clinic list and detail pages | I need the file (Q1) |
| **M2** | W2 + W3: website research and IG module reuse, Ollama provider, research briefs (findings vs hypotheses), scoring with your weights and bands | The IG Phase 4 post analysis folds in here |
| **M3** | W5 field ops: area clustering, visit briefs, mobile visit-outcome form, permission capture with evidence | Works with sending off |
| **M4** | W6 founder desk + sales pipeline | |
| **M5** | W4 outreach: campaigns, versioned templates, approvals, drafts, reply classification, suppression enforcement | Sending stays **off** until the legal and licensing gate is cleared |
| **M6** | Analytics: your KPI list, with remote and field funnels reported separately | |

## 6. Open questions (needed before or during M0–M1)
- **Q1. The 222 clinics.** What file or format is it (CSV/Sheet/n8n export)? Which columns? Does it contain named people or personal numbers? That decides how we import and classify it.
- **Q2. Where the server lives.** The plan sends personal data only to local AI. A VPS in Germany or Finland (Hetzner) is itself an overseas transfer, though. Options:
  - (a) run the platform on your own machine in Egypt, where your Docker, n8n and Ollama already are;
  - (b) a hosting provider in Egypt;
  - (c) an EU VPS, after legal review.
  
  This needs your lawyer's view. I recommend (a) for the pilot.
- **Q3. Ollama capacity.** `gpt-oss:20b` needs a machine with roughly 16 GB+ of memory or a GPU, and a €5 VPS can't run it. If the platform runs elsewhere, it has to reach your Ollama securely. That is another reason to prefer (a).
- **Q4. Who uses the app.** Is it only you, or also field staff? With staff we add roles (`founder`, `field_agent`), where field agents see only assigned visits and the outcome form.
- **Q5. Geography and targeting.** Which city or areas, clinic types and specialties come first?
- **Q6. Language.** Should the UI, visit briefs and message templates be Arabic, English, or both (with RTL support)?
- **Q7. The new repo name**, e.g. `maruuan/menes-lab-acquisition`. You create it empty, then install the Claude GitHub App on it.

Your document's legal points (PDPL 151/2020, Executive Regulations 816/2025, consent, licensing, 3-year retention) are written into this design as constraints. They are **not legal advice**, and I haven't verified them. The schema and gate are built so your lawyer's conclusions can be applied as settings and rules, not as rewrites.
