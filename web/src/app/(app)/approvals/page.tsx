import Link from "next/link";
import { EmptyState, PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { requireUser } from "@/lib/auth/session";
import type { OpportunityContext } from "@/lib/approval-context";
import { db } from "@/lib/db";
import { isDemo } from "@/lib/env";
import { DECISIONS, type Decision } from "@/lib/pipeline";
import { DecisionForm } from "../pipeline/forms";
import { ContextView } from "./context-view";

const STATUS_TONE = { approved: "success", changes_requested: "warning", rejected: "danger", pending: "info" } as const;

export default async function ApprovalsPage() {
  await requireUser();
  const [pending, decided] = await Promise.all([
    db().approval.findMany({ where: { status: "pending" }, orderBy: { createdAt: "asc" }, take: 50 }),
    db().approval.findMany({ where: { status: { not: "pending" } }, orderBy: { decidedAt: "desc" }, take: 15 }),
  ]);
  return (
    <>
      <PageHeader title="Founder approvals" description={`${pending.length} waiting for you. The system prepares each decision; only you make it.`} />
      <section className="space-y-4" aria-label="Waiting for you">
        {pending.length === 0 && <EmptyState title="Nothing waiting">Positive field visits and (later) campaigns and templates arrive here.</EmptyState>}
        {pending.map((a) => {
          const ctx = a.preparedContext as unknown as OpportunityContext;
          return (
            <article key={String(a.id)} className="rounded-lg border bg-card p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-semibold">{a.type === "opportunity" ? "Qualified opportunity" : a.type} · {ctx.clinic?.name ?? a.subjectRef}</h2>
                <span className="text-xs text-muted-foreground">Prepared {a.createdAt.toISOString().slice(0, 16).replace("T", " ")} UTC</span>
              </div>
              {a.type === "opportunity" && ctx.clinic && <ContextView ctx={ctx} />}
              <div className="mt-4 border-t pt-4">
                {isDemo() ? <p className="text-sm text-muted-foreground">Decisions are disabled in the online demo.</p>
                  : <DecisionForm approvalId={String(a.id)} recommended={(a.recommendedAction as Decision) ?? null} />}
              </div>
            </article>
          );
        })}
      </section>

      <section className="mt-8">
        <h2 className="mb-2 font-semibold">Recently decided</h2>
        {decided.length === 0 ? <p className="text-sm text-muted-foreground">No decisions yet.</p> : (
          <ul className="divide-y rounded-lg border text-sm">
            {decided.map((a) => {
              const ctx = a.preparedContext as unknown as OpportunityContext;
              const oppId = /^opportunity:(\d+)$/.exec(a.subjectRef)?.[1];
              return (
                <li key={String(a.id)} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                  <span>{oppId ? <Link className="underline" href={`/pipeline/${oppId}`}>{ctx.clinic?.name ?? a.subjectRef}</Link> : a.subjectRef}</span>
                  <span className="flex items-center gap-2 text-muted-foreground">
                    {a.note && DECISIONS[a.note as Decision] === undefined ? a.note.slice(0, 80) : ""}
                    <Badge tone={STATUS_TONE[a.status]}>{a.status.replace("_", " ")}</Badge>
                    {a.decidedAt?.toISOString().slice(0, 10)}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </>
  );
}
