# Database schema (Phase 0)

PostgreSQL 16. Migrations are owned by **Prisma** (`/web/prisma/schema.prisma`). The worker maps the same
tables with SQLAlchemy 2.0 typed models, and a CI test compares those models to the migrated DB
(see DECISIONS D-03). All PKs are `bigint identity` unless noted. All timestamps are `timestamptz`.
`created_at`/`updated_at` exist on every table and are omitted below. Enums are Postgres enums.

## Auth & config

### users
| column | type | notes |
|---|---|---|
| id | bigint PK | |
| username | text unique | from `ADMIN_USERNAME` |
| password_hash | text | argon2id |
| must_change_password | bool | true after bootstrap |
| password_changed_at | timestamptz | |

### sessions *(added; needed for revocable sessions)*
| id | text PK (sha256 of token) | user_id FK → users | expires_at | last_seen_at | ip | user_agent |

### settings
Key/value with typed JSON. One row per key.
| key | text PK | value | jsonb | is_secret | bool (value encrypted, never returned to UI) |

Seeded keys: `cache_window_days` (7), `scoring_weights` ({engagement:.5, views:.3, conversation:.2}),
`models` ({post_analysis, report, lead_qualification, keyword_suggest} → {provider, model}),
`model_prices` (per-model $/1M in/out, editable — no prices hard-coded in code),
`budget` ({monthly_cap_usd, per_job_cap_usd, confirm_above_usd}), `serp_provider`,
`retention` ({lead_contact_days}), `branding` ({logo_path, primary, secondary, agency_name}),
`maturing_hours` (72), `dork_templates` [..], `whisper_model` ("small").

## Instagram data

### accounts — every IG profile we know (seeds AND leads share this table)
| column | type | notes |
|---|---|---|
| id | bigint PK | |
| username | citext unique | normalized lowercase, no `@` |
| ig_id | text null unique | |
| full_name, bio, category, external_url | text | |
| followers, following, posts_count | int null | |
| is_business, is_verified, is_private | bool null | |
| email, phone | text null | from bio / business fields; purged by retention |
| detected_region, detected_language | text null | |
| match_reasons | jsonb | from actor |
| profile_pic_asset_id | FK media_assets null | |
| is_seed | bool | user added it via "Add account" |
| last_scraped_at | timestamptz null | cache window anchor (full scrape) |
| last_enriched_at | timestamptz null | light scrape |
| raw | jsonb | last actor item (schemaVersion-tagged) for debugging |

### posts
| column | type | notes |
|---|---|---|
| id | bigint PK | |
| account_id | FK accounts | on delete cascade |
| ig_post_id | text unique | |
| shortcode | text | |
| type | enum `image|carousel|reel|video` | |
| caption | text | |
| posted_at | timestamptz | |
| likes, comments, views, saves | int **null** | null = hidden/unknown, never 0 |
| hashtags, mentions | text[] | |
| location_name | text null | |
| is_light | bool | true = from lead enrichment (no media) |
| fetched_at | timestamptz | |

Index: `(account_id, posted_at desc)`.

### media_assets
| column | type | notes |
|---|---|---|
| id | bigint PK | |
| post_id | FK posts null | null for profile pics |
| kind | enum `image|video|keyframe|thumbnail|audio|profile_pic` | |
| slide_index | int | carousel order / keyframe order |
| source_key | text | actor KV key |
| local_path | text null | under /data/media |
| sha256 | text | dedupe |
| bytes, width, height, duration_s | numeric null | |
| keyframe_ts_s | numeric null | timestamp of the keyframe |
| transcript | text null | on `video` assets |
| transcript_lang | text null | |
| status | enum `pending|downloaded|processed|deleted|failed` | raw video → `deleted` after analysis |

### post_analyses
| column | type | notes |
|---|---|---|
| id | bigint PK | |
| post_id | FK posts | |
| provider, model | text | |
| prompt_name, prompt_version | text | e.g. `post_analysis`, `1.0.0` |
| input_mode | enum `keyframes|native_video|images` | |
| status | enum `ok|failed` | |
| result | jsonb null | validated against JSON Schema |
| error | text null | |
| tokens_in, tokens_out | int | |
| cost_usd | numeric(10,5) | |

Unique: `(post_id, prompt_name, prompt_version, provider, model)`.
Denormalized for aggregates: `content_pillar`, `hook_type`, `format` (text, indexed).

### post_scores
| column | type | notes |
|---|---|---|
| post_id | PK, FK posts | recomputed whenever the account's posts change |
| engagement_rate, view_rate, conversation_ratio | numeric null | |
| engagement_norm, view_norm, conversation_norm | numeric null | ratio to account median |
| composite_score | numeric(5,2) null | 0–100 |
| weights_used | jsonb | after null re-weighting |
| is_maturing | bool | age < maturing_hours |
| followers_at_scoring | int | |
| computed_at | timestamptz | |

### reports
| id | account_id FK | status enum `pending|ok|failed` | provider, model, prompt_version | aggregates jsonb (input snapshot) | result jsonb | pdf_path text null | cost_usd |

## Leads

### lead_searches — one discovery run (UI "Find leads")
| column | type | notes |
|---|---|---|
| id | bigint PK | |
| seed_account_id | FK accounts null | |
| channels | text[] | `instagram`, `google` |
| params | jsonb | filters, keywords, hashtags, dorks as finally edited |
| estimated_cost_usd, actual_cost_usd | numeric | |
| budget_cap_usd | numeric | |
| status | enum `draft|estimating|awaiting_confirmation|running|done|failed|aborted_budget` | |
| counts | jsonb | found / filtered / deduped / new |
| job_id | FK jobs | |

### leads — the CRM layer over an account
| column | type | notes |
|---|---|---|
| id | bigint PK | |
| account_id | FK accounts **unique** | one lead per IG account → cross-search dedupe |
| first_search_id | FK lead_searches | |
| sources | text[] | `relatedProfiles|search|hashtag|google` (all that found it) |
| status | enum `new|contacted|replied|won|lost` | |
| notes | text | |
| fit_score, opportunity_score | smallint null | |
| fit_reasons, opportunity_reasons | jsonb | |
| pitch_angle, suggested_service | text | |
| qualification_model, qualification_prompt_version | text | |
| qualified_at | timestamptz null | |
| contact_purged_at | timestamptz null | retention |

### lead_search_hits *(added; which search found which lead and why)*
| lead_search_id FK | account_id FK | source | match_reasons jsonb | serp_query text null | PK(lead_search_id, account_id, source) |

### lead_events — audit trail
| id | lead_id FK | type enum `created|status_changed|note|qualified|enriched|deep_analyzed|exported|purged` | payload jsonb | at |

## Ops

### jobs
| column | type | notes |
|---|---|---|
| id | uuid PK | also RQ job id |
| type | text | `analyze_account`, `dissect_posts`, `score_account`, `build_report`, `render_pdf`, `find_leads`, `serp_discover`, `enrich_leads`, `qualify_leads`, `deep_analyze_lead`, `ingest_actor_run`, `purge` |
| parent_id | uuid null FK jobs | pipelines = parent + children |
| status | enum `queued|running|waiting_external|succeeded|failed|canceled|aborted_budget` | |
| progress | smallint | 0–100 |
| stage | text | human text, e.g. "Transcribing reel 4/12" |
| params | jsonb | |
| result | jsonb | |
| error | text, error_trace text | trace is shown on the failed-job page, secrets redacted |
| attempts | smallint | |
| apify_run_id | text null | for async/webhook correlation |
| budget_cap_usd, spent_usd | numeric | |
| heartbeat_at, started_at, finished_at | timestamptz | |
| account_id / lead_search_id | FK null | for UI linking |

### api_usage — every external call
| id | job_id FK null | provider (`apify`,`gemini`,`anthropic`,`ollama`,`serper`,`serpapi`,`decodo`) | operation | model null | units jsonb (`{tokens_in, tokens_out}` / `{results}` / `{queries}`) | estimated_usd numeric(10,5) | actual_usd numeric null (Apify run usage when known) | status | latency_ms | at |

Index `(provider, at)` for "this month's spend by provider".

### serp_cache *(added)*
| provider | query_hash | query | results jsonb | fetched_at | PK(provider, query_hash) |

## Retention & deletion
- **Delete account data**: cascades posts → media_assets/post_analyses/post_scores, reports,
  and the lead (if any). The worker also removes `/data/media/accounts/{id}/`.
- **Delete lead**: deletes `leads` + `lead_events` + hits. If the account is not a seed, it deletes the account too.
- **Contact retention**: daily job nulls `accounts.email/phone` (and the lead's contact fields in
  `raw`) for leads older than N days. It sets `contact_purged_at` and writes a `lead_events.purged` row.
