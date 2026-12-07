"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";
import { analyticsSettingsSchema } from "@/lib/analytics";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { DEMO_MESSAGE, isDemo } from "@/lib/env";
import { log } from "@/lib/log";

export type AnalyticsState = { error?: string; fieldErrors?: Record<string, string>; ok?: string; values?: Record<string, string> };

function formValues(form: FormData): Record<string, string> {
  return Object.fromEntries([...form.entries()].filter(([k, v]) => typeof v === "string" && !k.startsWith("$")).map(([k, v]) => [k, String(v).trim().replace(/,/g, "").slice(0, 40)]));
}

/** Cost assumptions and monthly pilot targets (settings key "analytics"). */
export async function saveAnalyticsSettingsAction(_prev: AnalyticsState, form: FormData): Promise<AnalyticsState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const values = formValues(form);
  const p = analyticsSettingsSchema.safeParse(values);
  if (!p.success) {
    const fieldErrors: Record<string, string> = {};
    for (const i of p.error.issues) fieldErrors[String(i.path[0])] ??= i.message.startsWith("Too") || i.message.startsWith("Invalid") ? "Enter a number in range." : i.message;
    return { error: "Please fix the highlighted fields.", fieldErrors, values };
  }
  const before = await db().setting.findUnique({ where: { key: "analytics" } });
  await db().$transaction([
    db().setting.upsert({ where: { key: "analytics" }, create: { key: "analytics", value: p.data }, update: { value: p.data } }),
    db().auditLog.create({ data: { actor: `user:${me.username}`, action: "settings_changed", entity: "setting", entityId: "analytics", before: (before?.value ?? undefined) as never, after: p.data } }),
  ]);
  revalidatePath("/analytics");
  return { ok: "Saved. The numbers above now use these values.", values };
}

const endSchema = z.object({
  opportunityId: z.string().regex(/^\d{1,18}$/),
  endedOn: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Pick the date the retainer ended."),
  reason: z.string().trim().min(3, "Say briefly why it ended.").max(500),
});

/** A won client stops paying: record it (retention KPI). The clinic becomes "closed". */
export async function endRetainerAction(_prev: AnalyticsState, form: FormData): Promise<AnalyticsState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const values = Object.fromEntries([...form.entries()].filter(([, v]) => typeof v === "string").map(([k, v]) => [k, String(v).slice(0, 500)]));
  const p = endSchema.safeParse(values);
  if (!p.success) {
    const fieldErrors: Record<string, string> = {};
    for (const i of p.error.issues) fieldErrors[String(i.path[0])] ??= i.message;
    return { error: "Please fix the highlighted fields.", fieldErrors, values };
  }
  const endedAt = new Date(`${p.data.endedOn}T00:00:00Z`);
  if (endedAt.getTime() > Date.now()) return { error: "The end date can't be in the future.", fieldErrors: { endedOn: "Not in the future." }, values };
  try {
    const res = await db().$transaction(async (tx) => {
      const o = await tx.opportunity.findUnique({ where: { id: BigInt(p.data.opportunityId) } });
      if (!o || o.stage !== "won") return "Only a won deal has a retainer.";
      if (o.retainerEndedAt) return "This retainer is already marked as ended.";
      if (endedAt < o.createdAt) return "The end date is before the deal was opened.";
      await tx.opportunity.update({ where: { id: o.id }, data: { retainerEndedAt: endedAt, retainerEndReason: p.data.reason } });
      await tx.clinic.update({ where: { id: o.clinicId }, data: { status: "closed" } });
      await tx.auditLog.create({ data: { actor: `user:${me.username}`, action: "retainer_ended", entity: "opportunity", entityId: String(o.id), after: { ended_on: p.data.endedOn, reason: p.data.reason.slice(0, 300) } } });
      return null;
    });
    if (res) return { error: res, values };
  } catch (e) {
    log.error("end retainer failed", { id: p.data.opportunityId, err: String(e) });
    return { error: "Could not save. Nothing was changed.", values };
  }
  revalidatePath(`/pipeline/${p.data.opportunityId}`);
  revalidatePath("/analytics");
  return { ok: "Recorded. The client is now counted as ended in retention." };
}
