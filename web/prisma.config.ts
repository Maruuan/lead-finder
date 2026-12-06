import "dotenv/config";
import { defineConfig, env } from "prisma/config";

export default defineConfig({
  schema: "prisma/schema.prisma",
  migrations: { path: "prisma/migrations" },
  // Hosted Postgres (e.g. Neon via Vercel) gives a pooled URL for the app and a direct one for
  // migrations; prefer the direct one when present.
  datasource: { url: process.env.DATABASE_URL_UNPOOLED || env("DATABASE_URL") },
});
