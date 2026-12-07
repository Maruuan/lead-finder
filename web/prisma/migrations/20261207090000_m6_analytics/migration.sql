-- M6 analytics.
-- 1) Retainer end (for "retainer retention"). Only a won deal can have an ended retainer, and it needs a reason.
ALTER TABLE "opportunities" ADD COLUMN "retainer_ended_at" TIMESTAMPTZ, ADD COLUMN "retainer_end_reason" TEXT;
ALTER TABLE "opportunities" ADD CONSTRAINT "opportunity_retainer_end_valid"
  CHECK (retainer_ended_at IS NULL OR (stage = 'won' AND length(trim(coalesce(retainer_end_reason, ''))) > 0));

-- 2) Stage history, written by the database itself so no code path can skip it.
CREATE TABLE "opportunity_stage_history" (
    "id" BIGSERIAL NOT NULL,
    "opportunity_id" BIGINT NOT NULL,
    "from_stage" "opportunity_stage",
    "to_stage" "opportunity_stage" NOT NULL,
    "changed_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "opportunity_stage_history_pkey" PRIMARY KEY ("id")
);
CREATE INDEX "opportunity_stage_history_opportunity_id_idx" ON "opportunity_stage_history"("opportunity_id");
CREATE INDEX "opportunity_stage_history_to_stage_changed_at_idx" ON "opportunity_stage_history"("to_stage", "changed_at");
ALTER TABLE "opportunity_stage_history" ADD CONSTRAINT "opportunity_stage_history_opportunity_id_fkey"
  FOREIGN KEY ("opportunity_id") REFERENCES "opportunities"("id") ON DELETE CASCADE ON UPDATE CASCADE;

CREATE OR REPLACE FUNCTION record_opportunity_stage() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    INSERT INTO opportunity_stage_history (opportunity_id, from_stage, to_stage, changed_at) VALUES (NEW.id, NULL, NEW.stage, NEW.created_at);
  ELSIF NEW.stage IS DISTINCT FROM OLD.stage THEN
    INSERT INTO opportunity_stage_history (opportunity_id, from_stage, to_stage, changed_at)
      VALUES (NEW.id, OLD.stage, NEW.stage, CASE WHEN NEW.stage_changed_at IS DISTINCT FROM OLD.stage_changed_at THEN NEW.stage_changed_at ELSE now() END);
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER opportunity_stage_history_ins AFTER INSERT ON opportunities FOR EACH ROW EXECUTE FUNCTION record_opportunity_stage();
CREATE TRIGGER opportunity_stage_history_upd AFTER UPDATE OF stage ON opportunities FOR EACH ROW EXECUTE FUNCTION record_opportunity_stage();

-- History is append-only (rows go away only with their deal).
CREATE OR REPLACE FUNCTION opportunity_stage_history_no_update() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'opportunity_stage_history is append-only'; END $$ LANGUAGE plpgsql;
CREATE TRIGGER opportunity_stage_history_immutable BEFORE UPDATE ON opportunity_stage_history FOR EACH ROW EXECUTE FUNCTION opportunity_stage_history_no_update();

-- Backfill deals that existed before M6, from the audit log (best effort).
INSERT INTO opportunity_stage_history (opportunity_id, from_stage, to_stage, changed_at)
SELECT o.id, NULL,
       coalesce((SELECT (a.before->>'stage')::opportunity_stage FROM audit_logs a
                 WHERE a.action = 'opportunity_stage_changed' AND a.entity = 'opportunity' AND a.entity_id = o.id::text
                 ORDER BY a.at LIMIT 1), o.stage),
       o.created_at
FROM opportunities o;
INSERT INTO opportunity_stage_history (opportunity_id, from_stage, to_stage, changed_at)
SELECT a.entity_id::bigint, (a.before->>'stage')::opportunity_stage, (a.after->>'stage')::opportunity_stage, a.at
FROM audit_logs a JOIN opportunities o ON o.id::text = a.entity_id
WHERE a.action = 'opportunity_stage_changed' AND a.entity = 'opportunity';
INSERT INTO opportunity_stage_history (opportunity_id, from_stage, to_stage, changed_at)
SELECT substring(p.subject_ref from 13)::bigint, (a.before->>'stage')::opportunity_stage, (a.after->>'stage')::opportunity_stage, a.at
FROM audit_logs a JOIN approvals p ON p.id::text = a.entity_id
WHERE a.action = 'approval_decided' AND a.entity = 'approval' AND p.subject_ref ~ '^opportunity:[0-9]+$'
  AND a.before->>'stage' IS DISTINCT FROM a.after->>'stage'
  AND EXISTS (SELECT 1 FROM opportunities o WHERE o.id = substring(p.subject_ref from 13)::bigint);
