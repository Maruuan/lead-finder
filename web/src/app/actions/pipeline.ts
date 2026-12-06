"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { DEMO_MESSAGE, isDemo } from "@/lib/env";
import { log } from "@/lib/log";
import { DECISIONS, decisionSchema, stageSchema } from "@/lib/pipeline";
import { enqueueJob } from "@/lib/worker";

export type DeskState = { error?: string; fieldErrors?: Record<string, string>; ok?: string; values?: Record<string, string> };

class UserError extends Error {}

function formValues(form: FormData): Record<string, string> {
  return Object.fromEntries([...form.entries()].filter(([k, v]) => typeof v === "string" && !k.startsWith("$")).map(([k, v]) => [k, String(v).slice(0, 2000)]));
}
function issues(err: { issues: { path: PropertyKey[]; message: string }[] }) {
  const out: Record<string, string> = {};
  for (const i of err.issues) out[String(i.path[0])] ??= i.message;
  return out;
}
const dateOnly = (s?: string) => (s ? new Date(`${s}T00:00:00Z`) : null);

/** W6: the founder decides on a prepared opportunity. The AI never decides; every decision is audited. */
export async function decideApprovalAction(_prev: DeskState, form: FormData): Promise<DeskState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const values = formValues(form);
  const p = decisionSchema.safeParse(values);
  if (!p.success) return { error: "Please fix the highlighted fields.", fieldErrors: issues(p.error), values };
  const { approvalId, decision, note, followUpOn } = p.data;
  const d = DECISIONS[decision];
  const actor = `user:${me.username}`;
  const now = new Date();
  let researchClinic: bigint | null = null;

  try {
    await db().$transaction(async (tx) => {
      const a = await tx.approval.findUnique({ where: { id: BigInt(approvalId) } });
      if (!a) throw new UserError("Approval not found.");
      // Only a pending approval can be decided, and only once (guards against double submits).
      const claimed = await tx.approval.updateMany({
        where: { id: a.id, status: "pending" },
        data: { status: d.status, decidedBy: actor, decidedAt: now, note: note || d.label },
      });
      if (claimed.count !== 1) throw new UserError("This item was already decided.");
      const m = /^opportunity:(\d+)$/.exec(a.subjectRef);
      if (a.type !== "opportunity" || !m) throw new UserError("This kind of approval is decided elsewhere.");
      const opp = await tx.opportunity.findUniqueOrThrow({ where: { id: BigInt(m[1]!) }, include: { clinic: { select: { status: true } } } });
      if (opp.stage === "won" || opp.stage === "lost") throw new UserError("The deal is already closed.");

      const data: Record<string, unknown> = {};
      if (d.stage && d.stage !== opp.stage) Object.assign(data, { stage: d.stage, stageChangedAt: now });
      if (decision === "reject") data.lostReason = note;
      if (decision === "approve_meeting") Object.assign(data, { nextStep: note || "Request a meeting", nextStepOn: dateOnly(followUpOn) ?? opp.nextStepOn });
      if (decision === "approve_proposal") Object.assign(data, { nextStep: note || "Prepare the proposal", nextStepOn: dateOnly(followUpOn) ?? opp.nextStepOn });
      if (decision === "follow_up") Object.assign(data, { nextStep: note || "Follow up", nextStepOn: dateOnly(followUpOn) });
      if (decision === "more_research") { data.nextStep = note || "More research requested"; researchClinic = opp.clinicId; }
      if (Object.keys(data).length) await tx.opportunity.update({ where: { id: opp.id }, data });
      if (decision === "reject" && !["client", "closed"].includes(opp.clinic.status))
        await tx.clinic.update({ where: { id: opp.clinicId }, data: { status: "deprioritized" } });

      await tx.auditLog.create({
        data: {
          actor, action: "approval_decided", entity: "approval", entityId: String(a.id),
          before: { status: "pending", stage: opp.stage, recommended: a.recommendedAction },
          after: { decision, status: d.status, stage: d.stage ?? opp.stage, note: note.slice(0, 300) },
        },
      });
    });
  } catch (e) {
    if (e instanceof UserError) return { error: e.message, values };
    log.error("decision failed", { approvalId, err: String(e) });
    return { error: "Could not save the decision. Nothing was changed.", values };
  }

  if (researchClinic != null) {
    const job = await db().job.create({ data: { type: "research_clinic", stage: "Queued", params: { clinic_id: Number(researchClinic) } } });
    try {
      await enqueueJob(job.id);
    } catch (e) {
      log.error("enqueue failed", { jobId: job.id, err: String(e) });
      await db().job.update({ where: { id: job.id }, data: { status: "failed", error: "Could not reach the worker.", finishedAt: new Date() } });
    }
  }
  revalidatePath("/approvals");
  revalidatePath("/pipeline");
  return { ok: `${DECISIONS[decision].label}: saved.${researchClinic != null ? " Research job started." : ""}` };
}

/** Stage changes are made only by a person (never by AI). Won needs a value, lost needs a reason (also enforced in the DB). */
export async function changeStageAction(_prev: DeskState, form: FormData): Promise<DeskState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const values = formValues(form);
  const p = stageSchema.safeParse(values);
  if (!p.success) return { error: "Please fix the highlighted fields.", fieldErrors: issues(p.error), values };
  const v = p.data;
  const actor = `user:${me.username}`;
  try {
    await db().$transaction(async (tx) => {
      const opp = await tx.opportunity.findUnique({ where: { id: BigInt(v.opportunityId) }, include: { clinic: { select: { status: true } } } });
      if (!opp) throw new UserError("Deal not found.");
      if ((opp.stage === "won" || opp.stage === "lost") && v.stage !== opp.stage)
        throw new UserError("This deal is closed. Open a new deal from the clinic page instead.");
      const changed = v.stage !== opp.stage;
      await tx.opportunity.update({
        where: { id: opp.id },
        data: {
          stage: v.stage, ...(changed ? { stageChangedAt: new Date() } : {}),
          valueEgp: v.valueEgp ?? opp.valueEgp, lostReason: v.stage === "lost" ? v.lostReason : opp.lostReason,
          nextStep: v.nextStep ?? null, nextStepOn: dateOnly(v.nextStepOn),
        },
      });
      if (changed && v.stage === "won") await tx.clinic.update({ where: { id: opp.clinicId }, data: { status: "client" } });
      if (changed && v.stage === "lost" && !["client", "closed"].includes(opp.clinic.status))
        await tx.clinic.update({ where: { id: opp.clinicId }, data: { status: "deprioritized" } });
      // Moving a deal by hand settles any pending desk item for it.
      if (changed) {
        await tx.approval.updateMany({
          where: { subjectRef: `opportunity:${opp.id}`, status: "pending" },
          data: { status: v.stage === "lost" ? "rejected" : "approved", decidedBy: actor, decidedAt: new Date(), note: `Stage set to ${v.stage} on the pipeline` },
        });
      }
      await tx.auditLog.create({
        data: {
          actor, action: changed ? "opportunity_stage_changed" : "opportunity_updated", entity: "opportunity", entityId: String(opp.id),
          before: { stage: opp.stage, value_egp: opp.valueEgp?.toString() ?? null, next_step: opp.nextStep },
          after: { stage: v.stage, value_egp: v.valueEgp ?? opp.valueEgp?.toString() ?? null, next_step: v.nextStep ?? null, lost_reason: v.lostReason ?? null },
        },
      });
    });
  } catch (e) {
    if (e instanceof UserError) return { error: e.message, values };
    log.error("stage change failed", { id: v.opportunityId, err: String(e) });
    return { error: "Could not save. Nothing was changed.", values };
  }
  revalidatePath("/pipeline");
  return { ok: "Saved." };
}

/** Add a clinic to the pipeline by hand (e.g. an inbound call). The founder adds it, so no approval is needed. */
export async function addToPipelineAction(_prev: DeskState, form: FormData): Promise<DeskState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const id = String(form.get("clinicId") ?? "");
  const channel = String(form.get("channel") ?? "");
  if (!/^\d{1,18}$/.test(id) || !["remote", "field", "inbound"].includes(channel)) return { error: "Choose where the lead came from." };
  const clinicId = BigInt(id);
  const open = await db().opportunity.findFirst({ where: { clinicId, stage: { notIn: ["won", "lost"] } } });
  if (open) redirect(`/pipeline/${open.id}`);
  const supp = await db().suppressionEntry.findFirst({ where: { scope: "clinic", refId: clinicId } });
  if (supp) return { error: "This clinic asked not to be contacted." };
  let oppId: bigint;
  try {
    oppId = await db().$transaction(async (tx) => {
      const o = await tx.opportunity.create({ data: { clinicId, sourceChannel: channel as "remote" | "field" | "inbound", stage: "qualified" } });
      const c = await tx.clinic.findUniqueOrThrow({ where: { id: clinicId }, select: { status: true } });
      if (c.status === "new" || c.status === "researching") await tx.clinic.update({ where: { id: clinicId }, data: { status: "qualified" } });
      await tx.auditLog.create({ data: { actor: `user:${me.username}`, action: "opportunity_opened", entity: "opportunity", entityId: String(o.id), after: { clinic: id, channel, manual: true } } });
      return o.id;
    });
  } catch (e) {
    log.error("add to pipeline failed", { clinicId: id, err: String(e) });
    return { error: "Could not add it. It may already have an open deal — reload the page." };
  }
  redirect(`/pipeline/${oppId}`);
}
