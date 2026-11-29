import "server-only";
import { db } from "@/lib/db";

export function monthStart(d = new Date()): Date {
  return new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1));
}

type SpendRow = { provider: string; calls: bigint; estimated: string; actual: string | null; spend: string };

/** `spendUsd` = per-row actual when known, else estimate (same rule as the worker's monthly cap). */
export async function spendByProviderThisMonth() {
  const rows = await db().$queryRaw<SpendRow[]>`
    SELECT provider, count(*) AS calls,
           coalesce(sum(estimated_usd), 0)::text AS estimated,
           sum(actual_usd)::text AS actual,
           coalesce(sum(coalesce(actual_usd, estimated_usd)), 0)::text AS spend
    FROM api_usage WHERE created_at >= ${monthStart()} GROUP BY provider ORDER BY provider`;
  return rows.map((r) => ({
    provider: r.provider,
    calls: Number(r.calls),
    estimatedUsd: Number(r.estimated),
    actualUsd: r.actual == null ? null : Number(r.actual),
    spendUsd: Number(r.spend),
  }));
}

export async function monthSpendUsd(): Promise<number> {
  const rows = await spendByProviderThisMonth();
  return rows.reduce((s, r) => s + r.spendUsd, 0);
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
