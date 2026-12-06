import Link from "next/link";
import { runPingJobAction } from "@/app/actions/jobs";
import { JobStatusBadge } from "@/components/job-status-badge";
import { EmptyState, PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { requireUser } from "@/lib/auth/session";
import { recentJobs } from "@/lib/queries";

const fmt = new Intl.DateTimeFormat("en-GB", { dateStyle: "short", timeStyle: "medium" });

export default async function JobsPage() {
  await requireUser();
  const jobs = await recentJobs(50);
  return (
    <>
      <PageHeader title="Jobs" description="Every background job and its status.">
        <form action={runPingJobAction}>
          <Button type="submit" variant="outline">
            Run test job
          </Button>
        </form>
      </PageHeader>
      {jobs.length === 0 ? (
        <EmptyState title="No jobs yet">“Run test job” checks the web → worker → database round trip.</EmptyState>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-left text-muted-foreground">
              <tr>
                <th scope="col" className="px-4 py-2 font-medium">Type</th>
                <th scope="col" className="px-4 py-2 font-medium">Status</th>
                <th scope="col" className="px-4 py-2 font-medium">Stage</th>
                <th scope="col" className="px-4 py-2 font-medium">Created</th>
                <th scope="col" className="px-4 py-2 font-medium">Error</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td className="px-4 py-2 font-mono">
                    <Link href={`/jobs/${j.id}`} className="underline-offset-4 hover:underline">{j.type}</Link>
                    {typeof (j.params as { username?: unknown })?.username === "string" && (
                      <span className="ml-2 text-muted-foreground">@{(j.params as { username: string }).username}</span>
                    )}
                  </td>
                  <td className="px-4 py-2"><JobStatusBadge status={j.status} /></td>
                  <td className="px-4 py-2">{j.stage ?? "—"}</td>
                  <td className="px-4 py-2 whitespace-nowrap">{fmt.format(j.createdAt)}</td>
                  <td className="px-4 py-2 text-destructive">{j.error ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
