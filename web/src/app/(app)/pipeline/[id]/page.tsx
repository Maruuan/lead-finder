import Link from "next/link";
import { notFound } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { requireUser } from "@/lib/auth/session";
import type { OpportunityContext } from "@/lib/approval-context";
import { db } from "@/lib/db";
import { isDemo } from "@/lib/env";
import { CHANNEL_LABEL, STAGE_LABEL, type Stage } from "@/lib/pipeline";
import { ContextView } from "../../approvals/context-view";
import { EndRetainerForm } from "../../analytics/forms";
import { DecisionForm, StageForm } from "../forms";

export default async function DealPage({ params }: { params: Promise<{ id: string }> }) {
  await requireUser();
  const { id } = await params;
  if (!/^\d{1,18}$/.test(id)) notFound();
  const o = await db().opportunity.findUnique({ where: { id: BigInt(id) }, include: { clinic: { select: { id: true, name: true } } } });
  if (!o) notFound();
  const [approvals, history] = await Promise.all([
    db().approval.findMany({ where: { subjectRef: `opportunity:${o.id}` }, orderBy: { createdAt: "desc" } }),
    db().auditLog.findMany({ where: { OR: [{ entity: "opportunity", entityId: String(o.id) }] }, orderBy: { at: "desc" }, take: 30 }),
  ]);
  const approvalIds = approvals.map((a) => String(a.id));
  const decisions = approvalIds.length ? await db().auditLog.findMany({ where: { entity: "approval", entityId: { in: approvalIds } }, orderBy: { at: "desc" } }) : [];
  const events = [...history, ...decisions].sort((a, b) => b.at.getTime() - a.at.getTime());
  const pending = approvals.find((a) => a.status === "pending");
  const ctx = (approvals[0]?.preparedContext ?? null) as unknown as OpportunityContext | null;

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <PageHeader title={o.clinic.name} description={`${CHANNEL_LABEL[o.sourceChannel]} lead · opened ${o.createdAt.toISOString().slice(0, 10)}`}>
        <Badge tone={o.stage === "won" ? "success" : o.stage === "lost" ? "danger" : "info"}>{STAGE_LABEL[o.stage as Stage]}</Badge>
      </PageHeader>

      {pending && !isDemo() && (
        <section className="rounded-lg border border-sky-300 bg-card p-4 dark:border-sky-800">
          <h2 className="mb-3 font-semibold">Waiting for your decision</h2>
          <DecisionForm approvalId={String(pending.id)} recommended={(pending.recommendedAction as never) ?? null} />
        </section>
      )}

      <section className="rounded-lg border bg-card p-4">
        <h2 className="mb-3 font-semibold">Deal</h2>
        {isDemo() ? <p className="text-sm text-muted-foreground">Editing is disabled in the online demo.</p> : (
          <StageForm opp={{
            id: String(o.id), stage: o.stage as Stage, valueEgp: o.valueEgp?.toString() ?? null, nextStep: o.nextStep,
            nextStepOn: o.nextStepOn?.toISOString().slice(0, 10) ?? null, lostReason: o.lostReason,
          }} />
        )}
        <p className="mt-3 text-sm"><Link className="underline" href={`/clinics/${o.clinic.id}`}>Open the clinic record</Link></p>
      </section>

      {o.stage === "won" && (
        <section className="rounded-lg border bg-card p-4" aria-labelledby="retainer">
          <h2 id="retainer" className="mb-1 font-semibold">Retainer</h2>
          {o.retainerEndedAt ? (
            <p className="text-sm">Ended on {o.retainerEndedAt.toISOString().slice(0, 10)} — {o.retainerEndReason}</p>
          ) : (
            <>
              <p className="mb-3 text-sm text-muted-foreground">Active client. If they stop, record it here so retention is measured correctly.</p>
              {!isDemo() && <EndRetainerForm opportunityId={String(o.id)} />}
            </>
          )}
        </section>
      )}

      {ctx?.clinic && (
        <section className="rounded-lg border bg-card p-4">
          <h2 className="mb-1 font-semibold">Prepared context</h2>
          <p className="mb-3 text-xs text-muted-foreground">Snapshot from {ctx.preparedAt.slice(0, 10)} — the clinic record has the latest data.</p>
          <ContextView ctx={ctx} />
        </section>
      )}

      <section className="rounded-lg border bg-card p-4">
        <h2 className="mb-2 font-semibold">History</h2>
        <ul className="space-y-1 text-sm">
          {events.map((e) => {
            const after = (e.after ?? {}) as Record<string, string | null>;
            const before = (e.before ?? {}) as Record<string, string | null>;
            const what = e.action === "opportunity_stage_changed" ? `Stage ${before.stage} → ${after.stage}${after.lost_reason ? ` (${after.lost_reason})` : ""}`
              : e.action === "approval_decided" ? `Decision: ${String(after.decision ?? "").replace("_", " ")}${after.note ? ` — ${after.note}` : ""}`
              : e.action === "retainer_ended" ? `Retainer ended${after.reason ? ` — ${after.reason}` : ""}`
              : e.action === "opportunity_opened" ? "Deal opened" : e.action === "opportunity_updated" ? "Details updated" : e.action;
            return <li key={String(e.id)}><span className="text-muted-foreground tabular-nums">{e.at.toISOString().slice(0, 16).replace("T", " ")}</span> · {what} <span className="text-xs text-muted-foreground">({e.actor})</span></li>;
          })}
        </ul>
      </section>
    </div>
  );
}
