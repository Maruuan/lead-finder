"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import type { Prisma } from "@/generated/prisma/client";
import { openOpportunityForReview } from "@/lib/approval-context";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { DEMO_MESSAGE, isDemo } from "@/lib/env";
import { log } from "@/lib/log";
import { campaignSchema, REPLY_LABELS, replyEffects, templateSchema, templateVariables, type ReplyLabel } from "@/lib/outreach";
import { enqueueJob } from "@/lib/worker";

export type OutState = { error?: string; fieldErrors?: Record<string, string>; ok?: string; values?: Record<string, string> };

const idRe = /^\d{1,18}$/;
function formValues(form: FormData): Record<string, string> {
  return Object.fromEntries([...form.entries()].filter(([k, v]) => typeof v === "string" && !k.startsWith("$")).map(([k, v]) => [k, String(v).slice(0, 4000)]));
}
function fieldErrors(err: { issues: { path: PropertyKey[]; message: string }[] }) {
  const out: Record<string, string> = {};
  for (const i of err.issues) out[String(i.path[0])] ??= i.message;
  return out;
}
async function startJob(type: string, params: Record<string, unknown>): Promise<string> {
  const job = await db().job.create({ data: { type, stage: "Queued", params: params as Prisma.InputJsonValue } });
  try {
    await enqueueJob(job.id);
  } catch (e) {
    log.error("enqueue failed", { jobId: job.id, err: String(e) });
    await db().job.update({ where: { id: job.id }, data: { status: "failed", error: "Could not reach the worker.", finishedAt: new Date() } });
  }
  return job.id;
}

/** Audience = contact points on the channel with an active, unexpired permission (the only people drafts can go to). */
async function audienceCount(channel: string): Promise<number> {
  const now = new Date();
  return db().contactPoint.count({
    where: { channel: channel as never, permissions: { some: { channel: channel as never, status: "active", withdrawnAt: null, OR: [{ retainUntil: null }, { retainUntil: { gt: now } }] } } },
  });
}

export async function createCampaignAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const values = formValues(form);
  const p = campaignSchema.safeParse(values);
  if (!p.success) return { error: "Please fix the highlighted fields.", fieldErrors: fieldErrors(p.error), values };
  const c = await db().campaign.create({
    data: { name: p.data.name, channel: p.data.channel, purpose: p.data.purpose, targetingRules: { min_score: p.data.minScore ?? null, cities: p.data.cities } },
  });
  await db().auditLog.create({ data: { actor: `user:${me.username}`, action: "campaign_created", entity: "campaign", entityId: String(c.id), after: { name: c.name, channel: c.channel } } });
  redirect(`/outreach/${c.id}`);
}

/** Editing a template always creates a NEW draft version; approved versions never change (also enforced by a DB trigger). */
export async function saveTemplateAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const values = formValues(form);
  const p = templateSchema.safeParse(values);
  if (!p.success) return { error: "Please fix the highlighted fields.", fieldErrors: fieldErrors(p.error), values };
  const campaignId = BigInt(p.data.campaignId);
  const camp = await db().campaign.findUnique({ where: { id: campaignId } });
  if (!camp || camp.status === "archived") return { error: "Campaign not found or archived.", values };
  const t = await db().$transaction(async (tx) => {
    const max = await tx.campaignTemplate.aggregate({ where: { campaignId }, _max: { version: true } });
    // Older unsubmitted drafts in the same language are superseded by this one.
    await tx.campaignTemplate.deleteMany({ where: { campaignId, language: p.data.language, status: "draft", messages: { none: {} } } });
    const row = await tx.campaignTemplate.create({
      data: { campaignId, version: (max._max.version ?? 0) + 1, language: p.data.language, body: p.data.body, variables: templateVariables(p.data.body) },
    });
    await tx.auditLog.create({ data: { actor: `user:${me.username}`, action: "template_version_created", entity: "campaign_template", entityId: String(row.id), after: { campaign: String(campaignId), version: row.version, language: row.language } } });
    return row;
  });
  revalidatePath(`/outreach/${campaignId}`);
  return { ok: `Saved as version ${t.version} (draft). Submit it for approval when ready.` };
}

/** Sends the campaign (if not yet approved) and its draft template versions to the founder desk. */
export async function submitForApprovalAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const id = String(form.get("campaignId") ?? "");
  if (!idRe.test(id)) return { error: "Unknown campaign." };
  const campaignId = BigInt(id);
  const camp = await db().campaign.findUnique({ where: { id: campaignId }, include: { templates: { orderBy: { version: "desc" } } } });
  if (!camp) return { error: "Unknown campaign." };
  const drafts = camp.templates.filter((t) => t.status === "draft");
  const hasApprovedTpl = camp.templates.some((t) => t.status === "approved");
  if (!drafts.length && camp.status === "approved") return { error: "Nothing new to submit." };
  if (!drafts.length && !hasApprovedTpl) return { error: "Write a message template first." };
  const audience = await audienceCount(camp.channel);
  const actor = `user:${me.username}`;
  await db().$transaction(async (tx) => {
    const ctx = { campaign: { id, name: camp.name, channel: camp.channel, purpose: camp.purpose, targeting: camp.targetingRules }, audience };
    if (camp.status === "draft" || camp.status === "paused") {
      await tx.campaign.update({ where: { id: campaignId }, data: { status: "pending_approval" } });
      const exists = await tx.approval.findFirst({ where: { subjectRef: `campaign:${id}`, status: "pending" } });
      if (!exists) await tx.approval.create({ data: { type: "campaign", subjectRef: `campaign:${id}`, preparedContext: ctx as Prisma.InputJsonValue, recommendedAction: "review" } });
    }
    for (const t of drafts) {
      await tx.campaignTemplate.update({ where: { id: t.id }, data: { status: "pending_approval" } });
      await tx.approval.create({
        data: { type: "template", subjectRef: `template:${t.id}`, recommendedAction: "review",
          preparedContext: { ...ctx, template: { id: String(t.id), version: t.version, language: t.language, body: t.body, variables: t.variables } } as Prisma.InputJsonValue },
      });
    }
    await tx.auditLog.create({ data: { actor, action: "submitted_for_approval", entity: "campaign", entityId: id, after: { templates: drafts.map((t) => t.version) } } });
  });
  revalidatePath(`/outreach/${id}`);
  revalidatePath("/approvals");
  return { ok: "Sent to Founder approvals." };
}

const reviewSchema = z.object({
  approvalId: z.string().regex(idRe),
  decision: z.enum(["approve", "changes", "reject"]),
  note: z.string().trim().max(1000).default(""),
});

/** Founder decision on a campaign or a template version. */
export async function decideReviewAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const values = formValues(form);
  const p = reviewSchema.safeParse(values);
  if (!p.success) return { error: "Choose a decision.", values };
  const { approvalId, decision, note } = p.data;
  if (decision !== "approve" && note.length < 3) return { error: "Say what should change (or why it is rejected).", fieldErrors: { note: "Required" }, values };
  const actor = `user:${me.username}`;
  const now = new Date();
  try {
    await db().$transaction(async (tx) => {
      const a = await tx.approval.findUnique({ where: { id: BigInt(approvalId) } });
      if (!a || (a.type !== "campaign" && a.type !== "template")) throw new Error("not a campaign/template approval");
      const status = decision === "approve" ? "approved" : decision === "changes" ? "changes_requested" : "rejected";
      const claimed = await tx.approval.updateMany({ where: { id: a.id, status: "pending" }, data: { status, decidedBy: actor, decidedAt: now, note: note || null } });
      if (claimed.count !== 1) throw new Error("already decided");
      const subj = BigInt(a.subjectRef.split(":")[1]!);
      if (a.type === "campaign") {
        await tx.campaign.update({
          where: { id: subj },
          data: decision === "approve" ? { status: "approved", approvedBy: actor, approvedAt: now } : { status: decision === "changes" ? "draft" : "archived" },
        });
      } else {
        const t = await tx.campaignTemplate.findUniqueOrThrow({ where: { id: subj } });
        if (decision === "approve") {
          // One live version per campaign and language: the previous approved one is retired.
          await tx.campaignTemplate.updateMany({ where: { campaignId: t.campaignId, language: t.language, status: "approved", id: { not: t.id } }, data: { status: "retired" } });
          await tx.campaignTemplate.update({ where: { id: t.id }, data: { status: "approved", approvedBy: actor, approvedAt: now } });
        } else if (decision === "changes") {
          await tx.campaignTemplate.update({ where: { id: t.id }, data: { status: "draft" } });
        } else {
          await tx.campaignTemplate.update({ where: { id: t.id }, data: { status: "retired", approvedBy: actor, approvedAt: now } });
        }
      }
      await tx.auditLog.create({ data: { actor, action: "approval_decided", entity: "approval", entityId: String(a.id), before: { status: "pending" }, after: { decision, subject: a.subjectRef, note: note.slice(0, 300) } } });
    });
  } catch (e) {
    log.error("review decision failed", { approvalId, err: String(e) });
    return { error: "Could not save — it may already have been decided. Reload the page.", values };
  }
  revalidatePath("/approvals");
  revalidatePath("/outreach");
  return { ok: "Saved." };
}

export async function setCampaignPausedAction(form: FormData): Promise<void> {
  const me = await requireUser();
  if (isDemo()) return;
  const id = String(form.get("campaignId") ?? "");
  const pause = form.get("pause") === "true";
  if (!idRe.test(id)) return;
  const res = await db().campaign.updateMany({ where: { id: BigInt(id), status: pause ? "approved" : "paused" }, data: { status: pause ? "paused" : "draft" } });
  if (res.count) await db().auditLog.create({ data: { actor: `user:${me.username}`, action: pause ? "campaign_paused" : "campaign_unpaused", entity: "campaign", entityId: id } });
  revalidatePath(`/outreach/${id}`);
}

export async function draftMessagesAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const id = String(form.get("campaignId") ?? "");
  if (!idRe.test(id)) return { error: "Unknown campaign." };
  const camp = await db().campaign.findUnique({ where: { id: BigInt(id) }, include: { templates: { where: { status: "approved" } } } });
  if (!camp || camp.status !== "approved") return { error: "The campaign must be approved first." };
  if (!camp.templates.length) return { error: "Approve a template version first." };
  redirect(`/jobs/${await startJob("draft_outreach", { campaign_id: Number(id), sender_name: "Menes Lab", requested_by: me.username })}`);
}

const editSchema = z.object({ messageId: z.string().regex(idRe), body: z.string().trim().min(10).max(2000) });

export async function editDraftAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const p = editSchema.safeParse(formValues(form));
  if (!p.success) return { error: "The message must be 10–2,000 characters." };
  const res = await db().outreachMessage.updateMany({
    where: { id: BigInt(p.data.messageId), state: { in: ["drafted", "approved", "eligible", "blocked"] } },
    data: { draftBody: p.data.body, state: "drafted", approvedBy: null, gateReasons: [], gateCheckedAt: null },
  });
  if (!res.count) return { error: "This message can no longer be edited." };
  await db().auditLog.create({ data: { actor: `user:${me.username}`, action: "outreach_draft_edited", entity: "outreach_message", entityId: p.data.messageId } });
  revalidatePath("/outreach");
  return { ok: "Saved. It needs approval again." };
}

function selectedIds(form: FormData): bigint[] {
  return form.getAll("messageId").map(String).filter((x) => idRe.test(x)).slice(0, 500).map((x) => BigInt(x));
}

export async function approveMessagesAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const ids = selectedIds(form);
  if (!ids.length) return { error: "Select at least one draft." };
  const res = await db().outreachMessage.updateMany({ where: { id: { in: ids }, state: "drafted" }, data: { state: "approved", approvedBy: `user:${me.username}` } });
  await db().auditLog.create({ data: { actor: `user:${me.username}`, action: "outreach_approved", entity: "outreach_message", entityId: ids.map(String).join(",").slice(0, 200), after: { count: res.count } } });
  revalidatePath("/outreach");
  return { ok: `${res.count} draft(s) approved.` };
}

export async function gateAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const ids = selectedIds(form);
  const mode = form.get("mode") === "send_manual" ? "send_manual" : "check";
  if (!ids.length) return { error: "Select at least one approved message." };
  if (mode === "send_manual" && form.get("confirmManual") !== "yes")
    return { error: "Tick the box to confirm you sent these messages yourself, exactly as written." };
  redirect(`/jobs/${await startJob("outreach_gate", { mode, message_ids: ids.map(Number), actor: `user:${me.username}` })}`);
}

const replySchema = z.object({ messageId: z.string().regex(idRe), text: z.string().trim().min(1).max(4000) });
const CHANNEL_TO_INTERACTION: Record<string, "email" | "whatsapp" | "call" | "inbound"> = { email: "email", whatsapp: "whatsapp", phone: "call" };

/** Log a reply (pasted or summarised). The local AI suggests a class; nothing happens until a person confirms. */
export async function logReplyAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const p = replySchema.safeParse(formValues(form));
  if (!p.success) return { error: "Paste or summarise the reply." };
  const m = await db().outreachMessage.findUnique({ where: { id: BigInt(p.data.messageId) }, include: { contactPoint: true, campaign: { select: { channel: true } } } });
  if (!m) return { error: "Message not found." };
  const it = await db().interaction.create({
    data: { clinicId: m.clinicId, contactId: m.contactPoint?.contactId ?? null, channel: CHANNEL_TO_INTERACTION[m.campaign.channel] ?? "inbound", direction: "in", summary: p.data.text, outreachMessageId: m.id },
  });
  await db().auditLog.create({ data: { actor: `user:${me.username}`, action: "reply_logged", entity: "interaction", entityId: String(it.id), after: { message: String(m.id) } } });
  await startJob("classify_reply", { interaction_id: Number(it.id) });
  revalidatePath("/outreach");
  return { ok: "Reply logged. The local AI will suggest a classification — confirm it below." };
}

const confirmSchema = z.object({ interactionId: z.string().regex(idRe), label: z.enum(Object.keys(REPLY_LABELS) as [ReplyLabel, ...ReplyLabel[]]) });

export async function confirmReplyAction(_prev: OutState, form: FormData): Promise<OutState> {
  const me = await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const p = confirmSchema.safeParse(formValues(form));
  if (!p.success) return { error: "Choose a classification." };
  const actor = `user:${me.username}`;
  const fx = replyEffects(p.data.label);
  try {
    await db().$transaction(async (tx) => {
      const it = await tx.interaction.findUnique({ where: { id: BigInt(p.data.interactionId) }, include: { outreachMessage: { include: { contactPoint: true } } } });
      if (!it) throw new Error("reply not found");
      if (it.classification) throw new Error("already classified");
      await tx.interaction.update({ where: { id: it.id }, data: { classification: p.data.label, classifiedBy: it.aiSuggestion === p.data.label ? "ai+user" : "user" } });
      const m = it.outreachMessage;
      if (m) await tx.outreachMessage.update({ where: { id: m.id }, data: { state: fx.messageState } });
      if (fx.suppress && m?.contactPoint) {
        const cp = m.contactPoint;
        if (!(await tx.suppressionEntry.findFirst({ where: { valueHash: cp.valueHash } })))
          await tx.suppressionEntry.create({ data: { scope: "contact_point", valueHash: cp.valueHash, reason: "requested_no_contact", source: `reply #${it.id}` } });
        const w = await tx.permission.updateMany({ where: { contactPointId: cp.id, status: "active" }, data: { status: "withdrawn", withdrawnAt: new Date() } });
        await tx.auditLog.create({ data: { actor, action: "suppression_added", entity: "contact_point", entityId: String(cp.id), after: { reason: "unsubscribe reply", permissions_withdrawn: w.count } } });
      }
      if (fx.openDeal) await openOpportunityForReview(tx, it.clinicId, "remote", actor);
      await tx.auditLog.create({ data: { actor, action: "reply_classified", entity: "interaction", entityId: String(it.id), after: { label: p.data.label, ai_suggestion: it.aiSuggestion } } });
    });
  } catch (e) {
    log.error("confirm reply failed", { id: p.data.interactionId, err: String(e) });
    return { error: "Could not save — it may already be classified." };
  }
  revalidatePath("/outreach");
  revalidatePath("/approvals");
  return { ok: fx.suppress ? "Saved. This contact is now on the do-not-contact list." : fx.openDeal ? "Saved. Sent to Founder approvals." : "Saved." };
}
