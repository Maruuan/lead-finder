import "server-only";
import { db } from "@/lib/db";

export function monthStart(d = new Date()): Date {
  return new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1));
}

export async function spendByProviderThisMonth() {
  const rows = await db().apiUsage.groupBy({
    by: ["provider"],
    where: { createdAt: { gte: monthStart() } },
    _sum: { estimatedUsd: true, actualUsd: true },
    _count: { _all: true },
  });
  return rows.map((r) => ({
    provider: r.provider,
    calls: r._count._all,
    estimatedUsd: Number(r._sum.estimatedUsd ?? 0),
    actualUsd: r._sum.actualUsd == null ? null : Number(r._sum.actualUsd),
  }));
}

export async function monthlyBudgetUsd(): Promise<number | null> {
  const s = await db().setting.findUnique({ where: { key: "budget" } });
  const v = s?.value as { monthly_cap_usd?: number } | undefined;
  return typeof v?.monthly_cap_usd === "number" ? v.monthly_cap_usd : null;
}

export function recentJobs(take = 20) {
  return db().job.findMany({ orderBy: { createdAt: "desc" }, take, where: { parentId: null } });
}

export const usd = (n: number) => `$${n.toFixed(n > 0 && n < 1 ? 3 : 2)}`;
