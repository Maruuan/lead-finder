-- CreateEnum
CREATE TYPE "post_type" AS ENUM ('image', 'carousel', 'reel', 'video');

-- CreateEnum
CREATE TYPE "media_kind" AS ENUM ('image', 'video', 'keyframe', 'thumbnail', 'audio', 'profile_pic');

-- CreateEnum
CREATE TYPE "media_status" AS ENUM ('pending', 'downloaded', 'processed', 'deleted', 'failed');

-- CreateEnum
CREATE TYPE "analysis_input_mode" AS ENUM ('keyframes', 'native_video', 'images');

-- CreateEnum
CREATE TYPE "result_status" AS ENUM ('pending', 'ok', 'failed');

-- CreateEnum
CREATE TYPE "lead_search_status" AS ENUM ('draft', 'estimating', 'awaiting_confirmation', 'running', 'done', 'failed', 'aborted_budget');

-- CreateEnum
CREATE TYPE "lead_status" AS ENUM ('new', 'contacted', 'replied', 'won', 'lost');

-- CreateEnum
CREATE TYPE "lead_event_type" AS ENUM ('created', 'status_changed', 'note', 'qualified', 'enriched', 'deep_analyzed', 'exported', 'purged');

-- CreateEnum
CREATE TYPE "job_status" AS ENUM ('queued', 'running', 'waiting_external', 'succeeded', 'failed', 'canceled', 'aborted_budget');

-- CreateTable
CREATE TABLE "users" (
    "id" BIGSERIAL NOT NULL,
    "username" TEXT NOT NULL,
    "password_hash" TEXT NOT NULL,
    "must_change_password" BOOLEAN NOT NULL DEFAULT true,
    "password_changed_at" TIMESTAMPTZ,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "users_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "sessions" (
    "id" TEXT NOT NULL,
    "user_id" BIGINT NOT NULL,
    "expires_at" TIMESTAMPTZ NOT NULL,
    "last_seen_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "ip" TEXT,
    "user_agent" TEXT,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "sessions_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "settings" (
    "key" TEXT NOT NULL,
    "value" JSONB NOT NULL,
    "is_secret" BOOLEAN NOT NULL DEFAULT false,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "settings_pkey" PRIMARY KEY ("key")
);

-- CreateTable
CREATE TABLE "accounts" (
    "id" BIGSERIAL NOT NULL,
    "username" TEXT NOT NULL,
    "ig_id" TEXT,
    "full_name" TEXT,
    "bio" TEXT,
    "category" TEXT,
    "external_url" TEXT,
    "followers" INTEGER,
    "following" INTEGER,
    "posts_count" INTEGER,
    "is_business" BOOLEAN,
    "is_verified" BOOLEAN,
    "is_private" BOOLEAN,
    "email" TEXT,
    "phone" TEXT,
    "detected_region" TEXT,
    "detected_language" TEXT,
    "match_reasons" JSONB NOT NULL DEFAULT '[]',
    "profile_pic_asset_id" BIGINT,
    "is_seed" BOOLEAN NOT NULL DEFAULT false,
    "last_scraped_at" TIMESTAMPTZ,
    "last_enriched_at" TIMESTAMPTZ,
    "raw" JSONB,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "accounts_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "posts" (
    "id" BIGSERIAL NOT NULL,
    "account_id" BIGINT NOT NULL,
    "ig_post_id" TEXT NOT NULL,
    "shortcode" TEXT,
    "type" "post_type" NOT NULL,
    "caption" TEXT,
    "posted_at" TIMESTAMPTZ,
    "likes" INTEGER,
    "comments" INTEGER,
    "views" INTEGER,
    "saves" INTEGER,
    "hashtags" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "mentions" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "location_name" TEXT,
    "is_light" BOOLEAN NOT NULL DEFAULT false,
    "fetched_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "posts_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "media_assets" (
    "id" BIGSERIAL NOT NULL,
    "post_id" BIGINT,
    "kind" "media_kind" NOT NULL,
    "slide_index" INTEGER NOT NULL DEFAULT 0,
    "source_key" TEXT,
    "local_path" TEXT,
    "sha256" TEXT,
    "bytes" BIGINT,
    "width" INTEGER,
    "height" INTEGER,
    "duration_s" DECIMAL(10,3),
    "keyframe_ts_s" DECIMAL(10,3),
    "transcript" TEXT,
    "transcript_lang" TEXT,
    "status" "media_status" NOT NULL DEFAULT 'pending',
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "media_assets_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "post_analyses" (
    "id" BIGSERIAL NOT NULL,
    "post_id" BIGINT NOT NULL,
    "provider" TEXT NOT NULL,
    "model" TEXT NOT NULL,
    "prompt_name" TEXT NOT NULL,
    "prompt_version" TEXT NOT NULL,
    "input_mode" "analysis_input_mode" NOT NULL,
    "status" "result_status" NOT NULL,
    "result" JSONB,
    "error" TEXT,
    "tokens_in" INTEGER NOT NULL DEFAULT 0,
    "tokens_out" INTEGER NOT NULL DEFAULT 0,
    "cost_usd" DECIMAL(10,5) NOT NULL DEFAULT 0,
    "format" TEXT,
    "content_pillar" TEXT,
    "hook_type" TEXT,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "post_analyses_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "post_scores" (
    "post_id" BIGINT NOT NULL,
    "engagement_rate" DECIMAL(12,6),
    "view_rate" DECIMAL(12,6),
    "conversation_ratio" DECIMAL(12,6),
    "engagement_norm" DECIMAL(12,6),
    "view_norm" DECIMAL(12,6),
    "conversation_norm" DECIMAL(12,6),
    "composite_score" DECIMAL(5,2),
    "weights_used" JSONB NOT NULL DEFAULT '{}',
    "is_maturing" BOOLEAN NOT NULL DEFAULT false,
    "followers_at_scoring" INTEGER,
    "computed_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "post_scores_pkey" PRIMARY KEY ("post_id")
);

-- CreateTable
CREATE TABLE "reports" (
    "id" BIGSERIAL NOT NULL,
    "account_id" BIGINT NOT NULL,
    "status" "result_status" NOT NULL DEFAULT 'pending',
    "provider" TEXT,
    "model" TEXT,
    "prompt_version" TEXT,
    "aggregates" JSONB,
    "result" JSONB,
    "pdf_path" TEXT,
    "cost_usd" DECIMAL(10,5) NOT NULL DEFAULT 0,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "reports_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "lead_searches" (
    "id" BIGSERIAL NOT NULL,
    "seed_account_id" BIGINT,
    "channels" TEXT[],
    "params" JSONB NOT NULL DEFAULT '{}',
    "estimated_cost_usd" DECIMAL(10,4),
    "actual_cost_usd" DECIMAL(10,4),
    "budget_cap_usd" DECIMAL(10,4),
    "status" "lead_search_status" NOT NULL DEFAULT 'draft',
    "counts" JSONB NOT NULL DEFAULT '{}',
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "lead_searches_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "leads" (
    "id" BIGSERIAL NOT NULL,
    "account_id" BIGINT NOT NULL,
    "first_search_id" BIGINT,
    "sources" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "status" "lead_status" NOT NULL DEFAULT 'new',
    "notes" TEXT NOT NULL DEFAULT '',
    "fit_score" SMALLINT,
    "opportunity_score" SMALLINT,
    "fit_reasons" JSONB NOT NULL DEFAULT '[]',
    "opportunity_reasons" JSONB NOT NULL DEFAULT '[]',
    "pitch_angle" TEXT,
    "suggested_service" TEXT,
    "qualification_model" TEXT,
    "qualification_prompt_version" TEXT,
    "qualified_at" TIMESTAMPTZ,
    "contact_purged_at" TIMESTAMPTZ,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "leads_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "lead_search_hits" (
    "lead_search_id" BIGINT NOT NULL,
    "account_id" BIGINT NOT NULL,
    "source" TEXT NOT NULL,
    "match_reasons" JSONB NOT NULL DEFAULT '[]',
    "serp_query" TEXT,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "lead_search_hits_pkey" PRIMARY KEY ("lead_search_id","account_id","source")
);

-- CreateTable
CREATE TABLE "lead_events" (
    "id" BIGSERIAL NOT NULL,
    "lead_id" BIGINT NOT NULL,
    "type" "lead_event_type" NOT NULL,
    "payload" JSONB NOT NULL DEFAULT '{}',
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "lead_events_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "jobs" (
    "id" UUID NOT NULL,
    "type" TEXT NOT NULL,
    "parent_id" UUID,
    "status" "job_status" NOT NULL DEFAULT 'queued',
    "progress" SMALLINT NOT NULL DEFAULT 0,
    "stage" TEXT,
    "params" JSONB NOT NULL DEFAULT '{}',
    "result" JSONB,
    "error" TEXT,
    "error_trace" TEXT,
    "attempts" SMALLINT NOT NULL DEFAULT 0,
    "apify_run_id" TEXT,
    "budget_cap_usd" DECIMAL(10,4),
    "spent_usd" DECIMAL(10,5) NOT NULL DEFAULT 0,
    "heartbeat_at" TIMESTAMPTZ,
    "started_at" TIMESTAMPTZ,
    "finished_at" TIMESTAMPTZ,
    "account_id" BIGINT,
    "lead_search_id" BIGINT,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "jobs_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "api_usage" (
    "id" BIGSERIAL NOT NULL,
    "job_id" UUID,
    "provider" TEXT NOT NULL,
    "operation" TEXT NOT NULL,
    "model" TEXT,
    "units" JSONB NOT NULL DEFAULT '{}',
    "estimated_usd" DECIMAL(10,5) NOT NULL DEFAULT 0,
    "actual_usd" DECIMAL(10,5),
    "status" TEXT NOT NULL DEFAULT 'ok',
    "latency_ms" INTEGER,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "api_usage_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "serp_cache" (
    "provider" TEXT NOT NULL,
    "query_hash" TEXT NOT NULL,
    "query" TEXT NOT NULL,
    "results" JSONB NOT NULL,
    "fetched_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "serp_cache_pkey" PRIMARY KEY ("provider","query_hash")
);

-- CreateIndex
CREATE UNIQUE INDEX "users_username_key" ON "users"("username");

-- CreateIndex
CREATE INDEX "sessions_user_id_idx" ON "sessions"("user_id");

-- CreateIndex
CREATE UNIQUE INDEX "accounts_username_key" ON "accounts"("username");

-- CreateIndex
CREATE UNIQUE INDEX "accounts_ig_id_key" ON "accounts"("ig_id");

-- CreateIndex
CREATE UNIQUE INDEX "accounts_profile_pic_asset_id_key" ON "accounts"("profile_pic_asset_id");

-- CreateIndex
CREATE UNIQUE INDEX "posts_ig_post_id_key" ON "posts"("ig_post_id");

-- CreateIndex
CREATE INDEX "posts_account_id_posted_at_idx" ON "posts"("account_id", "posted_at" DESC);

-- CreateIndex
CREATE INDEX "media_assets_post_id_kind_slide_index_idx" ON "media_assets"("post_id", "kind", "slide_index");

-- CreateIndex
CREATE INDEX "media_assets_sha256_idx" ON "media_assets"("sha256");

-- CreateIndex
CREATE INDEX "post_analyses_content_pillar_idx" ON "post_analyses"("content_pillar");

-- CreateIndex
CREATE INDEX "post_analyses_hook_type_idx" ON "post_analyses"("hook_type");

-- CreateIndex
CREATE UNIQUE INDEX "post_analyses_post_id_prompt_name_prompt_version_provider_m_key" ON "post_analyses"("post_id", "prompt_name", "prompt_version", "provider", "model");

-- CreateIndex
CREATE INDEX "reports_account_id_created_at_idx" ON "reports"("account_id", "created_at" DESC);

-- CreateIndex
CREATE UNIQUE INDEX "leads_account_id_key" ON "leads"("account_id");

-- CreateIndex
CREATE INDEX "leads_status_idx" ON "leads"("status");

-- CreateIndex
CREATE INDEX "leads_fit_score_idx" ON "leads"("fit_score");

-- CreateIndex
CREATE INDEX "leads_opportunity_score_idx" ON "leads"("opportunity_score");

-- CreateIndex
CREATE INDEX "lead_events_lead_id_created_at_idx" ON "lead_events"("lead_id", "created_at");

-- CreateIndex
CREATE INDEX "jobs_status_created_at_idx" ON "jobs"("status", "created_at");

-- CreateIndex
CREATE INDEX "jobs_apify_run_id_idx" ON "jobs"("apify_run_id");

-- CreateIndex
CREATE INDEX "api_usage_provider_created_at_idx" ON "api_usage"("provider", "created_at");

-- AddForeignKey
ALTER TABLE "sessions" ADD CONSTRAINT "sessions_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "users"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "accounts" ADD CONSTRAINT "accounts_profile_pic_asset_id_fkey" FOREIGN KEY ("profile_pic_asset_id") REFERENCES "media_assets"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "posts" ADD CONSTRAINT "posts_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "media_assets" ADD CONSTRAINT "media_assets_post_id_fkey" FOREIGN KEY ("post_id") REFERENCES "posts"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "post_analyses" ADD CONSTRAINT "post_analyses_post_id_fkey" FOREIGN KEY ("post_id") REFERENCES "posts"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "post_scores" ADD CONSTRAINT "post_scores_post_id_fkey" FOREIGN KEY ("post_id") REFERENCES "posts"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "reports" ADD CONSTRAINT "reports_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "lead_searches" ADD CONSTRAINT "lead_searches_seed_account_id_fkey" FOREIGN KEY ("seed_account_id") REFERENCES "accounts"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "leads" ADD CONSTRAINT "leads_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "leads" ADD CONSTRAINT "leads_first_search_id_fkey" FOREIGN KEY ("first_search_id") REFERENCES "lead_searches"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "lead_search_hits" ADD CONSTRAINT "lead_search_hits_lead_search_id_fkey" FOREIGN KEY ("lead_search_id") REFERENCES "lead_searches"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "lead_search_hits" ADD CONSTRAINT "lead_search_hits_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "lead_events" ADD CONSTRAINT "lead_events_lead_id_fkey" FOREIGN KEY ("lead_id") REFERENCES "leads"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "jobs" ADD CONSTRAINT "jobs_parent_id_fkey" FOREIGN KEY ("parent_id") REFERENCES "jobs"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "jobs" ADD CONSTRAINT "jobs_account_id_fkey" FOREIGN KEY ("account_id") REFERENCES "accounts"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "jobs" ADD CONSTRAINT "jobs_lead_search_id_fkey" FOREIGN KEY ("lead_search_id") REFERENCES "lead_searches"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "api_usage" ADD CONSTRAINT "api_usage_job_id_fkey" FOREIGN KEY ("job_id") REFERENCES "jobs"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- Hand-added: usernames are always stored normalized (lowercase, no "@"), which makes
-- the unique index a case-insensitive dedupe (DECISIONS D-04).
ALTER TABLE "accounts" ADD CONSTRAINT "accounts_username_normalized"
  CHECK ("username" = lower("username") AND "username" !~ '^@' AND "username" ~ '^[a-z0-9._]{1,30}$');
ALTER TABLE "users" ADD CONSTRAINT "users_username_normalized" CHECK ("username" = lower("username"));
