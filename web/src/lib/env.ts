import "server-only";
import { z } from "zod";

const schema = z.object({
  DATABASE_URL: z.string().min(1),
  REDIS_URL: z.string().min(1).default("redis://redis:6379/0"),
  WORKER_API_URL: z.string().url().default("http://worker-api:8000"),
  // Secure cookies need HTTPS. Browsers treat http://localhost as secure, so the
  // default works locally too; set COOKIE_SECURE=false only for plain-HTTP hosts.
  COOKIE_SECURE: z
    .enum(["true", "false"])
    .default("true")
    .transform((v) => v === "true"),
  SESSION_TTL_DAYS: z.coerce.number().int().min(1).max(90).default(7),
  // true when running behind caddy (VPS): trust X-Forwarded-For for the client IP.
  TRUST_PROXY: z
    .enum(["true", "false"])
    .default("false")
    .transform((v) => v === "true"),
});

export type Env = z.infer<typeof schema>;

let cached: Env | undefined;

/** Parsed lazily so `next build` works without runtime secrets. */
export function env(): Env {
  cached ??= schema.parse(process.env);
  return cached;
}
