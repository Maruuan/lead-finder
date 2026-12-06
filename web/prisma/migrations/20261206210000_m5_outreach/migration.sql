-- AlterTable
ALTER TABLE "campaigns" ADD COLUMN     "purpose" TEXT NOT NULL DEFAULT '';

-- AlterTable
ALTER TABLE "interactions" ADD COLUMN     "ai_note" TEXT,
ADD COLUMN     "ai_suggestion" "reply_class",
ADD COLUMN     "outreach_message_id" BIGINT;

-- AlterTable
ALTER TABLE "outreach_messages" ADD COLUMN     "approved_by" TEXT,
ADD COLUMN     "gate_checked_at" TIMESTAMPTZ,
ADD COLUMN     "gate_reasons" TEXT[] DEFAULT ARRAY[]::TEXT[];

-- CreateIndex
CREATE UNIQUE INDEX "outreach_messages_campaign_id_contact_point_id_key" ON "outreach_messages"("campaign_id", "contact_point_id");

-- AddForeignKey
ALTER TABLE "interactions" ADD CONSTRAINT "interactions_outreach_message_id_fkey" FOREIGN KEY ("outreach_message_id") REFERENCES "outreach_messages"("id") ON DELETE SET NULL ON UPDATE CASCADE;


-- Guard rails (M5).
-- An approved campaign / template version records who approved it.
ALTER TABLE "campaigns" ADD CONSTRAINT "campaign_approved_has_who" CHECK (status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL));
ALTER TABLE "campaign_templates" ADD CONSTRAINT "template_approved_has_who" CHECK (status NOT IN ('approved', 'retired') OR (approved_by IS NOT NULL AND approved_at IS NOT NULL));
ALTER TABLE "campaign_templates" ADD CONSTRAINT "template_language" CHECK (language IN ('ar', 'en'));
-- Approved template text can never change: edits create a new version. Retired versions stay retired.
CREATE OR REPLACE FUNCTION template_version_immutable() RETURNS trigger AS $$
BEGIN
  IF OLD.status IN ('approved', 'retired') AND (NEW.body IS DISTINCT FROM OLD.body OR NEW.language IS DISTINCT FROM OLD.language
      OR NEW.version IS DISTINCT FROM OLD.version OR NEW.campaign_id IS DISTINCT FROM OLD.campaign_id) THEN
    RAISE EXCEPTION 'approved template versions are immutable; create a new version';
  END IF;
  IF OLD.status = 'retired' AND NEW.status <> 'retired' THEN
    RAISE EXCEPTION 'a retired template version cannot be reactivated';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER campaign_templates_immutable BEFORE UPDATE ON "campaign_templates" FOR EACH ROW EXECUTE FUNCTION template_version_immutable();
-- A sent message keeps its text.
CREATE OR REPLACE FUNCTION outreach_sent_immutable() RETURNS trigger AS $$
BEGIN
  IF OLD.state IN ('sent', 'replied', 'escalated') AND NEW.draft_body IS DISTINCT FROM OLD.draft_body THEN
    RAISE EXCEPTION 'the text of a sent message cannot change';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER outreach_messages_sent_immutable BEFORE UPDATE ON "outreach_messages" FOR EACH ROW EXECUTE FUNCTION outreach_sent_immutable();
