import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { env } from "@/lib/env";
import { redis } from "@/lib/redis";

export const dynamic = "force-dynamic";

/** Public liveness/readiness probe. Reveals no data beyond up/down. */
export async function GET() {
  const [dbOk, redisOk] = await Promise.all([
    db().$queryRaw`SELECT 1`.then(() => true).catch(() => false),
    env().REDIS_URL ? Promise.resolve().then(() => redis().ping()).then((r) => r === "PONG").catch(() => false) : Promise.resolve(null),
  ]);
  const ok = dbOk && redisOk !== false; // null = not used (demo mode)
  return NextResponse.json({ status: ok ? "ok" : "degraded", db: dbOk, redis: redisOk, demo: env().DEMO_MODE }, { status: ok ? 200 : 503 });
}
