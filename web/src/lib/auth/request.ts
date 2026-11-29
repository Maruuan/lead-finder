import "server-only";
import { env } from "@/lib/env";

type HeaderGetter = { get(name: string): string | null };

/**
 * Client IP for rate limiting. Forwarded headers are trusted only behind our own
 * reverse proxy (TRUST_PROXY=true); otherwise all clients share one bucket ("direct"),
 * which fails safe (stricter), never open.
 */
export function clientIp(h: HeaderGetter): string {
  if (!env().TRUST_PROXY) return "direct";
  const xff = h.get("x-forwarded-for")?.split(",")[0]?.trim();
  return xff || h.get("x-real-ip")?.trim() || "unknown";
}

/** CSRF defence for mutating API routes: Origin must match Host. */
export function sameOrigin(h: HeaderGetter): boolean {
  const origin = h.get("origin");
  const host = h.get("x-forwarded-host") ?? h.get("host");
  if (!origin || !host) return false;
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}
