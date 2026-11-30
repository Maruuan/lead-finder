"use server";

import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { z } from "zod";
import { clientIp } from "@/lib/auth/client-ip";
import { loginLimiter } from "@/lib/auth/limiter";
import { verifyPassword } from "@/lib/auth/password";
import { safeNextPath } from "@/lib/auth/safe-next";
import { createSession } from "@/lib/auth/session";
import { db } from "@/lib/db";

// username is echoed back so the field keeps its value after React resets the form.
export type LoginState = { error: string | null; username?: string };

const schema = z.object({
  username: z.string().trim().toLowerCase().min(1).max(100),
  password: z.string().min(1).max(200),
  next: z.string().optional(),
});

const GENERIC_ERROR = "Wrong username or password.";

export async function login(_prev: LoginState, formData: FormData): Promise<LoginState> {
  const parsed = schema.safeParse(Object.fromEntries(formData));
  const typed = String(formData.get("username") ?? "").slice(0, 100);
  if (!parsed.success) return { error: GENERIC_ERROR, username: typed };
  const { username, password, next } = parsed.data;

  const h = await headers();
  const ip = clientIp(h);

  let status;
  try {
    status = await loginLimiter.check(ip);
  } catch {
    // Fail closed: without the limiter we can't enforce the attempt cap.
    return { error: "Login is temporarily unavailable. Try again shortly.", username: typed };
  }
  if (!status.allowed) {
    const minutes = Math.ceil(status.retryAfterSeconds / 60);
    const plural = minutes === 1 ? "" : "s";
    return { error: `Too many failed attempts. Try again in ${minutes} minute${plural}.`, username: typed };
  }

  const user = await db().users.findUnique({ where: { username } });
  const ok = await verifyPassword(user?.password_hash ?? null, password);
  if (!user || !ok) {
    await loginLimiter.recordFailure(ip).catch(() => undefined);
    return { error: GENERIC_ERROR, username: typed };
  }

  await loginLimiter.recordSuccess(ip).catch(() => undefined);
  await createSession(user.id, { ip, userAgent: h.get("user-agent") });
  redirect(user.must_change_password ? "/settings/password" : safeNextPath(next));
}
