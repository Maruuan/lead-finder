import { NextResponse } from "next/server";
import { authed } from "@/lib/auth/api";
import { db } from "@/lib/db";
import { serializeJob } from "@/lib/serialize";

export const dynamic = "force-dynamic";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Polled by the UI for live job progress. */
export const GET = authed<{ id: string }>(async (_req, { params }) => {
  const { id } = await params;
  if (!UUID.test(id)) return NextResponse.json({ error: "not found" }, { status: 404 });
  const job = await db().job.findUnique({ where: { id } });
  if (!job) return NextResponse.json({ error: "not found" }, { status: 404 });
  return NextResponse.json({ job: serializeJob(job) });
});
