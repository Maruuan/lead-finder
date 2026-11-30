import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { env } from "@/lib/env";

export const dynamic = "force-dynamic";

/** Public liveness/readiness check (no secrets, no details beyond up/down). */
export async function GET() {
  const [database, workerApi] = await Promise.all([checkDb(), checkWorkerApi()]);
  const ok = database && workerApi;
  return NextResponse.json(
    { status: ok ? "ok" : "degraded", service: "web", db: database, workerApi },
    { status: ok ? 200 : 503, headers: { "Cache-Control": "no-store" } },
  );
}

async function checkDb(): Promise<boolean> {
  try {
    await db().$queryRaw`SELECT 1`;
    return true;
  } catch {
    return false;
  }
}

async function checkWorkerApi(): Promise<boolean> {
  try {
    const res = await fetch(`${env().WORKER_API_URL}/health`, {
      signal: AbortSignal.timeout(3000),
      cache: "no-store",
    });
    return res.ok;
  } catch {
    return false;
  }
}
