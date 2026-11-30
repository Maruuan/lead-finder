"use server";

import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { z } from "zod";
import { MIN_PASSWORD_LENGTH } from "@/lib/auth/constants";
import { clientIp } from "@/lib/auth/client-ip";
import { requireUser } from "@/lib/auth/dal";
import { hashPassword, verifyPassword } from "@/lib/auth/password";
import { createSession, revokeAllSessions } from "@/lib/auth/session";
import { db } from "@/lib/db";

export type ChangePasswordState = { error: string | null };

const schema = z
  .object({
    current: z.string().min(1, "Enter your current password."),
    next: z
      .string()
      .min(MIN_PASSWORD_LENGTH, `Use at least ${MIN_PASSWORD_LENGTH} characters.`)
      .max(200, "Use at most 200 characters."),
    confirm: z.string(),
  })
  .refine((v) => v.next === v.confirm, { message: "The new passwords don't match." })
  .refine((v) => v.next !== v.current, { message: "Choose a password different from the current one." });

export async function changePassword(
  _prev: ChangePasswordState,
  formData: FormData,
): Promise<ChangePasswordState> {
  const session = await requireUser({ allowPasswordChange: true });
  const parsed = schema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { error: parsed.error.issues[0]?.message ?? "Invalid input." };

  const user = await db().users.findUniqueOrThrow({ where: { id: session.userId } });
  if (!(await verifyPassword(user.password_hash, parsed.data.current))) {
    return { error: "Your current password is wrong." };
  }

  await db().users.update({
    where: { id: user.id },
    data: {
      password_hash: await hashPassword(parsed.data.next),
      must_change_password: false,
      password_changed_at: new Date(),
    },
  });

  // Sign out every session (other browsers too), then start a fresh one here.
  await revokeAllSessions(user.id);
  const h = await headers();
  await createSession(user.id, { ip: clientIp(h), userAgent: h.get("user-agent") });
  redirect("/settings?password=changed");
}
