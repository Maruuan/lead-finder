/**
 * Client IP for rate limiting: the last X-Forwarded-For entry.
 *
 * - Behind caddy (VPS) the proxy sets X-Forwarded-For to the real peer and
 *   ignores values sent by clients (Caddy ≥2.5 default without trusted_proxies).
 * - Without a proxy, Next.js fills X-Forwarded-For from the socket. The web port
 *   is bound to 127.0.0.1 in docker-compose.yml, so only local users reach it.
 * A global failed-login cap backs this up in case either assumption breaks.
 */
export function clientIp(headers: Headers): string {
  const forwarded = headers.get("x-forwarded-for");
  const last = forwarded
    ?.split(",")
    .map((p) => p.trim())
    .filter(Boolean)
    .at(-1);
  return normalize(last ?? headers.get("x-real-ip") ?? "unknown");
}

function normalize(ip: string): string {
  // ::ffff:1.2.3.4 → 1.2.3.4 so IPv4 clients share one counter.
  return ip.startsWith("::ffff:") ? ip.slice(7) : ip;
}
