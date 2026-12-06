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
import { ReviewForm } from "../outreach/forms";
import { CHANNELS, type OutreachChannel } from "@/lib/outreach";

type ReviewCtx = { campaign: { id: string; name: string; channel: string; purpose: string; targeting: { min_score?: number | null; cities?: string[] } }; audience: number;
  template?: { version: number; language: string; body: string; variables: string[] } };

function ReviewView({ ctx }: { ctx: ReviewCtx }) {
  const t = ctx.campaign.targeting ?? {};
  return (
    <div className="space-y-2 text-sm">
      <p><Link className="font-medium underline" href={`/outreach/${ctx.campaign.id}`}>{ctx.campaign.name}</Link> · {CHANNELS[ctx.campaign.channel as OutreachChannel] ?? ctx.campaign.channel}</p>
      <p>For: {ctx.campaign.purpose}{t.min_score != null ? ` · score ≥ ${t.min_score}` : ""}{t.cities?.length ? ` · ${t.cities.join(", ")}` : ""}</p>
      <p>Could reach <strong>{ctx.audience}</strong> contact(s) — only those with an active, evidenced permission on this channel.</p>
      {ctx.template && (
        <>
          <p className="font-medium">Template v{ctx.template.version} ({ctx.template.language === "ar" ? "Arabic" : "English"})</p>
          <p className="whitespace-pre-wrap rounded-md bg-muted p-3" dir="auto">{ctx.template.body}</p>
          {ctx.template.variables.includes("personal_line") && <p className="text-xs text-muted-foreground">{"{{personal_line}}"} is one sentence written by the local AI from cited research findings; you approve every draft before it can be sent.</p>}
        </>
      )}
    </div>
  );
}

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
                <h2 className="font-semibold">
                  {a.type === "opportunity" ? `Qualified opportunity · ${ctx.clinic?.name ?? a.subjectRef}`
                    : a.type === "campaign" ? `Campaign · ${(a.preparedContext as unknown as ReviewCtx).campaign?.name}`
                    : a.type === "template" ? `Message template · ${(a.preparedContext as unknown as ReviewCtx).campaign?.name}` : a.subjectRef}
                </h2>
                <span className="text-xs text-muted-foreground">Prepared {a.createdAt.toISOString().slice(0, 16).replace("T", " ")} UTC</span>
              </div>
              {a.type === "opportunity" && ctx.clinic && <ContextView ctx={ctx} />}
              {(a.type === "campaign" || a.type === "template") && <ReviewView ctx={a.preparedContext as unknown as ReviewCtx} />}
              <div className="mt-4 border-t pt-4">
                {isDemo() ? <p className="text-sm text-muted-foreground">Decisions are disabled in the online demo.</p>
                  : a.type === "opportunity" ? <DecisionForm approvalId={String(a.id)} recommended={(a.recommendedAction as Decision) ?? null} />
                  : <ReviewForm approvalId={String(a.id)} />}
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
                  <span>{oppId ? <Link className="underline" href={`/pipeline/${oppId}`}>{ctx.clinic?.name ?? a.subjectRef}</Link>
                    : `${a.type === "template" ? "Template" : a.type === "campaign" ? "Campaign" : a.type} · ${(a.preparedContext as unknown as ReviewCtx).campaign?.name ?? a.subjectRef}`}</span>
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
