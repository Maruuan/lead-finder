import "server-only";
import { db } from "@/lib/db";

export async function getSetting<T>(key: string, fallback: T): Promise<T> {
  const row = await db().setting.findUnique({ where: { key } });
  return (row?.value as T | undefined) ?? fallback;
}

export type Budget = { monthly_cap_usd: number; per_job_cap_usd: number; confirm_above_usd: number };

export async function getBudget(): Promise<Budget> {
  const b = await getSetting<Partial<Budget>>("budget", {});
  return { monthly_cap_usd: b.monthly_cap_usd ?? 50, per_job_cap_usd: b.per_job_cap_usd ?? 5, confirm_above_usd: b.confirm_above_usd ?? 1 };
}

export type AnalyzePrices = { profileUsd: number; postUsd: number; overheadUsd: number };

export async function analyzePrices(): Promise<AnalyzePrices> {
  const p = await getSetting<{ per_1k?: { profile?: number; post?: number } }>("apify_prices", {});
  return { profileUsd: (p.per_1k?.profile ?? 2.6) / 1000, postUsd: (p.per_1k?.post ?? 2.7) / 1000, overheadUsd: 0.02 };
}

/** Must match worker/app/jobs/analyze_account.py::estimate_usd. */
export function estimateAnalyze(p: AnalyzePrices, maxPosts: number): number {
  return p.profileUsd + p.postUsd * maxPosts + p.overheadUsd;
}

export async function estimateAnalyzeUsd(maxPosts: number): Promise<number> {
  return estimateAnalyze(await analyzePrices(), maxPosts);
}

export async function cacheWindowDays(): Promise<number> {
  return Number(await getSetting("cache_window_days", 7));
}
