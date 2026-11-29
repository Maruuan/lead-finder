import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { redis } from "@/lib/redis";

export const dynamic = "force-dynamic";

/** Public liveness/readiness probe. Reveals no data beyond up/down. */
export async function GET() {
  const [dbOk, redisOk] = await Promise.all([
    db().$queryRaw`SELECT 1`.then(() => true).catch(() => false),
    redis().ping().then((r) => r === "PONG").catch(() => false),
  ]);
  const ok = dbOk && redisOk;
  return NextResponse.json({ status: ok ? "ok" : "degraded", db: dbOk, redis: redisOk }, { status: ok ? 200 : 503 });
}
