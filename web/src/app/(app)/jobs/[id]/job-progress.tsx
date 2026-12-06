"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Fragment, useEffect, useState } from "react";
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
      {job.type === "import_clinics" && job.status === "succeeded" && job.result && <ImportSummary r={job.result} />}
      {job.type.startsWith("research_clinic") && job.status === "succeeded" && job.result && <ResearchSummary r={job.result} />}
      {job.type === "plan_field_visits" && job.status === "succeeded" && job.result && <PlanSummary r={job.result} />}
      {job.type === "draft_outreach" && job.status === "succeeded" && job.result && <DraftSummary r={job.result} />}
      {job.type === "outreach_gate" && job.status === "succeeded" && job.result && <GateSummary r={job.result} />}
      {job.type === "score_clinics" && job.status === "succeeded" && job.result && (
        <p className="mt-4 text-sm">Scored {String(job.result.scored ?? 0)} clinics. <Link href="/clinics" className="underline">Open the clinic list</Link></p>
      )}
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

function ImportSummary({ r }: { r: Record<string, unknown> }) {
  const n = (k: string) => Number(r[k] ?? 0);
  const dupes = (r.possible_duplicates as { row: number; name: string; existing_name: string }[] | undefined) ?? [];
  const skipped = (r.skipped as { row: number; reason: string }[] | undefined) ?? [];
  const unknown = (r.unknown_columns as string[] | undefined) ?? [];
  const lines: [string, number][] = [
    ["Rows read", n("rows")], ["New clinics", n("clinics_created")], ["Merged into existing clinics", n("clinics_matched")],
    ["Branches added", n("branches_created")], ["People (personal data) added", n("contacts_created")],
    ["Contact points added", n("contact_points_created")], ["Instagram accounts linked", n("instagram_linked")],
    ["Skipped (do-not-contact list)", n("suppressed_skipped")],
  ];
  return (
    <div className="mt-4 space-y-3 text-sm">
      <dl className="grid grid-cols-[1fr_auto] gap-x-6 gap-y-1">
        {lines.map(([k, v]) => (
          <Fragment key={k}><dt className="text-muted-foreground">{k}</dt><dd className="text-right tabular-nums">{v}</dd></Fragment>
        ))}
      </dl>
      {dupes.length > 0 && (
        <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200">
          <p className="font-medium">Possible duplicates to review ({dupes.length})</p>
          <ul className="mt-1 list-disc pl-5">{dupes.slice(0, 10).map((d) => <li key={d.row}>Row {d.row}: “{d.name}” shares a phone/Instagram with “{d.existing_name}” — kept separate.</li>)}</ul>
        </div>
      )}
      {skipped.length > 0 && <p className="text-muted-foreground">Skipped rows: {skipped.slice(0, 15).map((s) => `${s.row} (${s.reason})`).join(", ")}</p>}
      {unknown.length > 0 && <p className="text-muted-foreground">Ignored columns: {unknown.join(", ")}</p>}
      <Link href="/clinics" className="font-medium underline underline-offset-4">Open the clinic list</Link>
    </div>
  );
}

type ResearchRow = { clinic_id: number; score: number; band: string; ai: string; pages: number; findings: number };

function ResearchSummary({ r }: { r: Record<string, unknown> }) {
  const rows: ResearchRow[] = Array.isArray(r.results) ? (r.results as ResearchRow[]) : "clinic_id" in r ? [r as unknown as ResearchRow] : [];
  const failed = (r.failed as { clinic_id: number; error: string }[] | undefined) ?? [];
  const aiDown = rows.filter((x) => x.ai !== "ok");
  return (
    <div className="mt-4 space-y-3 text-sm">
      {aiDown.length > 0 && (
        <p className="rounded-md border border-amber-300 bg-amber-50 p-3 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200">
          The local AI was not used for {aiDown.length} clinic{aiDown.length === 1 ? "" : "s"} — facts were saved and scored without it.
          Reason: {aiDown[0]!.ai.replace(/^unavailable: /, "")}
        </p>
      )}
      <ul className="divide-y rounded-md border">
        {rows.map((x) => (
          <li key={x.clinic_id} className="flex items-center justify-between gap-3 px-3 py-2">
            <Link href={`/clinics/${x.clinic_id}`} className="underline underline-offset-4">Clinic #{x.clinic_id}</Link>
            <span className="text-muted-foreground">{x.pages} page(s) · {x.findings} finding(s)</span>
            <span className="tabular-nums font-medium">{x.score} <span className="text-xs text-muted-foreground">{x.band}</span></span>
          </li>
        ))}
      </ul>
      {failed.length > 0 && <p className="text-destructive">Failed: {failed.map((f) => `#${f.clinic_id} (${f.error})`).join("; ")}</p>}
    </div>
  );
}

function PlanSummary({ r }: { r: Record<string, unknown> }) {
  const visits = (r.visits as { visit_id: number; clinic: string; route: string; stop: number; score: number | null }[] | undefined) ?? [];
  const sk = (r.skipped as Record<string, number> | undefined) ?? {};
  const skipped = [
    sk.suppressed ? `${sk.suppressed} on the do-not-contact list` : "",
    sk.already_planned ? `${sk.already_planned} already planned` : "",
    sk.recently_visited ? `${sk.recently_visited} visited recently` : "",
    sk.status ? `${sk.status} not in an open status` : "",
  ].filter(Boolean);
  return (
    <div className="mt-4 space-y-3 text-sm">
      <p>Planned <strong>{visits.length}</strong> visit{visits.length === 1 ? "" : "s"} for {String(r.day ?? "")}{visits.length === 0 ? " — no eligible clinics in that area." : "."}</p>
      {Number(r.ai_unavailable ?? 0) > 0 && <p className="text-muted-foreground">The local AI was not available for {String(r.ai_unavailable)} brief(s); they use the standard script.</p>}
      {visits.length > 0 && (
        <ol className="divide-y rounded-md border">
          {visits.map((v) => (
            <li key={v.visit_id} className="flex justify-between gap-3 px-3 py-2">
              <Link href={`/field/${v.visit_id}`} className="underline underline-offset-4">{v.stop}. {v.clinic}</Link>
              <span className="text-muted-foreground">{v.route.split(" · ").slice(1).join(" · ")} · {v.score ?? "not scored"}</span>
            </li>
          ))}
        </ol>
      )}
      {skipped.length > 0 && <p className="text-muted-foreground">Skipped: {skipped.join(", ")}.</p>}
      <Link href="/field" className="font-medium underline underline-offset-4">Open field operations</Link>
    </div>
  );
}

function DraftSummary({ r }: { r: Record<string, unknown> }) {
  const sk = (r.skipped as Record<string, number> | undefined) ?? {};
  const parts = Object.entries(sk).filter(([, v]) => v > 0).map(([k, v]) => `${v} ${k.replaceAll("_", " ")}`);
  return (
    <div className="mt-4 space-y-2 text-sm">
      <p>Drafted <strong>{String(r.drafted ?? 0)}</strong> message(s) from template v{String(r.template_version ?? "?")} for {String(r.eligible_contacts ?? 0)} contact(s) with an active permission.</p>
      {parts.length > 0 && <p className="text-muted-foreground">Skipped: {parts.join(", ")}.</p>}
      {Number(r.ai_unavailable ?? 0) > 0 && <p className="text-muted-foreground">The local AI was unavailable for {String(r.ai_unavailable)} personal line(s); those drafts leave it out.</p>}
      <Link className="font-medium underline" href={`/outreach/${String(r.campaign_id)}`}>Review and approve the drafts</Link>
    </div>
  );
}

function GateSummary({ r }: { r: Record<string, unknown> }) {
  const reasons = Object.entries((r.reasons as Record<string, number> | undefined) ?? {});
  return (
    <div className="mt-4 space-y-2 text-sm">
      <p>{r.mode === "send_manual" ? "Record as sent" : "Gate check"}: {String(r.sent ?? 0)} sent · {String(r.eligible ?? 0)} would pass · {String(r.blocked ?? 0)} blocked · {String(r.skipped ?? 0)} skipped (not approved).</p>
      {reasons.length > 0 && <ul className="list-disc ps-5 text-amber-800 dark:text-amber-300">{reasons.map(([k, v]) => <li key={k}>{k} ({v})</li>)}</ul>}
      <Link className="font-medium underline" href="/outreach">Back to outreach</Link>
    </div>
  );
}
