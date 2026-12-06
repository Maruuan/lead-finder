import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import type { OpportunityContext } from "@/lib/approval-context";
import { DECISIONS, type Decision } from "@/lib/pipeline";
import { OUTCOMES, type Outcome } from "@/lib/visit-outcome";

/** Read-only view of the prepared, frozen context of a founder-desk item. */
export function ContextView({ ctx }: { ctx: OpportunityContext }) {
  const s = ctx.suggestion;
  return (
    <div className="grid gap-4 text-sm md:grid-cols-2">
      <div className="space-y-2">
        <p>
          <Link className="font-medium underline" href={`/clinics/${ctx.clinic.id}`}>{ctx.clinic.name}</Link>{" "}
          <span className="text-muted-foreground">{[ctx.clinic.specialties.join(", "), ctx.clinic.locations.join(" · ")].filter(Boolean).join(" — ")}</span>
        </p>
        {ctx.score && <p>Score <strong>{ctx.score.total}</strong>/100 ({ctx.score.band}) — {ctx.score.recommendation}</p>}
        {ctx.visit && (
          <p>
            Visit: <strong>{OUTCOMES[ctx.visit.outcome as Outcome] ?? ctx.visit.outcome}</strong>
            {ctx.visit.personReached ? ` with ${ctx.visit.personReached}` : ""}
            {ctx.visit.notes ? <span className="block text-muted-foreground">“{ctx.visit.notes}”</span> : null}
          </p>
        )}
        {ctx.research?.summary && <p className="text-muted-foreground">{ctx.research.summary}</p>}
        {(ctx.research?.findings.length ?? 0) > 0 && <ul className="list-disc ps-5">{ctx.research!.findings.map((f, i) => <li key={i}>{f}</li>)}</ul>}
      </div>
      <div className="space-y-2">
        <div>
          <p className="font-medium">People</p>
          {ctx.people.length === 0 ? <p className="text-muted-foreground">None recorded.</p> : (
            <ul>{ctx.people.map((p, i) => (
              <li key={i}>{p.name ?? "Unnamed"} — {p.role ?? "role unknown"}{" "}
                <Badge tone={p.verified ? "success" : "warning"}>{p.verified ? `verified (${p.how?.replace("_", " ") ?? "?"})` : "unverified"}</Badge>
              </li>
            ))}</ul>
          )}
        </div>
        <div>
          <p className="font-medium">Permissions</p>
          {ctx.permissions.length === 0 ? <p className="text-muted-foreground">No permission on file — nothing can be sent to this clinic.</p> : (
            <ul className="space-y-1">{ctx.permissions.map((p, i) => (
              <li key={i}>
                <Badge tone={p.status === "active" ? "success" : "neutral"}>{p.status}</Badge> {p.channel} {p.value} · {p.method.replace("_", " ")} · {p.obtainedAt.slice(0, 10)}
                <span className="block text-xs text-muted-foreground">For: {p.purpose}. Evidence: “{p.evidence}”</span>
              </li>
            ))}</ul>
          )}
        </div>
        <p className="rounded-md bg-muted p-2"><span className="font-medium">Suggested: {DECISIONS[s.decision as Decision]?.label ?? s.decision}.</span> {s.why}</p>
      </div>
    </div>
  );
}
