import "server-only";
import type { Prisma } from "@/generated/prisma/client";
import { suggestNextStep } from "@/lib/pipeline";

type Tx = Prisma.TransactionClient;

/**
 * Everything the founder needs to decide, frozen when the approval is created:
 * clinic profile, score, verified people and how they were verified, permission history, research and the visit.
 * Contains personal data (class P); it never leaves the app and is never sent to a cloud AI.
 */
export async function buildOpportunityContext(tx: Tx, clinicId: bigint, visit?: { id: bigint; outcome: string | null; notes: string; personReached: string | null; nextAction: string | null }) {
  const c = await tx.clinic.findUniqueOrThrow({
    where: { id: clinicId },
    include: {
      branches: { select: { area: true, city: true } },
      contacts: { orderBy: { id: "asc" }, take: 10 },
      contactPoints: { include: { permissions: { orderBy: { obtainedAt: "desc" } } } },
      research: { orderBy: { version: "desc" }, take: 1 },
      scores: { orderBy: { computedAt: "desc" }, take: 1 },
      interactions: { orderBy: { occurredAt: "desc" }, take: 5 },
    },
  });
  const permissions = c.contactPoints.flatMap((p) =>
    p.permissions.map((x) => ({
      channel: x.channel, value: p.value, method: x.method, status: x.status, purpose: x.purpose,
      obtainedAt: x.obtainedAt.toISOString(), evidence: x.evidenceText.slice(0, 300), recordedBy: x.recordedBy,
    })),
  );
  const sc = c.scores[0];
  const rp = c.research[0];
  const facts = { outcome: visit?.outcome ?? null, permissions, verifiedPeople: c.contacts.filter((x) => x.roleVerified).length, score: sc?.total ?? null };
  const suggestion = suggestNextStep(facts);
  return {
    clinic: {
      id: String(c.id), name: c.name, specialties: c.specialties, website: c.website, status: c.status,
      locations: [...new Set(c.branches.map((b) => [b.area, b.city].filter(Boolean).join(", ")))].filter(Boolean),
    },
    score: sc ? { total: sc.total, band: sc.band, recommendation: ((sc.rationale as Record<string, string[]>)?.recommendation ?? [""])[0] } : null,
    people: c.contacts.map((p) => ({ name: p.fullName, role: p.role, verified: p.roleVerified, how: p.verificationMethod })),
    permissions,
    research: rp ? { version: rp.version, summary: rp.opportunitySummary, findings: ((rp.findings ?? []) as { claim: string }[]).slice(0, 5).map((f) => f.claim) } : null,
    visit: visit ? { id: String(visit.id), outcome: visit.outcome, personReached: visit.personReached, nextAction: visit.nextAction, notes: visit.notes.slice(0, 1000) } : null,
    history: c.interactions.map((i) => ({ date: i.occurredAt.toISOString().slice(0, 10), channel: i.channel, summary: i.summary.slice(0, 200) })),
    suggestion,
    preparedAt: new Date().toISOString(),
  };
}
export type OpportunityContext = Awaited<ReturnType<typeof buildOpportunityContext>>;

/** Opens a deal (if the clinic has no open one) and queues it for the founder. Idempotent per clinic. */
export async function openOpportunityForReview(
  tx: Tx, clinicId: bigint, channel: "remote" | "field" | "inbound", actor: string,
  visit?: { id: bigint; outcome: string | null; notes: string; personReached: string | null; nextAction: string | null },
): Promise<{ opportunityId: bigint; approvalId: bigint | null; created: boolean }> {
  let opp = await tx.opportunity.findFirst({ where: { clinicId, stage: { notIn: ["won", "lost"] } } });
  const created = !opp;
  opp ??= await tx.opportunity.create({ data: { clinicId, sourceChannel: channel, stage: "qualified" } });
  if (created) await tx.auditLog.create({ data: { actor, action: "opportunity_opened", entity: "opportunity", entityId: String(opp.id), after: { clinic: String(clinicId), channel } } });
  const subjectRef = `opportunity:${opp.id}`;
  const pending = await tx.approval.findFirst({ where: { subjectRef, status: "pending" } });
  if (pending) return { opportunityId: opp.id, approvalId: pending.id, created };
  const ctx = await buildOpportunityContext(tx, clinicId, visit);
  const a = await tx.approval.create({
    data: { type: "opportunity", subjectRef, preparedContext: ctx as unknown as Prisma.InputJsonValue, recommendedAction: ctx.suggestion.decision },
  });
  return { opportunityId: opp.id, approvalId: a.id, created };
}
