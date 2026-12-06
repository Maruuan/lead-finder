import "server-only";
import { z } from "zod";

const boolish = z
  .enum(["true", "false", "1", "0"])
  .transform((v) => v === "true" || v === "1");

const schema = z
  .object({
  // DEMO_MODE: website only (e.g. on Vercel) with fictional data; no worker, no Redis, no scraping.
  DEMO_MODE: boolish.default(false),
  DATABASE_URL: z.string().min(1),
  REDIS_URL: z.string().default(""),
  ADMIN_USERNAME: z.string().regex(/^[A-Za-z0-9._-]{3,64}$/, "3-64 chars: letters, digits, . _ -").default("admin"),
  // Optional: set your own first password (e.g. in Vercel settings) instead of a generated one printed to logs.
  ADMIN_INITIAL_PASSWORD: z.string().min(12, "ADMIN_INITIAL_PASSWORD must be at least 12 chars").optional(),
  WORKER_API_URL: z.string().default(""),
  INTERNAL_API_TOKEN: z.string().default(""),
  COOKIE_SECURE: boolish.default(true),
  TRUST_PROXY: boolish.default(false),
  SESSION_TTL_HOURS: z.coerce.number().int().min(1).max(24 * 30).default(168),
  MEDIA_ROOT: z.string().default("/data/media"),
  // Empty = webhooks disabled (the worker polls Apify instead).
  APIFY_WEBHOOK_SECRET: z.string().default(""),
  })
  .superRefine((v, ctx) => {
    if (v.DEMO_MODE) return;
    if (!v.REDIS_URL) ctx.addIssue({ code: "custom", path: ["REDIS_URL"], message: "required (or set DEMO_MODE=true)" });
    if (!/^https?:\/\//.test(v.WORKER_API_URL)) ctx.addIssue({ code: "custom", path: ["WORKER_API_URL"], message: "must be a URL" });
    if (v.INTERNAL_API_TOKEN.length < 32) ctx.addIssue({ code: "custom", path: ["INTERNAL_API_TOKEN"], message: "at least 32 chars" });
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

export const isDemo = (): boolean => env().DEMO_MODE;
export const DEMO_MESSAGE = "Not available in the online demo: background jobs (imports, scraping) run only in the full app on your computer or server.";
