import "server-only";
import { z } from "zod";

const boolish = z
  .enum(["true", "false", "1", "0"])
  .transform((v) => v === "true" || v === "1");

const schema = z.object({
  DATABASE_URL: z.string().min(1),
  REDIS_URL: z.string().min(1),
  ADMIN_USERNAME: z.string().regex(/^[A-Za-z0-9._-]{3,64}$/, "3-64 chars: letters, digits, . _ -"),
  WORKER_API_URL: z.string().url(),
  INTERNAL_API_TOKEN: z.string().min(32, "INTERNAL_API_TOKEN must be at least 32 chars"),
  COOKIE_SECURE: boolish.default(true),
  TRUST_PROXY: boolish.default(false),
  SESSION_TTL_HOURS: z.coerce.number().int().min(1).max(24 * 30).default(168),
  MEDIA_ROOT: z.string().default("/data/media"),
  // Empty = webhooks disabled (the worker polls Apify instead).
  APIFY_WEBHOOK_SECRET: z.string().default(""),
});

export type Env = z.infer<typeof schema>;

let cached: Env | undefined;

/** Parsed lazily so `next build` works without runtime secrets. */
export function env(): Env {
  if (!cached) {
    const parsed = schema.safeParse(process.env);
    if (!parsed.success) {
      const issues = parsed.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`).join("; ");
      throw new Error(`Invalid environment: ${issues}`);
    }
    cached = parsed.data;
  }
  return cached;
}
