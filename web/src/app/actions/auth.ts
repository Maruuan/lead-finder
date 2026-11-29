"use server";

import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { z } from "zod";
import { db } from "@/lib/db";
import { log } from "@/lib/log";
import { clientIp } from "@/lib/auth/request";
import { loginLimiter } from "@/lib/auth/rate-limit-store";
import { checkPasswordPolicy, hashPassword, verifyPassword, PASSWORD_MAX } from "@/lib/auth/password";
import {
  clearSessionCookie,
  createSession,
  getCurrentUser,
  requireUser,
  revokeAllSessions,
  revokeSession,
  setSessionCookie,
} from "@/lib/auth/session";

export type FormState = { error?: string; ok?: string };

// Verify against a dummy hash when the user doesn't exist so timing doesn't reveal usernames.
let dummyHash: Promise<string> | undefined;
const getDummyHash = () => (dummyHash ??= hashPassword("dummy-password-for-timing-equalization"));

const loginSchema = z.object({
  username: z.string().trim().min(1).max(64),
  password: z.string().min(1).max(PASSWORD_MAX),
});

export async function loginAction(_prev: FormState, form: FormData): Promise<FormState> {
  const h = await headers();
  const ip = clientIp(h);
  const gate = await loginLimiter.check(ip);
  if (!gate.allowed) {
    const mins = Math.max(1, Math.ceil(gate.retryAfterSec / 60));
    return { error: `Too many failed attempts. Try again in ${mins} min.` };
  }

  const parsed = loginSchema.safeParse({ username: form.get("username"), password: form.get("password") });
  if (!parsed.success) {
    await loginLimiter.fail(ip);
    return { error: "Invalid username or password." };
  }
  const { username, password } = parsed.data;
  const user = await db().user.findUnique({ where: { username: username.toLowerCase() } });
  const ok = await verifyPassword(user?.passwordHash ?? (await getDummyHash()), password);
  if (!user || !ok) {
    await loginLimiter.fail(ip);
    log.warn("login failed", { ip });
    return { error: "Invalid username or password." };
  }

  await loginLimiter.succeed(ip);
  const { token, expiresAt } = await createSession(user.id, { ip, userAgent: h.get("user-agent") ?? undefined });
  await setSessionCookie(token, expiresAt);
  log.info("login ok", { ip });
  redirect(user.mustChangePassword ? "/settings/password" : "/");
}

export async function logoutAction(): Promise<void> {
  const user = await getCurrentUser();
  if (user) await revokeSession(user.sessionId);
  await clearSessionCookie();
  redirect("/login");
}

const changeSchema = z.object({
  current: z.string().min(1).max(PASSWORD_MAX),
  next: z.string().max(PASSWORD_MAX),
  confirm: z.string().max(PASSWORD_MAX),
});

export async function changePasswordAction(_prev: FormState, form: FormData): Promise<FormState> {
  const me = await requireUser();
  const h = await headers();
  const rlKey = `pw:${clientIp(h)}`;
  const gate = await loginLimiter.check(rlKey);
  if (!gate.allowed) return { error: "Too many failed attempts. Try again later." };

  const parsed = changeSchema.safeParse({
    current: form.get("current"),
    next: form.get("next"),
    confirm: form.get("confirm"),
  });
  if (!parsed.success) return { error: "Please fill in all fields." };
  const { current, next, confirm } = parsed.data;

  const user = await db().user.findUniqueOrThrow({ where: { id: me.id } });
  if (!(await verifyPassword(user.passwordHash, current))) {
    await loginLimiter.fail(rlKey);
    return { error: "Current password is incorrect." };
  }
  if (next !== confirm) return { error: "New passwords do not match." };
  if (next === current) return { error: "New password must differ from the current one." };
  const policy = checkPasswordPolicy(next, user.username);
  if (policy) return { error: policy };

  await db().user.update({
    where: { id: user.id },
    data: { passwordHash: await hashPassword(next), mustChangePassword: false, passwordChangedAt: new Date() },
  });
  await loginLimiter.succeed(rlKey);
  // Log out every other session, then issue a fresh one for this browser.
  await revokeAllSessions(user.id);
  const { token, expiresAt } = await createSession(user.id, { ip: clientIp(h), userAgent: h.get("user-agent") ?? undefined });
  await setSessionCookie(token, expiresAt);
  log.info("password changed");
  return { ok: "Password changed. All other sessions were signed out." };
}
