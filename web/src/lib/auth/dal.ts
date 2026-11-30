import "server-only";
import { cache } from "react";
import { redirect } from "next/navigation";
import { readSession, type SessionUser } from "@/lib/auth/session";

/**
 * Data access layer for auth (Next.js auth guide): every page, Server Action and
 * Route Handler calls one of these. proxy.ts only does a quick cookie check.
 */
export const getCurrentUser = cache(readSession);

/**
 * For pages and Server Actions. Redirects to /login without a valid session and
 * to the change-password page while the first-boot password is still in use.
 */
export async function requireUser(opts: { allowPasswordChange?: boolean } = {}): Promise<SessionUser> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  if (user.mustChangePassword && !opts.allowPasswordChange) redirect("/settings/password");
  return user;
}

/** For Route Handlers: returns null instead of redirecting (caller answers 401). */
export async function getApiUser(): Promise<SessionUser | null> {
  const user = await getCurrentUser();
  return user && !user.mustChangePassword ? user : null;
}
