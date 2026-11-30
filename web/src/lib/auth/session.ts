import "server-only";
import { createHash, randomBytes } from "node:crypto";
import { cookies } from "next/headers";
import { SESSION_COOKIE } from "@/lib/auth/constants";
import { db } from "@/lib/db";
import { env } from "@/lib/env";

export type SessionUser = {
  sessionId: string;
  userId: string;
  username: string;
  mustChangePassword: boolean;
};

const LAST_SEEN_RESOLUTION_MS = 60 * 60 * 1000;

export function hashToken(token: string): string {
  return createHash("sha256").update(token).digest("hex");
}

/** Creates a server-side session and sets the cookie. Server Actions / Route Handlers only. */
export async function createSession(
  userId: string,
  meta: { ip: string; userAgent: string | null },
): Promise<void> {
  const token = randomBytes(32).toString("base64url");
  const ttlMs = env().SESSION_TTL_DAYS * 24 * 60 * 60 * 1000;
  const expiresAt = new Date(Date.now() + ttlMs);

  await db().sessions.create({
    data: {
      user_id: userId,
      token_hash: hashToken(token),
      ip: meta.ip,
      user_agent: meta.userAgent?.slice(0, 500) ?? null,
      expires_at: expiresAt,
      last_seen_at: new Date(),
    },
  });

  (await cookies()).set(SESSION_COOKIE, token, {
    httpOnly: true,
    secure: env().COOKIE_SECURE,
    sameSite: "lax",
    path: "/",
    expires: expiresAt,
  });
}

/** Reads and validates the session cookie against the database. */
export async function readSession(): Promise<SessionUser | null> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return null;

  const session = await db().sessions.findUnique({
    where: { token_hash: hashToken(token) },
    include: { users: { select: { id: true, username: true, must_change_password: true } } },
  });
  if (!session || session.revoked || session.expires_at <= new Date()) return null;

  const lastSeen = session.last_seen_at?.getTime() ?? 0;
  if (Date.now() - lastSeen > LAST_SEEN_RESOLUTION_MS) {
    await db().sessions.update({ where: { id: session.id }, data: { last_seen_at: new Date() } });
  }

  return {
    sessionId: session.id,
    userId: session.users.id,
    username: session.users.username,
    mustChangePassword: session.users.must_change_password,
  };
}

/** Revokes the current session and clears the cookie. */
export async function destroySession(): Promise<void> {
  const store = await cookies();
  const token = store.get(SESSION_COOKIE)?.value;
  if (token) {
    await db().sessions.updateMany({ where: { token_hash: hashToken(token) }, data: { revoked: true } });
  }
  store.delete(SESSION_COOKIE);
}

/** Revokes every session of a user (used after a password change). */
export async function revokeAllSessions(userId: string): Promise<void> {
  await db().sessions.updateMany({ where: { user_id: userId, revoked: false }, data: { revoked: true } });
}
