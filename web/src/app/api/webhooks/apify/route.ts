import { timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";
import { env } from "@/lib/env";
import { log } from "@/lib/log";

export const dynamic = "force-dynamic";

const HEADER = "x-apify-webhook-secret";
const MAX_BODY = 512 * 1024;

function secretOk(given: string | null): boolean {
  const expected = env().APIFY_WEBHOOK_SECRET;
  if (!expected || !given) return false;
  const a = Buffer.from(given);
  const b = Buffer.from(expected);
  return a.length === b.length && timingSafeEqual(a, b);
}

/**
 * Public endpoint for Apify run-finished webhooks (the secret header is set via headersTemplate).
 * We never trust the payload's data: we only take the run id and let the worker re-fetch the run.
 */
export async function POST(req: NextRequest) {
  if (!secretOk(req.headers.get(HEADER))) {
    log.warn("apify webhook rejected (bad secret)");
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  const raw = await req.text();
  if (raw.length > MAX_BODY) return NextResponse.json({ error: "too large" }, { status: 413 });
  let runId: unknown;
  try {
    const body = JSON.parse(raw) as { eventData?: { actorRunId?: unknown }; resource?: { id?: unknown } };
    runId = body.eventData?.actorRunId ?? body.resource?.id;
  } catch {
    return NextResponse.json({ error: "bad json" }, { status: 400 });
  }
  if (typeof runId !== "string" || !/^[A-Za-z0-9]{1,40}$/.test(runId)) {
    return NextResponse.json({ error: "no run id" }, { status: 400 });
  }
  const res = await fetch(`${env().WORKER_API_URL}/apify/runs/${runId}/finished`, {
    method: "POST",
    headers: { "X-Internal-Token": env().INTERNAL_API_TOKEN },
    signal: AbortSignal.timeout(5000),
  }).catch((e: unknown) => {
    log.error("worker unreachable for webhook", { runId, err: String(e) });
    return null;
  });
  // 5xx makes Apify retry the webhook later; the poller is a second safety net anyway.
  if (!res?.ok) return NextResponse.json({ error: "worker unavailable" }, { status: 503 });
  const out = (await res.json()) as { resumed: boolean };
  log.info("apify webhook", { runId, resumed: out.resumed });
  return NextResponse.json({ ok: true, ...out });
}
