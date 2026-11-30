# web

Next.js 16 (App Router, TypeScript strict), Tailwind 4, shadcn/ui (Base UI).
See the root [README](../README.md) for setup and commands.

- `src/proxy.ts`: quick cookie check on every request (Next.js 16's renamed middleware).
- `src/lib/auth/`: sessions, Argon2id, login rate limit, data access layer (`dal.ts`).
- `prisma/schema.prisma`: **generated** from the database with `pnpm db:pull`.
  Alembic in `/worker` owns the schema; never run `prisma migrate` here.
