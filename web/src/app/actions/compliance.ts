"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";
import { audit } from "@/lib/audit";
import { requireUser } from "@/lib/auth/session";
import { valueHash, type Channel } from "@/lib/contact-values";
import { db } from "@/lib/db";

export type FormState = { error?: string; ok?: string };

const FLAG_KEYS = ["sending_enabled", "cloud_ai_for_public_data"] as const;

/** Founder-only switch. Turning a flag ON requires typing the exact confirmation phrase. */
export async function setFlagAction(_prev: FormState, form: FormData): Promise<FormState> {
  const me = await requireUser();
  const key = String(form.get("key"));
  const value = form.get("value") === "true";
  if (!FLAG_KEYS.includes(key as (typeof FLAG_KEYS)[number])) return { error: "Unknown flag." };
  if (value && String(form.get("confirm") ?? "").trim() !== `ENABLE ${key}`) {
    return { error: `To turn this on, type exactly: ENABLE ${key}` };
  }
  const before = await db().systemFlag.findUnique({ where: { key } });
  await db().systemFlag.update({ where: { key }, data: { value, updatedBy: `user:${me.username}` } });
  await audit({ actor: `user:${me.username}`, action: "system_flag_changed", entity: "system_flag", entityId: key, before: { value: before?.value ?? null }, after: { value } });
  revalidatePath("/compliance");
  return { ok: `${key} is now ${value ? "ON" : "OFF"}.` };
}

const suppressSchema = z.object({
  channel: z.enum(["email", "phone", "whatsapp", "instagram_dm", "linkedin"]),
  value: z.string().trim().min(3).max(200),
  reason: z.enum(["requested_no_contact", "not_interested", "bounced", "legal"]),
  source: z.string().trim().min(2).max(200),
});

/** Adds a do-not-contact entry. Only the hash is stored, so the value itself isn't kept. */
export async function addSuppressionAction(_prev: FormState, form: FormData): Promise<FormState> {
  const me = await requireUser();
  const p = suppressSchema.safeParse(Object.fromEntries(form));
  if (!p.success) return { error: "Fill in channel, value, reason and where the request came from." };
  const hash = valueHash(p.data.channel as Channel, p.data.value);
  const exists = await db().suppressionEntry.findFirst({ where: { valueHash: hash } });
  if (exists) return { ok: "Already on the suppression list." };
  const row = await db().suppressionEntry.create({
    data: { scope: "contact_point", valueHash: hash, reason: p.data.reason, source: p.data.source },
  });
  await audit({ actor: `user:${me.username}`, action: "suppression_added", entity: "suppression_list", entityId: row.id, after: { channel: p.data.channel, reason: p.data.reason } });
  revalidatePath("/compliance");
  return { ok: "Added. This contact will be blocked from all outreach and skipped by future imports." };
}
