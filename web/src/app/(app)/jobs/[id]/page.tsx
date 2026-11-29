import { notFound } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { serializeJob } from "@/lib/serialize";
import { JobProgress } from "./job-progress";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export default async function JobPage({ params }: { params: Promise<{ id: string }> }) {
  await requireUser();
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const job = await db().job.findUnique({ where: { id } });
  if (!job) notFound();
  return (
    <>
      <PageHeader title="Job" description="Live progress. You can leave this page; the job keeps running." />
      <JobProgress initial={serializeJob(job)} />
    </>
  );
}
