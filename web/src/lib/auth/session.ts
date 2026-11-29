import "server-only";
import { cache } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { db } from "@/lib/db";
import { env } from "@/lib/env";
import { newSessionToken, sessionIdFromToken } from "@/lib/auth/tokens";

export const SESSION_COOKIE = "igl_session";
const TOUCH_INTERVAL_MS = 5 * 60 * 1000;

export type SessionUser = { id: bigint; username: string; mustChangePassword: boolean; sessionId: string };

export async function createSession(userId: bigint, meta: { ip?: string; userAgent?: string }) {
  const token = newSessionToken();
  const expiresAt = new Date(Date.now() + env().SESSION_TTL_HOURS * 3600 * 1000);
  await db().session.create({
    data: {
      id: sessionIdFromToken(token),
      userId,
      expiresAt,
      ip: meta.ip ?? null,
      userAgent: meta.userAgent?.slice(0, 300) ?? null,
    },
  });
  return { token, expiresAt };
}

export async function setSessionCookie(token: string, expiresAt: Date): Promise<void> {
  (await cookies()).set(SESSION_COOKIE, token, {
    httpOnly: true,
    secure: env().COOKIE_SECURE,
    sameSite: "lax",
    path: "/",
    expires: expiresAt,
  });
}

export async function clearSessionCookie(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
}

/** Validates a raw token. Expired sessions are deleted. */
export async function validateSessionToken(token: string | undefined): Promise<SessionUser | null> {
  if (!token || token.length > 128) return null;
  const id = sessionIdFromToken(token);
  const s = await db().session.findUnique({ where: { id }, include: { user: true } });
  if (!s) return null;
  if (s.expiresAt.getTime() <= Date.now()) {
    await db().session.delete({ where: { id } }).catch(() => undefined);
    return null;
  }
  if (Date.now() - s.lastSeenAt.getTime() > TOUCH_INTERVAL_MS) {
    await db().session.update({ where: { id }, data: { lastSeenAt: new Date() } }).catch(() => undefined);
  }
  return { id: s.user.id, username: s.user.username, mustChangePassword: s.user.mustChangePassword, sessionId: id };
}

/** Per-request memoized current user (server components, actions, route handlers). */
export const getCurrentUser = cache(async (): Promise<SessionUser | null> => {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  return validateSessionToken(token);
});

/** Use at the top of every protected page / server action. */
export async function requireUser(): Promise<SessionUser> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  return user;
}

export async function revokeSession(sessionId: string): Promise<void> {
  await db().session.deleteMany({ where: { id: sessionId } });
}

export async function revokeAllSessions(userId: bigint): Promise<void> {
  await db().session.deleteMany({ where: { userId } });
}
