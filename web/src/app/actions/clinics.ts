"use server";

import { redirect } from "next/navigation";
import { db } from "@/lib/db";
import { log } from "@/lib/log";
import { requireUser } from "@/lib/auth/session";
import { DEMO_MESSAGE, isDemo } from "@/lib/env";
import { enqueueJob } from "@/lib/worker";

export type ImportState = { error?: string };
const MAX_BYTES = 5 * 1024 * 1024;

/** Upload a CSV -> import_clinics job (the worker removes the raw text from the job once imported). */
export async function importClinicsAction(_prev: ImportState, form: FormData): Promise<ImportState> {
  await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const file = form.get("file");
  if (!(file instanceof File) || file.size === 0) return { error: "Choose a CSV file." };
  if (file.size > MAX_BYTES) return { error: "File too large (max 5 MB)." };
  if (!/\.(csv|txt)$/i.test(file.name)) return { error: "Please upload a .csv file (export your sheet as CSV)." };
  const csv = await file.text();
  const job = await db().job.create({ data: { type: "import_clinics", stage: "Queued", params: { filename: file.name, csv } } });
  try {
    await enqueueJob(job.id);
  } catch (e) {
    log.error("enqueue failed", { jobId: job.id, err: String(e) });
    await db().job.update({ where: { id: job.id }, data: { status: "failed", error: "Could not reach the worker.", finishedAt: new Date() } });
  }
  redirect(`/jobs/${job.id}`);
}
