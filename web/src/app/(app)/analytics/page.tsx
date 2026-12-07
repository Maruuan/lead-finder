import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { egp, PERIODS, pctText, periodRange, scaledTarget, type DealFunnel, type Rate } from "@/lib/analytics";
import { earliestRecord, loadAnalytics, loadAnalyticsSettings } from "@/lib/analytics-queries";
import { requireUser } from "@/lib/auth/session";
import { isDemo } from "@/lib/env";
import { AnalyticsSettingsForm } from "./forms";

export const dynamic = "force-dynamic";

function Kpi({ label, value, detail, def, few }: { label: string; value: string; detail?: string; def: string; few?: boolean }) {
  return (
    <div className="flex flex-col gap-1 rounded-lg border bg-card p-4" data-kpi={label}>
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="text-2xl font-semibold tabular-nums">{value}</p>
      {detail && <p className="text-xs tabular-nums text-muted-foreground">{detail}</p>}
      {few && <Badge tone="warning" className="w-fit">Too few to judge</Badge>}
      <p className="mt-auto pt-2 text-xs text-muted-foreground">{def}</p>
    </div>
  );
}
const rateKpi = (label: string, r: Rate, def: string, unit = "") => (
  <Kpi label={label} value={pctText(r)} detail={r.d ? `${r.n} of ${r.d}${unit}` : "No data in this period"} def={def} few={r.d > 0 && r.fewData} />
);

function Target({ label, actual, target, range }: { label: string; actual: number; target: number; range?: [number, number] }) {
  const goal = range ? range[0] : target;
  const pct = goal > 0 ? Math.min(100, Math.round((actual / goal) * 100)) : 0;
  return (
    <div className="flex flex-col gap-1.5" data-target={label}>
      <div className="flex justify-between gap-3 text-sm">
        <span>{label}</span>
        <span className="tabular-nums text-muted-foreground"><strong className="text-foreground">{actual}</strong> / {range ? `${range[0]}–${range[1]}` : target}</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-muted" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={goal} aria-valuenow={Math.min(actual, goal)}>
        <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

type Col = { top: [string, number]; reached: [string, number]; permission: [string, number]; f: DealFunnel; won: number };
function FunnelTable({ cols }: { cols: Record<"Field" | "Remote" | "Inbound", Col> }) {
  const names = Object.keys(cols) as (keyof typeof cols)[];
  const row = (label: string, cell: (c: Col) => React.ReactNode) => (
    <tr>
      <th scope="row" className="px-4 py-2 text-left font-normal text-muted-foreground">{label}</th>
      {names.map((k) => <td key={k} className="px-4 py-2 text-right tabular-nums">{cell(cols[k])}</td>)}
    </tr>
  );
  const pair = ([l, v]: [string, number]) => (l ? <span><span className="text-xs text-muted-foreground">{l}</span> {v}</span> : "—");
  const r = (x: Rate) => (x.d ? `${x.n} (${pctText(x)})` : "—");
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full text-sm">
        <thead className="bg-muted/50 text-muted-foreground">
          <tr><th scope="col" className="px-4 py-2 text-left font-medium">Step</th>{names.map((k) => <th key={k} scope="col" className="px-4 py-2 text-right font-medium">{k}</th>)}</tr>
        </thead>
        <tbody className="divide-y">
          {row("First contact", (c) => pair(c.top))}
          {row("Reached the right person", (c) => pair(c.reached))}
          {row("Permission / positive reply", (c) => pair(c.permission))}
          {row("Deals opened", (c) => c.f.opened)}
          {row("… reached a meeting", (c) => r(c.f.meeting))}
          {row("… reached a proposal", (c) => r(c.f.proposal))}
          {row("… won / lost / open", (c) => `${c.f.won} / ${c.f.lost} / ${c.f.open}`)}
          {row("Close rate (won ÷ decided)", (c) => r(c.f.closeRate))}
          {row("Clients won in period", (c) => c.won)}
        </tbody>
      </table>
    </div>
  );
}

export default async function AnalyticsPage({ searchParams }: { searchParams: Promise<{ period?: string }> }) {
  await requireUser();
  const { period } = await searchParams;
  const now = new Date();
  const [s, earliest] = await Promise.all([loadAnalyticsSettings(), earliestRecord()]);
  const r = periodRange(period ?? "month", now, earliest);
  const a = await loadAnalytics(r, s, now);
  const t = (perMonth: number) => scaledTarget(perMonth, r.months);
  const pl = (k: number, w: string) => `${k} ${w}${k === 1 ? "" : "s"}`;
  const fewNote = "Rates on fewer than 10 cases are shown but marked — don't act on them yet.";

  return (
    <>
      <PageHeader title="Analytics" description="Business outcomes, with field and remote reported separately. Messages sent and numbers collected are activity, not goals.">
        <nav aria-label="Period" className="flex flex-wrap gap-1">
          {(Object.keys(PERIODS) as (keyof typeof PERIODS)[]).map((k) => (
            <Link key={k} href={`/analytics?period=${k}`} aria-current={r.key === k ? "page" : undefined}
              className={`rounded-md border px-3 py-1.5 text-sm ${r.key === k ? "border-primary bg-accent font-medium" : "text-muted-foreground hover:bg-accent"}`}>{PERIODS[k]}</Link>
          ))}
        </nav>
      </PageHeader>
      <p className="-mt-3 mb-6 text-xs text-muted-foreground">
        {r.from.toISOString().slice(0, 10)} to {new Date(r.to.getTime() - 1).toISOString().slice(0, 10)}. Deal conversion follows the deals opened in this period up to today. {fewNote}
      </p>

      <section aria-labelledby="targets" className="mb-8 rounded-lg border bg-card p-4">
        <h2 id="targets" className="mb-1 font-semibold">Pilot targets</h2>
        <p className="mb-4 text-xs text-muted-foreground">{r.months === 1 ? "Monthly targets from your plan." : `Monthly targets × ${Math.round(r.months * 10) / 10} months.`} Signed clients is a target, not a forecast.</p>
        <div className="grid gap-4 md:grid-cols-2">
          <Target label="Clinics researched" actual={a.research.researched} target={t(s.target_researched)} />
          <Target label={`High-priority clinics (score ${s.high_priority_min_score}+)`} actual={a.research.highPriority} target={0} range={[t(s.target_high_priority_min), t(s.target_high_priority_max)]} />
          <Target label="Field visits done" actual={a.field.visits} target={t(s.target_visits)} />
          <Target label="Signed clients" actual={a.all.wonInPeriod} target={t(s.target_clients)} />
        </div>
      </section>

      <section aria-labelledby="kpi-research" className="mb-8">
        <h2 id="kpi-research" className="mb-3 text-lg font-semibold">Research</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Kpi label="Cost per researched clinic" value={egp(a.research.costPerClinic)} detail={a.research.researched ? `${pl(a.research.researched, "clinic")} researched` : "No research in this period"}
            def="Tool spend of import, research and scoring jobs ÷ clinics researched. Local AI costs $0." />
          {rateKpi("Decision-maker identification rate", a.research.dmRate, "Researched clinics where a decision-maker was named (with evidence) or a role is on file.", " clinics")}
          {rateKpi("Verified contact rate", a.research.verifiedRate, "Researched clinics with a contact confirmed in person (a verified number/email or a verified role).", " clinics")}
        </div>
      </section>

      <section aria-labelledby="kpi-field" className="mb-8">
        <h2 id="kpi-field" className="mb-3 text-lg font-semibold">Field</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Kpi label="Cost per field visit" value={a.field.costPerVisit == null ? "Not set" : egp(a.field.costPerVisit)}
            detail={a.field.visits ? `${pl(a.field.visits, "visit")} over ${pl(a.field.fieldDays, "field day")}` : "No visits in this period"}
            def={a.costs.fieldCostKnown ? "(Visits × cost per visit + field days × cost per day + route-planning spend) ÷ visits." : "Enter your field costs under Cost assumptions below."} />
          {rateKpi("Decision-maker access rate", a.field.accessRate, "Visits where you met the decision-maker, were referred to marketing, or got permission.", " visits")}
          {rateKpi("Permission acquisition rate", a.field.permissionRate, "Visits that ended with an evidenced permission to follow up.", " visits")}
        </div>
      </section>

      <section aria-labelledby="kpi-sales" className="mb-8">
        <h2 id="kpi-sales" className="mb-3 text-lg font-semibold">Sales (all channels)</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {rateKpi("Meeting conversion", a.all.funnel.meeting, "Deals opened in the period that reached a meeting (or any later stage).", " deals")}
          {rateKpi("Proposal conversion", a.all.funnel.proposal, "Of those that reached a meeting, how many reached a proposal.", " meetings")}
          {rateKpi("Close rate", a.all.funnel.closeRate, "Won ÷ (won + lost) among deals opened in the period. Open deals aren't counted yet.", " decided")}
          <Kpi label="Customer acquisition cost" value={a.all.wonInPeriod ? egp(a.all.cac) : "No clients yet"} detail={`${egp(a.costs.totalEgp)} total ÷ ${pl(a.all.wonInPeriod, "client")} won`}
            def="All acquisition costs in the period (tools + field + other) ÷ clients won in the period." few={a.all.wonInPeriod > 0 && a.all.wonInPeriod < 10} />
          <Kpi label="Time to close" value={a.all.timeToClose.medianDays == null ? "—" : `${a.all.timeToClose.medianDays} days`}
            detail={a.all.timeToClose.n ? `median of ${a.all.timeToClose.n} won · average ${a.all.timeToClose.averageDays} days` : "No deals won in this period"}
            def="Days from opening the deal to winning it, for deals won in the period." few={a.all.timeToClose.n > 0 && a.all.timeToClose.n < 10} />
          {rateKpi(`Retainer retention (${s.retention_days} days)`, a.all.retention, `Clients won at least ${s.retention_days} days ago who were still clients ${s.retention_days} days after signing. Active clients now: ${a.all.activeClients}.`, " clients")}
        </div>
      </section>

      <section aria-labelledby="funnels" className="mb-8">
        <h2 id="funnels" className="mb-1 text-lg font-semibold">Funnels, reported separately</h2>
        <p className="mb-3 text-xs text-muted-foreground">Field starts with a visit; remote starts with a message you sent and recorded. Don't blend these into one rate until each has enough results.</p>
        <FunnelTable cols={{
          Field: { top: ["visits", a.field.visits], reached: ["visits", a.field.rightPerson], permission: ["permissions", a.field.permissionsAtVisits], f: a.field.funnel, won: a.field.wonInPeriod },
          Remote: { top: ["sent", a.remote.sent], reached: ["replied", a.remote.replied], permission: ["positive", a.remote.positive], f: a.remote.funnel, won: a.remote.wonInPeriod },
          Inbound: { top: ["", 0], reached: ["", 0], permission: ["", 0], f: a.inbound.funnel, won: a.inbound.wonInPeriod },
        }} />
        {a.remote.sent === 0 && <p className="mt-2 text-xs text-muted-foreground">No remote messages sent in this period. Sending stays off until the legal gate is cleared; messages you send yourself count once you press “Record as sent”.</p>}
      </section>

      <section aria-labelledby="cost-breakdown" className="mb-8 grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border bg-card p-4">
          <h2 id="cost-breakdown" className="mb-3 font-semibold">Acquisition costs in this period</h2>
          <dl className="grid grid-cols-[1fr_auto] gap-y-1 text-sm tabular-nums">
            <dt className="text-muted-foreground">Tools (logged ${a.spend.total.toFixed(2)} × {s.usd_to_egp})</dt><dd className="text-right">{egp(a.costs.toolsEgp)}</dd>
            <dt className="text-muted-foreground">Field {a.costs.fieldCostKnown ? "" : "(not entered)"}</dt><dd className="text-right">{egp(a.costs.fieldEgp)}</dd>
            <dt className="text-muted-foreground">Other ({Math.round(r.months * 10) / 10} month{r.months === 1 ? "" : "s"})</dt><dd className="text-right">{egp(a.costs.otherEgp)}</dd>
            <dt className="border-t pt-1 font-medium">Total</dt><dd className="border-t pt-1 text-right font-medium">{egp(a.costs.totalEgp)}</dd>
          </dl>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <h2 className="mb-1 font-semibold">Activity (not goals)</h2>
          <p className="mb-3 text-xs text-muted-foreground">Useful for spotting bottlenecks; don&apos;t optimise for these.</p>
          <dl className="grid grid-cols-[1fr_auto] gap-y-1 text-sm tabular-nums">
            <dt className="text-muted-foreground">Message drafts created</dt><dd className="text-right">{a.remote.drafted}</dd>
            <dt className="text-muted-foreground">Drafts blocked by the gate</dt><dd className="text-right">{a.remote.blocked}</dd>
            <dt className="text-muted-foreground">Asked to stop (remote)</dt><dd className="text-right">{a.remote.unsubscribed}</dd>
            <dt className="text-muted-foreground">Permissions recorded</dt>
            <dd className="text-right">{Object.values(a.field.permissionsByMethod).reduce((x, y) => x + y, 0)}</dd>
          </dl>
        </div>
      </section>

      <section aria-labelledby="assumptions" className="rounded-lg border bg-card p-4">
        <h2 id="assumptions" className="mb-3 font-semibold">Cost assumptions and targets</h2>
        {isDemo() ? <p className="text-sm text-muted-foreground">Editing is disabled in the online demo.</p> : <AnalyticsSettingsForm current={s} />}
      </section>
    </>
  );
}
