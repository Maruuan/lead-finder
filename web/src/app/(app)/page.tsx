import Link from "next/link";
import { JobStatusBadge } from "@/components/job-status-badge";
import { EmptyState, PageHeader } from "@/components/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { requireUser } from "@/lib/auth/session";
import { monthlyBudgetUsd, recentJobs, spendByProviderThisMonth, usd } from "@/lib/queries";

export default async function DashboardPage() {
  await requireUser();
  const [jobs, spend, cap] = await Promise.all([recentJobs(5), spendByProviderThisMonth(), monthlyBudgetUsd()]);
  const total = spend.reduce((s, r) => s + (r.actualUsd ?? r.estimatedUsd), 0);

  return (
    <>
      <PageHeader title="Dashboard" description="Recent work and this month's spend." />
      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardDescription>Spend this month</CardDescription>
            <CardTitle className="text-2xl">{usd(total)}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader>
            <CardDescription>Budget remaining</CardDescription>
            <CardTitle className="text-2xl">{cap == null ? "—" : usd(Math.max(0, cap - total))}</CardTitle>
          </CardHeader>
          {cap != null && <CardContent className="text-xs text-muted-foreground">of {usd(cap)} monthly cap</CardContent>}
        </Card>
        <Card>
          <CardHeader>
            <CardDescription>Providers used</CardDescription>
            <CardTitle className="text-2xl">{spend.length}</CardTitle>
          </CardHeader>
        </Card>
      </div>

      <section className="mt-8" aria-labelledby="recent-jobs">
        <div className="mb-3 flex items-center justify-between">
          <h2 id="recent-jobs" className="text-lg font-semibold">
            Recent jobs
          </h2>
          <Link href="/jobs" className="text-sm underline-offset-4 hover:underline">
            All jobs
          </Link>
        </div>
        {jobs.length === 0 ? (
          <EmptyState title="No jobs yet">Add an account to start (available from Phase 3).</EmptyState>
        ) : (
          <ul className="divide-y rounded-lg border">
            {jobs.map((j) => (
              <li key={j.id} className="flex items-center justify-between gap-3 px-4 py-3 text-sm">
                <span className="font-mono">{j.type}</span>
                <span className="text-muted-foreground">{j.stage ?? ""}</span>
                <JobStatusBadge status={j.status} />
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
