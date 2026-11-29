"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { retryJobAction } from "@/app/actions/accounts";
import { JobStatusBadge } from "@/components/job-status-badge";
import { Button } from "@/components/ui/button";

type JobView = {
  id: string;
  type: string;
  status: "queued" | "running" | "waiting_external" | "succeeded" | "failed" | "canceled" | "aborted_budget";
  progress: number;
  stage: string | null;
  error: string | null;
  result: Record<string, unknown> | null;
  params: Record<string, unknown>;
  spentUsd: number;
};

const DONE = new Set(["succeeded", "failed", "canceled", "aborted_budget"]);

/** Polls /api/jobs/[id] every second (waiting on Apify: every 5 s) until the job is done. */
export function JobProgress({ initial }: { initial: JobView }) {
  const [job, setJob] = useState(initial);
  const router = useRouter();

  useEffect(() => {
    if (DONE.has(job.status)) return;
    const delay = job.status === "waiting_external" ? 5000 : 1000;
    const t = setTimeout(async () => {
      const res = await fetch(`/api/jobs/${job.id}`, { cache: "no-store" }).catch(() => null);
      if (res?.status === 401) return router.push("/login");
      if (res?.ok) setJob(((await res.json()) as { job: JobView }).job);
      else setJob((j) => ({ ...j })); // retry on transient errors
    }, delay);
    return () => clearTimeout(t);
  }, [job, router]);

  const account = typeof job.result?.account_username === "string" ? job.result.account_username : null;
  useEffect(() => {
    if (job.status === "succeeded" && account) {
      const t = setTimeout(() => router.push(`/accounts/${account}`), 800);
      return () => clearTimeout(t);
    }
  }, [job.status, account, router]);

  const pct = job.status === "succeeded" ? 100 : job.progress;
  return (
    <div className="max-w-xl rounded-lg border bg-card p-5">
      <div className="mb-3 flex items-center justify-between gap-3">
        <span className="font-mono text-sm">{job.type}{job.params.username ? ` · @${String(job.params.username)}` : ""}</span>
        <JobStatusBadge status={job.status} />
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Job progress">
        <div className="h-full bg-primary transition-all duration-500" style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-3 text-sm text-muted-foreground" aria-live="polite">
        {job.status === "succeeded" && job.result?.cached ? "Already in cache — no new scrape needed." : (job.stage ?? "Queued")}
      </p>
      {job.spentUsd > 0 && <p className="mt-1 text-xs text-muted-foreground">Cost so far: ${job.spentUsd.toFixed(3)}</p>}
      {job.error && <p role="alert" className="mt-3 rounded-md bg-red-50 p-3 text-sm text-red-900 dark:bg-red-950 dark:text-red-200">{job.error}</p>}
      <div className="mt-4 flex gap-2">
        {account && job.status === "succeeded" && (
          <Link href={`/accounts/${account}`} className="text-sm font-medium underline underline-offset-4">Open @{account}</Link>
        )}
        {DONE.has(job.status) && job.status !== "succeeded" && (
          <form action={retryJobAction}>
            <input type="hidden" name="jobId" value={job.id} />
            <Button type="submit" variant="outline" size="sm">Retry</Button>
          </form>
        )}
      </div>
    </div>
  );
}
