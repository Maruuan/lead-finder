"use server";

import { revalidatePath } from "next/cache";
import { db } from "@/lib/db";
import { log } from "@/lib/log";
import { requireUser } from "@/lib/auth/session";
import { isDemo } from "@/lib/env";
import { enqueueJob } from "@/lib/worker";

/** Phase 1 smoke test: web → worker-api → Redis/RQ → worker → Postgres. */
export async function runPingJobAction(): Promise<void> {
  await requireUser();
  if (isDemo()) return;
  const job = await db().job.create({ data: { type: "ping", stage: "Queued" } });
  try {
    await enqueueJob(job.id);
  } catch (e) {
    log.error("enqueue failed", { jobId: job.id, err: String(e) });
    await db().job.update({
      where: { id: job.id },
      data: { status: "failed", error: "Could not reach the worker. Is the worker-api container running?", finishedAt: new Date() },
    });
  }
  revalidatePath("/jobs");
  revalidatePath("/");
}
