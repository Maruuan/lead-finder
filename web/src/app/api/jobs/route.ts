import { NextResponse } from "next/server";
import { authed } from "@/lib/auth/api";
import { recentJobs } from "@/lib/queries";
import { serializeJob } from "@/lib/serialize";

export const dynamic = "force-dynamic";

export const GET = authed(async () => {
  const jobs = await recentJobs(50);
  return NextResponse.json({ jobs: jobs.map(serializeJob) });
});
