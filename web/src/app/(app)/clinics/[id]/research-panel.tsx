import { Badge } from "@/components/ui/badge";

type Evidence = { id: string; kind: string; url: string | null; excerpt: string };
type Finding = { claim: string; evidence: string[] };
type Hypothesis = { statement: string; basis: string };
type Details = {
  evidence?: Evidence[];
  services?: string[];
  marketing?: { website_quality?: string; social_activity?: string; notes?: string };
  growth_signals?: { signal: string; evidence: string[] }[];
  pages_read?: number;
  https?: boolean | null;
  site_errors?: string[];
  ai_status?: string;
};
export type ResearchView = {
  version: number;
  findings: unknown;
  hypotheses: unknown;
  opportunitySummary: string | null;
  provider: string | null;
  model: string | null;
  promptVersion: string | null;
  details: unknown;
  createdAt: Date;
};
export type ScoreView = {
  commercial: number;
  marketingOpportunity: number;
  scaleGrowth: number;
  decisionMakerAccess: number;
  geography: number;
  total: number;
  band: string;
  rationale: unknown;
  computedAt: Date;
};

const DIMENSIONS = [
  ["commercial", "Commercial value", 25],
  ["marketing_opportunity", "Marketing opportunity", 25],
  ["scale_growth", "Scale & growth", 20],
  ["decision_maker_access", "Decision-maker access", 15],
  ["geography", "Geography", 15],
] as const;

function bandTone(band: string) {
  return band === "80+" ? "success" : band === "60-79" ? "info" : band === "40-59" ? "warning" : "neutral";
}

function EvidenceLinks({ ids, byId }: { ids: string[]; byId: Map<string, Evidence> }) {
  return (
    <span className="ms-1 inline-flex flex-wrap gap-1">
      {ids.map((id) => {
        const ev = byId.get(id);
        return ev?.url ? (
          <a key={id} href={ev.url} target="_blank" rel="noopener noreferrer" title={ev.excerpt}
            className="rounded bg-muted px-1 text-xs text-muted-foreground underline-offset-2 hover:underline">{id}</a>
        ) : <span key={id} className="rounded bg-muted px-1 text-xs text-muted-foreground">{id}</span>;
      })}
    </span>
  );
}

export function ScoreBreakdown({ score }: { score: ScoreView }) {
  const values: Record<string, number> = {
    commercial: score.commercial, marketing_opportunity: score.marketingOpportunity, scale_growth: score.scaleGrowth,
    decision_maker_access: score.decisionMakerAccess, geography: score.geography,
  };
  const rationale = (score.rationale ?? {}) as Record<string, string[]>;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-3xl font-semibold tabular-nums">{score.total}</span>
        <span className="text-sm text-muted-foreground">/ 100</span>
        <Badge tone={bandTone(score.band)}>{score.band}</Badge>
        <span className="text-sm">{rationale.recommendation?.[0]}</span>
      </div>
      <ul className="space-y-2 text-sm">
        {DIMENSIONS.map(([key, label, max]) => { const v = values[key] ?? 0; return (
          <li key={key}>
            <div className="flex items-center justify-between gap-2">
              <span>{label}</span>
              <span className="tabular-nums text-muted-foreground">{v} / {max}</span>
            </div>
            <div className="mt-1 h-1.5 rounded bg-muted" aria-hidden>
              <div className="h-1.5 rounded bg-primary" style={{ width: `${(100 * v) / max}%` }} />
            </div>
            {rationale[key]?.length ? <p className="mt-1 text-xs text-muted-foreground">{rationale[key].join(" · ")}</p> : null}
          </li>
        ); })}
      </ul>
      <p className="text-xs text-muted-foreground">Computed {score.computedAt.toISOString().slice(0, 16).replace("T", " ")} UTC from saved data.</p>
    </div>
  );
}

export function ResearchBrief({ rp }: { rp: ResearchView }) {
  const d = (rp.details ?? {}) as Details;
  const byId = new Map((d.evidence ?? []).map((e) => [e.id, e]));
  const findings = (rp.findings ?? []) as Finding[];
  const hypotheses = (rp.hypotheses ?? []) as Hypothesis[];
  const aiOk = d.ai_status === "ok";
  return (
    <div className="space-y-4 text-sm">
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <span>Version {rp.version} · {rp.createdAt.toISOString().slice(0, 10)}</span>
        <span>· {d.pages_read ?? 0} website page(s){d.https ? " · HTTPS" : ""}</span>
        {aiOk ? <Badge tone="success">AI: {rp.provider} {rp.model}</Badge>
          : <Badge tone="warning" title={d.ai_status}>AI not used — facts only</Badge>}
      </div>
      {!aiOk && d.ai_status && <p className="text-xs text-muted-foreground">{d.ai_status}</p>}
      {rp.opportunitySummary && <p>{rp.opportunitySummary}</p>}

      <div>
        <h3 className="font-medium">Findings <span className="font-normal text-muted-foreground">(each backed by evidence)</span></h3>
        {findings.length === 0 ? <p className="text-muted-foreground">None.</p> : (
          <ul className="mt-1 list-disc space-y-1 ps-5">
            {findings.map((f, i) => <li key={i}>{f.claim}<EvidenceLinks ids={f.evidence} byId={byId} /></li>)}
          </ul>
        )}
      </div>

      {hypotheses.length > 0 && (
        <div>
          <h3 className="font-medium">Hypotheses <Badge tone="warning">unverified</Badge></h3>
          <ul className="mt-1 list-disc space-y-1 ps-5 italic text-muted-foreground">
            {hypotheses.map((h, i) => <li key={i}>{h.statement} <span className="not-italic">— {h.basis}</span></li>)}
          </ul>
        </div>
      )}

      {(d.services?.length ?? 0) > 0 && (
        <div>
          <h3 className="font-medium">Services mentioned</h3>
          <p className="mt-1 flex flex-wrap gap-1">{d.services!.map((s) => <Badge key={s}>{s}</Badge>)}</p>
        </div>
      )}

      {(d.growth_signals?.length ?? 0) > 0 && (
        <div>
          <h3 className="font-medium">Growth signals</h3>
          <ul className="mt-1 list-disc space-y-1 ps-5">
            {d.growth_signals!.map((g, i) => <li key={i}>{g.signal}<EvidenceLinks ids={g.evidence} byId={byId} /></li>)}
          </ul>
        </div>
      )}

      {d.marketing && (
        <p className="text-muted-foreground">
          Website: {d.marketing.website_quality ?? "?"} · Social activity: {d.marketing.social_activity ?? "?"}
          {d.marketing.notes ? ` · ${d.marketing.notes}` : ""}
        </p>
      )}

      {(d.site_errors?.length ?? 0) > 0 && (
        <details className="text-xs text-muted-foreground">
          <summary>Website reading issues ({d.site_errors!.length})</summary>
          <ul className="mt-1 list-disc ps-5">{d.site_errors!.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </details>
      )}

      {byId.size > 0 && (
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground">Evidence ({byId.size})</summary>
          <ul className="mt-2 space-y-2">
            {[...byId.values()].map((e) => (
              <li key={e.id}>
                <span className="font-mono">{e.id}</span> · {e.kind}{" "}
                {e.url && <a className="underline" href={e.url} target="_blank" rel="noopener noreferrer">{e.url}</a>}
                <p className="text-muted-foreground">{e.excerpt}</p>
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="text-xs text-muted-foreground">Prompt v{rp.promptVersion ?? "?"}. Names found by research are saved as unverified people (class P).</p>
    </div>
  );
}
