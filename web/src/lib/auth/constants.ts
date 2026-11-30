// Shared by proxy.ts (no server-only imports here) and the auth modules.

export const SESSION_COOKIE = "lf_session";

/** Paths reachable without a session. Everything else requires login. */
export const PUBLIC_PATHS = ["/login", "/api/health", "/api/webhooks/apify"] as const;

export function isPublicPath(pathname: string): boolean {
  return PUBLIC_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

export const LOGIN_LIMIT = {
  /** Failed attempts allowed per IP per window (spec: 5 / 15 min / IP). */
  perIp: 5,
  /** Backstop across all IPs, in case client IPs are misreported. */
  global: 50,
  windowSeconds: 15 * 60,
} as const;

export const MIN_PASSWORD_LENGTH = 12;
