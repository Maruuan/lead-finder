-- AlterTable
ALTER TABLE "opportunities" ADD COLUMN     "next_step" TEXT,
ADD COLUMN     "next_step_on" DATE,
ADD COLUMN     "stage_changed_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP;

-- Guard rails (M4), enforced by the database even if application code has a bug.
-- A won deal has a value; a lost deal has a reason.
ALTER TABLE "opportunities" ADD CONSTRAINT "opportunity_won_has_value" CHECK (stage <> 'won' OR value_egp IS NOT NULL);
ALTER TABLE "opportunities" ADD CONSTRAINT "opportunity_lost_has_reason" CHECK (stage <> 'lost' OR length(trim(coalesce(lost_reason, ''))) > 0);
ALTER TABLE "opportunities" ADD CONSTRAINT "opportunity_value_positive" CHECK (value_egp IS NULL OR value_egp >= 0);
-- At most one open deal per clinic.
CREATE UNIQUE INDEX "opportunities_one_open_per_clinic" ON "opportunities" (clinic_id) WHERE stage NOT IN ('won', 'lost');
-- A decided approval records who decided and when.
ALTER TABLE "approvals" ADD CONSTRAINT "approval_decided_has_who" CHECK (status = 'pending' OR (decided_by IS NOT NULL AND decided_at IS NOT NULL));
-- Only one pending approval per subject.
CREATE UNIQUE INDEX "approvals_one_pending_per_subject" ON "approvals" (subject_ref) WHERE status = 'pending';
