// Prisma is used for its typed client only. The schema is owned by Alembic in
// /worker and pulled from the database with `pnpm db:pull` (DECISIONS D-03).
// Never run `prisma migrate` here.
import { defineConfig, env } from "prisma/config";

export default defineConfig({
  schema: "prisma/schema.prisma",
  datasource: {
    url: env("DATABASE_URL"),
  },
});
