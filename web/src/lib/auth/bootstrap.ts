import "server-only";
import { db } from "@/lib/db";
import { env } from "@/lib/env";
import { log } from "@/lib/log";
import { generatePassword, hashPassword } from "@/lib/auth/password";
import { SETTINGS_DEFAULTS } from "@/lib/settings-defaults";

const BOOTSTRAP_LOCK_KEY = 7_243_001; // arbitrary, app-wide advisory lock id

/**
 * First start: create the single admin with a random 24-char password, printed ONCE.
 * Only the argon2id hash is stored. Guarded by a transaction-scoped advisory lock so
 * concurrent starts can't create two users or print two passwords.
 */
export async function ensureAdminUser(): Promise<void> {
  const username = env().ADMIN_USERNAME.toLowerCase();
  let password: string | null = null;

  await db().$transaction(async (tx) => {
    await tx.$executeRaw`SELECT pg_advisory_xact_lock(${BOOTSTRAP_LOCK_KEY})`;
    if ((await tx.user.count()) > 0) return;
    const chosen = env().ADMIN_INITIAL_PASSWORD;
    password = chosen ?? generatePassword(24);
    await tx.user.create({
      data: { username, passwordHash: await hashPassword(password), mustChangePassword: true },
    });
    if (chosen) password = null; // the owner chose it: never print it
  });

  if (password) {
    // Intentionally bypasses the redacting logger: this is the one-time handover.
    console.log(
      [
        "",
        "================================================================",
        " IG Lead Finder — admin account created (shown only this once)",
        `   username: ${username}`,
        `   password: ${password}`,
        " Log in and change it under Settings → Password.",
        "================================================================",
        "",
      ].join("\n"),
    );
  }
}

export async function ensureDefaultSettings(): Promise<void> {
  const rows = Object.entries(SETTINGS_DEFAULTS).map(([key, value]) => ({ key, value: value as object }));
  const res = await db().setting.createMany({ data: rows, skipDuplicates: true });
  if (res.count > 0) log.info("settings: inserted defaults", { count: res.count });
}

export async function bootstrap(): Promise<void> {
  for (let attempt = 1; attempt <= 10; attempt++) {
    try {
      await ensureAdminUser();
      await ensureDefaultSettings();
      return;
    } catch (e) {
      log.warn("bootstrap failed, retrying", { attempt, err: String(e) });
      await new Promise((r) => setTimeout(r, Math.min(1000 * 2 ** attempt, 15000)));
    }
  }
  throw new Error("bootstrap: giving up after 10 attempts");
}

/** Startup entry: never keep serving in a broken state; exit so the platform restarts the process. */
export async function bootstrapOrExit(): Promise<void> {
  try {
    await bootstrap();
  } catch (e) {
    log.error("startup failed, exiting for restart", { err: String(e) });
    process.exit(1);
  }
}
