"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { openOpportunityForReview } from "@/lib/approval-context";
import { requireUser } from "@/lib/auth/session";
import { valueHash, type Channel } from "@/lib/contact-values";
import { db } from "@/lib/db";
import { DEMO_MESSAGE, isDemo } from "@/lib/env";
import { log } from "@/lib/log";
import { nextClinicStatus, OUTCOMES, outcomeSchema, retainUntil } from "@/lib/visit-outcome";
import { enqueueJob } from "@/lib/worker";

export type FieldState = { error?: string; fieldErrors?: Record<string, string>; ok?: string; values?: Record<string, string> };

async function startPlanJob(params: Record<string, unknown>): Promise<string> {
  const job = await db().job.create({ data: { type: "plan_field_visits", stage: "Queued", params: params as never } });
  try {
    await enqueueJob(job.id);
  } catch (e) {
    log.error("enqueue failed", { jobId: job.id, err: String(e) });
    await db().job.update({ where: { id: job.id }, data: { status: "failed", error: "Could not reach the worker.", finishedAt: new Date() } });
  }
  return job.id;
}

const planSchema = z.object({
  city: z.string().trim().min(1).max(100),
  area: z.string().trim().max(100).optional(),
  day: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  maxVisits: z.coerce.number().int().min(1).max(30),
});

/** W5: plan a day of visits in a city/area (worker picks clinics, groups routes, writes briefs). */
export async function planVisitsAction(_prev: FieldState, form: FormData): Promise<FieldState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const p = planSchema.safeParse(Object.fromEntries(form));
  if (!p.success) return { error: "Choose a city, a date and how many visits (1–30)." };
  const id = await startPlanJob({ city: p.data.city, area: p.data.area || null, day: p.data.day, max_visits: p.data.maxVisits, assigned_to: me.username });
  redirect(`/jobs/${id}`);
}

/** Plan a visit to one clinic (from the clinic page). */
export async function planClinicVisitAction(_prev: FieldState, form: FormData): Promise<FieldState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const id = String(form.get("clinicId") ?? "");
  const day = String(form.get("day") ?? "");
  if (!/^\d{1,18}$/.test(id) || !/^\d{4}-\d{2}-\d{2}$/.test(day)) return { error: "Pick a date." };
  const supp = await db().suppressionEntry.findFirst({ where: { scope: "clinic", refId: BigInt(id) } });
  if (supp) return { error: "This clinic asked not to be contacted. Visits are blocked." };
  const jobId = await startPlanJob({ clinic_ids: [Number(id)], day, max_visits: 1, assigned_to: me.username });
  redirect(`/jobs/${jobId}`);
}

/** Record what happened at a visit. One transaction: visit, person, permission, suppression, interaction, status, audit. */
export async function recordOutcomeAction(_prev: FieldState, form: FormData): Promise<FieldState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const raw = Object.fromEntries(form);
  // React resets the form after an action; send typed values back so nothing has to be re-entered.
  const values = Object.fromEntries(Object.entries(raw).filter(([k, x]) => typeof x === "string" && !k.startsWith("$")).map(([k, x]) => [k, String(x).slice(0, 4000)]));
  const parsed = outcomeSchema.safeParse(raw);
  if (!parsed.success) {
    const fieldErrors: Record<string, string> = {};
    for (const i of parsed.error.issues) fieldErrors[String(i.path[0])] ??= i.message;
    return { error: "Please fix the highlighted fields.", fieldErrors, values };
  }
  const v = parsed.data;
  const actor = `user:${me.username}`;
  const now = new Date();

  try {
    await db().$transaction(async (tx) => {
      const visit = await tx.fieldVisit.findUnique({ where: { id: BigInt(v.visitId) }, include: { clinic: true } });
      if (!visit) throw new UserError("Visit not found.");
      if (visit.status !== "planned") throw new UserError("This visit is already closed.");
      const clinicId = visit.clinicId;

      // The person met — verified in person.
      let contactId: bigint | null = null;
      if (v.personName) {
        const existing = await tx.contact.findFirst({ where: { clinicId, fullName: { equals: v.personName, mode: "insensitive" } } });
        const src = await tx.source.create({ data: { kind: "field_visit", capturedBy: actor, note: `Visit #${visit.id}` } });
        const data = { role: v.personRole ?? existing?.role ?? null, roleVerified: Boolean(v.personRole ?? existing?.role), verificationMethod: "field_visit" };
        const c = existing
          ? await tx.contact.update({ where: { id: existing.id }, data })
          : await tx.contact.create({ data: { clinicId, branchId: visit.branchId, fullName: v.personName, dataClass: "P", sourceId: src.id, ...data } });
        contactId = c.id;
      }

      // Permission with evidence.
      if (v.outcome === "permission_obtained") {
        const ch = v.permChannel as Channel;
        const hash = valueHash(ch, v.permValue!);
        const suppressed = await tx.suppressionEntry.findFirst({ where: { OR: [{ valueHash: hash }, { scope: "clinic", refId: clinicId }] } });
        if (suppressed) throw new UserError("This contact is on the do-not-contact list, so a permission can't be recorded.", "permValue");
        let cp = await tx.contactPoint.findFirst({ where: { clinicId, channel: ch, valueHash: hash } });
        cp ??= await tx.contactPoint.create({
          data: { clinicId, contactId, channel: ch, value: v.permValue!, valueHash: hash, isBusinessListing: false, dataClass: "P", verifiedAt: now },
        });
        const perm = await tx.permission.create({
          data: {
            contactPointId: cp.id, channel: ch, purpose: v.permPurpose!, method: "field_visit", obtainedAt: now, evidenceText: v.permEvidence!,
            scope: v.permScope ?? v.permPurpose!, recordedBy: actor, lastCommunicationAt: now, retainUntil: retainUntil(now),
          },
        });
        await tx.auditLog.create({ data: { actor, action: "permission_recorded", entity: "permission", entityId: String(perm.id), after: { channel: ch, method: "field_visit", visit: String(visit.id) } } });
      }

      // "Don't contact us": suppress the clinic and every known channel, withdraw permissions.
      if (v.outcome === "requested_no_contact") {
        await tx.suppressionEntry.create({ data: { scope: "clinic", refId: clinicId, reason: "requested_no_contact", source: `field visit #${visit.id}` } });
        const points = await tx.contactPoint.findMany({ where: { clinicId } });
        for (const p of points) {
          if (!(await tx.suppressionEntry.findFirst({ where: { valueHash: p.valueHash } })))
            await tx.suppressionEntry.create({ data: { scope: "contact_point", valueHash: p.valueHash, reason: "requested_no_contact", source: `field visit #${visit.id}` } });
        }
        const withdrawn = await tx.permission.updateMany({ where: { contactPoint: { clinicId }, status: "active" }, data: { status: "withdrawn", withdrawnAt: now } });
        await tx.auditLog.create({ data: { actor, action: "suppression_added", entity: "clinic", entityId: String(clinicId), after: { reason: "requested_no_contact", contact_points: points.length, permissions_withdrawn: withdrawn.count } } });
      }

      await tx.fieldVisit.update({
        where: { id: visit.id },
        data: {
          status: "done", outcome: v.outcome, personReached: v.personName ? [v.personName, v.personRole].filter(Boolean).join(" — ") : null,
          nextAction: v.nextAction ?? null, followUpOn: v.followUpOn ? new Date(`${v.followUpOn}T00:00:00Z`) : null, notes: v.notes,
        },
      });
      await tx.interaction.create({
        data: { clinicId, contactId, channel: "visit", direction: "out", summary: `${OUTCOMES[v.outcome]}${v.notes ? ` — ${v.notes.slice(0, 300)}` : ""}`, occurredAt: now },
      });
      const status = nextClinicStatus(visit.clinic.status, v.outcome);
      if (status !== visit.clinic.status) await tx.clinic.update({ where: { id: clinicId }, data: { status: status as never } });
      // Positive visit → open a deal and queue it on the founder desk with the prepared context.
      if (v.outcome === "decision_maker_met" || v.outcome === "permission_obtained" || v.outcome === "referred_to_marketing") {
        await openOpportunityForReview(tx, clinicId, "field", actor, {
          id: visit.id, outcome: v.outcome, notes: v.notes, nextAction: v.nextAction ?? null,
          personReached: v.personName ? [v.personName, v.personRole].filter(Boolean).join(" — ") : null,
        });
      }
      await tx.auditLog.create({
        data: { actor, action: "visit_outcome_recorded", entity: "field_visit", entityId: String(visit.id), before: { status: "planned", clinic_status: visit.clinic.status }, after: { outcome: v.outcome, clinic_status: status } },
      });
    });
  } catch (e) {
    if (e instanceof UserError) return { error: e.message, fieldErrors: e.field ? { [e.field]: e.message } : undefined, values };
    log.error("record outcome failed", { visitId: v.visitId, err: String(e) });
    return { error: "Could not save the outcome. Nothing was changed.", values };
  }
  revalidatePath("/field");
  redirect(`/field/${v.visitId}?saved=1`);
}

export async function cancelVisitAction(form: FormData): Promise<void> {
  const me = await requireUser();
  if (isDemo()) return;
  const id = String(form.get("visitId") ?? "");
  if (!/^\d{1,18}$/.test(id)) return;
  const reason = String(form.get("reason") ?? "").trim().slice(0, 300);
  const res = await db().fieldVisit.updateMany({ where: { id: BigInt(id), status: "planned" }, data: { status: "cancelled", notes: reason } });
  if (res.count) await db().auditLog.create({ data: { actor: `user:${me.username}`, action: "visit_cancelled", entity: "field_visit", entityId: id, after: { reason } } });
  revalidatePath("/field");
  redirect("/field");
}

class UserError extends Error {
  constructor(message: string, readonly field?: string) {
    super(message);
  }
}
