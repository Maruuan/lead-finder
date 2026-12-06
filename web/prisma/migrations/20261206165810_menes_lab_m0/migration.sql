-- CreateEnum
CREATE TYPE "clinic_status" AS ENUM ('new', 'researching', 'qualified', 'deprioritized', 'client', 'closed');

-- CreateEnum
CREATE TYPE "data_class" AS ENUM ('P', 'B');

-- CreateEnum
CREATE TYPE "contact_channel" AS ENUM ('email', 'phone', 'whatsapp', 'instagram_dm', 'linkedin');

-- CreateEnum
CREATE TYPE "source_kind" AS ENUM ('website', 'directory', 'maps', 'instagram', 'searxng', 'field_visit', 'manual', 'import');

-- CreateEnum
CREATE TYPE "permission_method" AS ENUM ('field_visit', 'inbound', 'written', 'form');

-- CreateEnum
CREATE TYPE "permission_status" AS ENUM ('active', 'withdrawn', 'expired');

-- CreateEnum
CREATE TYPE "suppression_scope" AS ENUM ('clinic', 'contact', 'contact_point');

-- CreateEnum
CREATE TYPE "campaign_status" AS ENUM ('draft', 'pending_approval', 'approved', 'paused', 'archived');

-- CreateEnum
CREATE TYPE "template_status" AS ENUM ('draft', 'pending_approval', 'approved', 'retired');

-- CreateEnum
CREATE TYPE "outreach_state" AS ENUM ('researched', 'channel_checked', 'drafted', 'approved', 'eligible', 'sent', 'replied', 'escalated', 'blocked');

-- CreateEnum
CREATE TYPE "interaction_channel" AS ENUM ('email', 'call', 'visit', 'whatsapp', 'meeting', 'inbound');

-- CreateEnum
CREATE TYPE "reply_class" AS ENUM ('interested', 'referral_to_marketing', 'wrong_contact', 'info_request', 'not_interested', 'unsubscribe', 'no_response');

-- CreateEnum
CREATE TYPE "visit_status" AS ENUM ('planned', 'done', 'cancelled');

-- CreateEnum
CREATE TYPE "visit_outcome" AS ENUM ('decision_maker_met', 'referred_to_marketing', 'permission_obtained', 'asked_to_return', 'no_relevant_person', 'not_interested', 'requested_no_contact');

-- CreateEnum
CREATE TYPE "opportunity_channel" AS ENUM ('remote', 'field', 'inbound');

-- CreateEnum
CREATE TYPE "opportunity_stage" AS ENUM ('qualified', 'meeting', 'audit', 'proposal', 'negotiation', 'won', 'lost');

-- CreateEnum
CREATE TYPE "approval_type" AS ENUM ('campaign', 'template', 'opportunity', 'meeting', 'proposal', 'system_flag');

-- CreateEnum
CREATE TYPE "approval_status" AS ENUM ('pending', 'approved', 'changes_requested', 'rejected');

-- AlterTable
ALTER TABLE "accounts" ADD COLUMN     "clinic_id" BIGINT;

-- CreateTable
CREATE TABLE "sources" (
    "id" BIGSERIAL NOT NULL,
    "kind" "source_kind" NOT NULL,
    "url" TEXT,
    "note" TEXT,
    "captured_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "captured_by" TEXT NOT NULL,
    "snapshot_ref" TEXT,

    CONSTRAINT "sources_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "clinics" (
    "id" BIGSERIAL NOT NULL,
    "name" TEXT NOT NULL,
    "name_normalized" TEXT NOT NULL,
    "specialties" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "type" TEXT,
    "website" TEXT,
    "website_domain" TEXT,
    "status" "clinic_status" NOT NULL DEFAULT 'new',
    "owner_notes" TEXT NOT NULL DEFAULT '',
    "source_id" BIGINT,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "clinics_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "branches" (
    "id" BIGSERIAL NOT NULL,
    "clinic_id" BIGINT NOT NULL,
    "name" TEXT,
    "address" TEXT,
    "area" TEXT,
    "city" TEXT,
    "lat" DECIMAL(9,6),
    "lng" DECIMAL(9,6),
    "maps_url" TEXT,
    "public_phone" TEXT,
    "opening_hours" TEXT,
    "source_id" BIGINT,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "branches_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "contacts" (
    "id" BIGSERIAL NOT NULL,
    "clinic_id" BIGINT NOT NULL,
    "branch_id" BIGINT,
    "full_name" TEXT,
    "role" TEXT,
    "role_verified" BOOLEAN NOT NULL DEFAULT false,
    "verification_method" TEXT,
    "data_class" "data_class" NOT NULL DEFAULT 'P',
    "source_id" BIGINT,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "contacts_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "contact_points" (
    "id" BIGSERIAL NOT NULL,
    "clinic_id" BIGINT NOT NULL,
    "contact_id" BIGINT,
    "channel" "contact_channel" NOT NULL,
    "value" TEXT NOT NULL,
    "value_hash" TEXT NOT NULL,
    "is_business_listing" BOOLEAN NOT NULL DEFAULT false,
    "data_class" "data_class" NOT NULL DEFAULT 'P',
    "source_id" BIGINT,
    "verified_at" TIMESTAMPTZ,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "contact_points_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "research_profiles" (
    "id" BIGSERIAL NOT NULL,
    "clinic_id" BIGINT NOT NULL,
    "version" INTEGER NOT NULL,
    "findings" JSONB NOT NULL DEFAULT '[]',
    "hypotheses" JSONB NOT NULL DEFAULT '[]',
    "opportunity_summary" TEXT,
    "provider" TEXT,
    "model" TEXT,
    "prompt_version" TEXT,
    "data_classes_sent" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "research_profiles_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "lead_scores" (
    "id" BIGSERIAL NOT NULL,
    "clinic_id" BIGINT NOT NULL,
    "commercial" SMALLINT NOT NULL,
    "marketing_opportunity" SMALLINT NOT NULL,
    "scale_growth" SMALLINT NOT NULL,
    "decision_maker_access" SMALLINT NOT NULL,
    "geography" SMALLINT NOT NULL,
    "total" SMALLINT NOT NULL,
    "band" TEXT NOT NULL,
    "rationale" JSONB NOT NULL DEFAULT '{}',
    "computed_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "lead_scores_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "discovery_runs" (
    "id" BIGSERIAL NOT NULL,
    "criteria" JSONB NOT NULL DEFAULT '{}',
    "sources" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "counts" JSONB NOT NULL DEFAULT '{}',
    "cost_usd" DECIMAL(10,4) NOT NULL DEFAULT 0,
    "job_id" UUID,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "discovery_runs_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "permissions" (
    "id" BIGSERIAL NOT NULL,
    "contact_point_id" BIGINT NOT NULL,
    "channel" "contact_channel" NOT NULL,
    "purpose" TEXT NOT NULL,
    "method" "permission_method" NOT NULL,
    "obtained_at" TIMESTAMPTZ NOT NULL,
    "evidence_text" TEXT NOT NULL,
    "evidence_file" TEXT,
    "scope" TEXT NOT NULL,
    "recorded_by" TEXT NOT NULL,
    "status" "permission_status" NOT NULL DEFAULT 'active',
    "withdrawn_at" TIMESTAMPTZ,
    "last_communication_at" TIMESTAMPTZ,
    "retain_until" TIMESTAMPTZ,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "permissions_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "suppression_list" (
    "id" BIGSERIAL NOT NULL,
    "scope" "suppression_scope" NOT NULL,
    "ref_id" BIGINT,
    "value_hash" TEXT,
    "reason" TEXT NOT NULL,
    "source" TEXT NOT NULL,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "suppression_list_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "audit_logs" (
    "id" BIGSERIAL NOT NULL,
    "actor" TEXT NOT NULL,
    "action" TEXT NOT NULL,
    "entity" TEXT NOT NULL,
    "entity_id" TEXT,
    "before" JSONB,
    "after" JSONB,
    "at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "audit_logs_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "system_flags" (
    "key" TEXT NOT NULL,
    "value" BOOLEAN NOT NULL,
    "note" TEXT NOT NULL DEFAULT '',
    "updated_by" TEXT NOT NULL DEFAULT 'system',
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "system_flags_pkey" PRIMARY KEY ("key")
);

-- CreateTable
CREATE TABLE "campaigns" (
    "id" BIGSERIAL NOT NULL,
    "name" TEXT NOT NULL,
    "channel" "contact_channel" NOT NULL,
    "targeting_rules" JSONB NOT NULL DEFAULT '{}',
    "status" "campaign_status" NOT NULL DEFAULT 'draft',
    "approved_by" TEXT,
    "approved_at" TIMESTAMPTZ,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "campaigns_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "campaign_templates" (
    "id" BIGSERIAL NOT NULL,
    "campaign_id" BIGINT NOT NULL,
    "version" INTEGER NOT NULL,
    "language" TEXT NOT NULL DEFAULT 'en',
    "body" TEXT NOT NULL,
    "variables" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "status" "template_status" NOT NULL DEFAULT 'draft',
    "approved_by" TEXT,
    "approved_at" TIMESTAMPTZ,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "campaign_templates_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "outreach_messages" (
    "id" BIGSERIAL NOT NULL,
    "campaign_id" BIGINT NOT NULL,
    "template_version_id" BIGINT,
    "clinic_id" BIGINT NOT NULL,
    "contact_point_id" BIGINT,
    "state" "outreach_state" NOT NULL DEFAULT 'researched',
    "blocked_reason" TEXT,
    "draft_body" TEXT,
    "sent_at" TIMESTAMPTZ,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "outreach_messages_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "interactions" (
    "id" BIGSERIAL NOT NULL,
    "clinic_id" BIGINT NOT NULL,
    "contact_id" BIGINT,
    "channel" "interaction_channel" NOT NULL,
    "direction" TEXT NOT NULL,
    "summary" TEXT NOT NULL,
    "classification" "reply_class",
    "classified_by" TEXT,
    "occurred_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "interactions_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "field_visits" (
    "id" BIGSERIAL NOT NULL,
    "clinic_id" BIGINT NOT NULL,
    "branch_id" BIGINT,
    "assigned_to" TEXT,
    "planned_for" DATE,
    "route_cluster" TEXT,
    "brief_snapshot" JSONB,
    "status" "visit_status" NOT NULL DEFAULT 'planned',
    "outcome" "visit_outcome",
    "person_reached" TEXT,
    "next_action" TEXT,
    "follow_up_on" DATE,
    "notes" TEXT NOT NULL DEFAULT '',
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "field_visits_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "opportunities" (
    "id" BIGSERIAL NOT NULL,
    "clinic_id" BIGINT NOT NULL,
    "source_channel" "opportunity_channel" NOT NULL,
    "stage" "opportunity_stage" NOT NULL DEFAULT 'qualified',
    "value_egp" DECIMAL(12,2),
    "lost_reason" TEXT,
    "owner" TEXT NOT NULL DEFAULT 'founder',
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ NOT NULL,

    CONSTRAINT "opportunities_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "approvals" (
    "id" BIGSERIAL NOT NULL,
    "type" "approval_type" NOT NULL,
    "subject_ref" TEXT NOT NULL,
    "prepared_context" JSONB NOT NULL DEFAULT '{}',
    "recommended_action" TEXT,
    "status" "approval_status" NOT NULL DEFAULT 'pending',
    "decided_by" TEXT,
    "decided_at" TIMESTAMPTZ,
    "note" TEXT,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "approvals_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "sources_kind_captured_at_idx" ON "sources"("kind", "captured_at");

-- CreateIndex
CREATE INDEX "clinics_name_normalized_idx" ON "clinics"("name_normalized");

-- CreateIndex
CREATE INDEX "clinics_website_domain_idx" ON "clinics"("website_domain");

-- CreateIndex
CREATE INDEX "clinics_status_idx" ON "clinics"("status");

-- CreateIndex
CREATE INDEX "branches_clinic_id_idx" ON "branches"("clinic_id");

-- CreateIndex
CREATE INDEX "branches_city_area_idx" ON "branches"("city", "area");

-- CreateIndex
CREATE INDEX "contacts_clinic_id_idx" ON "contacts"("clinic_id");

-- CreateIndex
CREATE INDEX "contact_points_value_hash_idx" ON "contact_points"("value_hash");

-- CreateIndex
CREATE UNIQUE INDEX "contact_points_clinic_id_channel_value_hash_key" ON "contact_points"("clinic_id", "channel", "value_hash");

-- CreateIndex
CREATE UNIQUE INDEX "research_profiles_clinic_id_version_key" ON "research_profiles"("clinic_id", "version");

-- CreateIndex
CREATE INDEX "lead_scores_clinic_id_computed_at_idx" ON "lead_scores"("clinic_id", "computed_at" DESC);

-- CreateIndex
CREATE INDEX "permissions_contact_point_id_channel_status_idx" ON "permissions"("contact_point_id", "channel", "status");

-- CreateIndex
CREATE INDEX "suppression_list_scope_ref_id_idx" ON "suppression_list"("scope", "ref_id");

-- CreateIndex
CREATE INDEX "suppression_list_value_hash_idx" ON "suppression_list"("value_hash");

-- CreateIndex
CREATE INDEX "audit_logs_entity_entity_id_idx" ON "audit_logs"("entity", "entity_id");

-- CreateIndex
CREATE INDEX "audit_logs_at_idx" ON "audit_logs"("at");

-- CreateIndex
CREATE UNIQUE INDEX "campaign_templates_campaign_id_version_key" ON "campaign_templates"("campaign_id", "version");

-- CreateIndex
CREATE INDEX "outreach_messages_state_idx" ON "outreach_messages"("state");

-- CreateIndex
CREATE INDEX "interactions_clinic_id_occurred_at_idx" ON "interactions"("clinic_id", "occurred_at" DESC);

-- CreateIndex
CREATE INDEX "field_visits_planned_for_status_idx" ON "field_visits"("planned_for", "status");

-- CreateIndex
CREATE INDEX "opportunities_stage_idx" ON "opportunities"("stage");

-- CreateIndex
CREATE INDEX "approvals_status_type_idx" ON "approvals"("status", "type");

-- AddForeignKey
ALTER TABLE "accounts" ADD CONSTRAINT "accounts_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "branches" ADD CONSTRAINT "branches_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "contacts" ADD CONSTRAINT "contacts_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "contacts" ADD CONSTRAINT "contacts_branch_id_fkey" FOREIGN KEY ("branch_id") REFERENCES "branches"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "contact_points" ADD CONSTRAINT "contact_points_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "contact_points" ADD CONSTRAINT "contact_points_contact_id_fkey" FOREIGN KEY ("contact_id") REFERENCES "contacts"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "research_profiles" ADD CONSTRAINT "research_profiles_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "lead_scores" ADD CONSTRAINT "lead_scores_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "permissions" ADD CONSTRAINT "permissions_contact_point_id_fkey" FOREIGN KEY ("contact_point_id") REFERENCES "contact_points"("id") ON DELETE RESTRICT ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "campaign_templates" ADD CONSTRAINT "campaign_templates_campaign_id_fkey" FOREIGN KEY ("campaign_id") REFERENCES "campaigns"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "outreach_messages" ADD CONSTRAINT "outreach_messages_campaign_id_fkey" FOREIGN KEY ("campaign_id") REFERENCES "campaigns"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "outreach_messages" ADD CONSTRAINT "outreach_messages_template_version_id_fkey" FOREIGN KEY ("template_version_id") REFERENCES "campaign_templates"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "outreach_messages" ADD CONSTRAINT "outreach_messages_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "outreach_messages" ADD CONSTRAINT "outreach_messages_contact_point_id_fkey" FOREIGN KEY ("contact_point_id") REFERENCES "contact_points"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "interactions" ADD CONSTRAINT "interactions_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "interactions" ADD CONSTRAINT "interactions_contact_id_fkey" FOREIGN KEY ("contact_id") REFERENCES "contacts"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "field_visits" ADD CONSTRAINT "field_visits_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "field_visits" ADD CONSTRAINT "field_visits_branch_id_fkey" FOREIGN KEY ("branch_id") REFERENCES "branches"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "opportunities" ADD CONSTRAINT "opportunities_clinic_id_fkey" FOREIGN KEY ("clinic_id") REFERENCES "clinics"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- ── Hand-added guard rails (docs/MENES_LAB_PLAN.md §2) ─────────────────────────
-- Safe defaults: nothing is sent and no cloud AI is used until the founder approves a change.
INSERT INTO "system_flags" ("key", "value", "note", "updated_by", "updated_at") VALUES
  ('sending_enabled', false, 'Outbound marketing sending. Off until legal basis, consent process and licensing are confirmed.', 'migration', now()),
  ('cloud_ai_for_public_data', false, 'Allow cloud AI (e.g. Gemini) for PUBLIC business content only. Personal data never leaves local AI.', 'migration', now())
ON CONFLICT ("key") DO NOTHING;

-- Score dimensions stay inside the agreed weights (25/25/20/15/15).
ALTER TABLE "lead_scores" ADD CONSTRAINT "lead_scores_ranges" CHECK (
  commercial BETWEEN 0 AND 25 AND marketing_opportunity BETWEEN 0 AND 25 AND scale_growth BETWEEN 0 AND 20
  AND decision_maker_access BETWEEN 0 AND 15 AND geography BETWEEN 0 AND 15
  AND total = commercial + marketing_opportunity + scale_growth + decision_maker_access + geography);

-- A permission without evidence is not a permission.
ALTER TABLE "permissions" ADD CONSTRAINT "permissions_evidence_required" CHECK (length(trim(evidence_text)) > 0);
ALTER TABLE "permissions" ADD CONSTRAINT "permissions_withdrawn_has_date" CHECK (status <> 'withdrawn' OR withdrawn_at IS NOT NULL);

-- Suppression entries must identify something.
ALTER TABLE "suppression_list" ADD CONSTRAINT "suppression_target" CHECK (ref_id IS NOT NULL OR value_hash IS NOT NULL);

-- A message can only be "sent" with a sent_at timestamp, and "blocked" always carries a reason.
ALTER TABLE "outreach_messages" ADD CONSTRAINT "outreach_sent_has_time" CHECK (state <> 'sent' OR sent_at IS NOT NULL);
ALTER TABLE "outreach_messages" ADD CONSTRAINT "outreach_blocked_has_reason" CHECK (state <> 'blocked' OR blocked_reason IS NOT NULL);

-- The audit log is append-only.
CREATE OR REPLACE FUNCTION audit_logs_append_only() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'audit_logs is append-only (% not allowed)', TG_OP;
END; $$ LANGUAGE plpgsql;
CREATE TRIGGER audit_logs_no_update BEFORE UPDATE OR DELETE ON "audit_logs"
  FOR EACH ROW EXECUTE FUNCTION audit_logs_append_only();
