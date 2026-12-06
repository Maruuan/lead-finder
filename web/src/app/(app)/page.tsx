import Link from "next/link";
import { JobStatusBadge } from "@/components/job-status-badge";
import { EmptyState, PageHeader } from "@/components/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { monthlyBudgetUsd, recentJobs, spendByProviderThisMonth, usd } from "@/lib/queries";

function Kpi({ label, value, hint, href }: { label: string; value: number | string; hint?: string; href?: string }) {
  const body = (
    <Card className={href ? "h-full transition-colors hover:bg-accent" : "h-full"}>
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-3xl tabular-nums">{value}</CardTitle>
      </CardHeader>
      {hint && <CardContent className="text-xs text-muted-foreground">{hint}</CardContent>}
    </Card>
  );
  return href ? <Link href={href}>{body}</Link> : body;
}

export default async function DashboardPage() {
  await requireUser();
  const now = new Date();
  const [clinics, verifiedOpps, approvedContacts, activeDeals, pendingApprovals, plannedVisits, flags, jobs, spend, cap] =
    await Promise.all([
      db().clinic.count(),
      db().opportunity.count(),
      db().contactPoint.count({ where: { permissions: { some: { status: "active", OR: [{ retainUntil: null }, { retainUntil: { gt: now } }] } } } }),
      db().opportunity.count({ where: { stage: { notIn: ["won", "lost"] } } }),
      db().approval.count({ where: { status: "pending" } }),
      db().fieldVisit.count({ where: { status: "planned" } }),
      db().systemFlag.findMany(),
      recentJobs(5),
      spendByProviderThisMonth(),
      monthlyBudgetUsd(),
    ]);
  const total = spend.reduce((s, r) => s + r.spendUsd, 0);
  const flag = (k: string) => flags.find((f) => f.key === k)?.value ?? false;

  return (
    <>
      <PageHeader title="Acquisition" description="Research, field visits, approvals and pipeline — one database." />
      <section aria-label="Headline numbers" className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Clinic records" value={clinics} href="/clinics" />
        <Kpi label="Verified opportunities" value={verifiedOpps} href="/pipeline" />
        <Kpi label="Approved contacts" value={approvedContacts} hint="Contact points with an active, evidenced permission" />
        <Kpi label="Active deals" value={activeDeals} href="/pipeline" />
      </section>

      <section className="mt-6 grid gap-4 md:grid-cols-3" aria-label="Status">
        <Card>
          <CardHeader>
            <CardDescription>Founder approvals waiting</CardDescription>
            <CardTitle className="text-2xl tabular-nums">{pendingApprovals}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader>
            <CardDescription>Planned field visits</CardDescription>
            <CardTitle className="text-2xl tabular-nums">{plannedVisits}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader>
            <CardDescription>Compliance gate</CardDescription>
            <CardTitle className="text-base">
              Sending: <span className={flag("sending_enabled") ? "text-red-600" : "text-emerald-700 dark:text-emerald-400"}>{flag("sending_enabled") ? "ENABLED" : "off"}</span>
              {" · "}Cloud AI: {flag("cloud_ai_for_public_data") ? "public data only" : "off"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            <Link className="underline" href="/compliance">Compliance</Link> · AI spend this month {usd(total)}{cap != null ? ` of ${usd(cap)}` : ""}
          </CardContent>
        </Card>
      </section>

      <section className="mt-8" aria-labelledby="recent-jobs">
        <div className="mb-3 flex items-center justify-between">
          <h2 id="recent-jobs" className="text-lg font-semibold">Recent jobs</h2>
          <Link href="/jobs" className="text-sm underline-offset-4 hover:underline">All jobs</Link>
        </div>
        {jobs.length === 0 ? (
          <EmptyState title="No jobs yet">Start by importing your clinic list under Market intelligence.</EmptyState>
        ) : (
          <ul className="divide-y rounded-lg border">
            {jobs.map((j) => (
              <li key={j.id}>
                <Link href={`/jobs/${j.id}`} className="flex items-center justify-between gap-3 px-4 py-3 text-sm hover:bg-accent">
                  <span className="font-mono">{j.type}</span>
                  <span className="truncate text-muted-foreground">{j.stage ?? ""}</span>
                  <JobStatusBadge status={j.status} />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
