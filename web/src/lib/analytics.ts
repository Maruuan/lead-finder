/**
 * M6 analytics: KPI definitions and the arithmetic behind them (pure, unit-tested).
 * Database reads live in analytics-queries.ts. Definitions are written out in docs/DECISIONS.md (D-72+).
 */
import { z } from "zod";
import type { Stage } from "./pipeline";

// ---------- periods ----------
export const PERIODS = { month: "This month", last_month: "Last month", d90: "Last 90 days", all: "All time" } as const;
export type PeriodKey = keyof typeof PERIODS;
export type Range = { key: PeriodKey; from: Date; to: Date; months: number; label: string };

const DAY = 86_400_000;
const MONTH_DAYS = 365.25 / 12;

/** `earliest` = first record in the database (used for "all time"). Ranges are [from, to). */
export function periodRange(key: string, now: Date, earliest?: Date | null): Range {
  const k: PeriodKey = key in PERIODS ? (key as PeriodKey) : "month";
  const y = now.getUTCFullYear();
  const m = now.getUTCMonth();
  const end = new Date(now.getTime() + 1);
  if (k === "month") return { key: k, from: new Date(Date.UTC(y, m, 1)), to: end, months: 1, label: PERIODS[k] };
  if (k === "last_month") return { key: k, from: new Date(Date.UTC(y, m - 1, 1)), to: new Date(Date.UTC(y, m, 1)), months: 1, label: PERIODS[k] };
  if (k === "d90") return { key: k, from: new Date(now.getTime() - 90 * DAY), to: end, months: 90 / MONTH_DAYS, label: PERIODS[k] };
  const from = earliest ?? new Date(Date.UTC(y, m, 1));
  return { key: k, from, to: end, months: Math.max(1, Math.ceil((now.getTime() - from.getTime()) / DAY / MONTH_DAYS)), label: PERIODS[k] };
}

// ---------- rates ----------
export type Rate = { n: number; d: number; pct: number | null; fewData: boolean };
/** Below this many cases a rate is shown but marked "too few to judge". */
export const MIN_SAMPLE = 10;
export function rate(n: number, d: number): Rate {
  return { n, d, pct: d > 0 ? Math.round((n / d) * 1000) / 10 : null, fewData: d < MIN_SAMPLE };
}

export function median(xs: number[]): number | null {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const mid = Math.floor(s.length / 2);
  return s.length % 2 ? s[mid]! : (s[mid - 1]! + s[mid]!) / 2;
}

// ---------- deals ----------
const RANK: Record<Stage, number> = { qualified: 0, meeting: 1, audit: 2, proposal: 3, negotiation: 4, won: 5, lost: -1 };

export type DealRow = {
  id: string;
  channel: "remote" | "field" | "inbound";
  stage: Stage;
  createdAt: Date;
  stages: Stage[]; // every stage in the history (incl. the first one)
  wonAt: Date | null;
  retainerEndedAt: Date | null;
};

/** A deal "reached" a stage if any stage at or after it appears in its history (so a deal that skipped
 *  straight to proposal also counts as having had the meeting). Lost never counts as progress. */
export function reached(d: Pick<DealRow, "stages" | "stage">, target: Stage): boolean {
  const all = [...d.stages, d.stage];
  return all.some((s) => s !== "lost" && RANK[s] >= RANK[target]);
}

export type DealFunnel = { opened: number; meeting: Rate; proposal: Rate; won: number; lost: number; open: number; closeRate: Rate };
/** Cohort funnel: deals opened in the period, followed to today. */
export function dealFunnel(deals: Pick<DealRow, "stages" | "stage">[]): DealFunnel {
  const meeting = deals.filter((d) => reached(d, "meeting")).length;
  const proposal = deals.filter((d) => reached(d, "proposal")).length;
  const won = deals.filter((d) => d.stage === "won").length;
  const lost = deals.filter((d) => d.stage === "lost").length;
  return {
    opened: deals.length,
    meeting: rate(meeting, deals.length),
    proposal: rate(proposal, meeting),
    won, lost, open: deals.length - won - lost,
    closeRate: rate(won, won + lost),
  };
}

export const inRange = (t: Date | null, r: Pick<Range, "from" | "to">) => t != null && t >= r.from && t < r.to;

/** Days from opening the deal to winning it, for deals won in the period. */
export function timeToClose(deals: DealRow[], r: Pick<Range, "from" | "to">) {
  const days = deals.filter((d) => d.stage === "won" && inRange(d.wonAt, r)).map((d) => Math.max(0, Math.round((d.wonAt!.getTime() - d.createdAt.getTime()) / DAY)));
  return { n: days.length, medianDays: median(days), averageDays: days.length ? Math.round(days.reduce((a, b) => a + b, 0) / days.length) : null };
}

/** Of clients won at least `days` ago (as of `asOf`), how many still had their retainer `days` after winning. */
export function retention(deals: DealRow[], asOf: Date, days: number): Rate {
  const eligible = deals.filter((d) => d.stage === "won" && d.wonAt && d.wonAt.getTime() + days * DAY <= asOf.getTime());
  const kept = eligible.filter((d) => !d.retainerEndedAt || d.retainerEndedAt.getTime() > d.wonAt!.getTime() + days * DAY);
  return rate(kept.length, eligible.length);
}

// ---------- costs ----------
export type CostInput = { toolUsd: number; visits: number; fieldDays: number; months: number; s: AnalyticsSettings };
export type Costs = { toolsEgp: number; fieldEgp: number; otherEgp: number; totalEgp: number; fieldCostKnown: boolean };
export function costs({ toolUsd, visits, fieldDays, months, s }: CostInput): Costs {
  const toolsEgp = toolUsd * s.usd_to_egp;
  const fieldEgp = visits * s.field_cost_per_visit_egp + fieldDays * s.field_cost_per_day_egp;
  const otherEgp = months * s.other_costs_egp_per_month;
  return {
    toolsEgp, fieldEgp, otherEgp, totalEgp: toolsEgp + fieldEgp + otherEgp,
    fieldCostKnown: s.field_cost_per_visit_egp > 0 || s.field_cost_per_day_egp > 0,
  };
}
export const perUnit = (total: number, count: number): number | null => (count > 0 ? total / count : null);

// ---------- settings (cost assumptions + pilot targets) ----------
const num = (max: number) => z.coerce.number().min(0).max(max);
const FIELDS = {
  usd_to_egp: z.coerce.number().min(1).max(10_000),
  field_cost_per_visit_egp: num(1_000_000),
  field_cost_per_day_egp: num(1_000_000),
  other_costs_egp_per_month: num(100_000_000),
  high_priority_min_score: z.coerce.number().int().min(0).max(100),
  retention_days: z.coerce.number().int().min(7).max(3650),
  target_researched: z.coerce.number().int().min(0).max(100_000),
  target_high_priority_min: z.coerce.number().int().min(0).max(100_000),
  target_high_priority_max: z.coerce.number().int().min(0).max(100_000),
  target_visits: z.coerce.number().int().min(0).max(100_000),
  target_clients: z.coerce.number().int().min(0).max(100_000),
};
export const analyticsSettingsSchema = z.object(FIELDS).refine((v) => v.target_high_priority_max >= v.target_high_priority_min, { path: ["target_high_priority_max"], message: "Must be at least the minimum." });
export type AnalyticsSettings = z.infer<typeof analyticsSettingsSchema>;

/** Defaults from the plan's pilot table (section 8). Costs start at 0 = "not entered yet". */
export const ANALYTICS_DEFAULTS: AnalyticsSettings = {
  usd_to_egp: 50,
  field_cost_per_visit_egp: 0,
  field_cost_per_day_egp: 0,
  other_costs_egp_per_month: 0,
  high_priority_min_score: 60,
  retention_days: 90,
  target_researched: 300,
  target_high_priority_min: 40,
  target_high_priority_max: 60,
  target_visits: 20,
  target_clients: 5,
};

/** Stored JSON → settings; anything missing or invalid falls back to the default for that field. */
export function readAnalyticsSettings(value: unknown): AnalyticsSettings {
  const v = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  const out = { ...ANALYTICS_DEFAULTS };
  for (const k of Object.keys(ANALYTICS_DEFAULTS) as (keyof AnalyticsSettings)[]) {
    const one = FIELDS[k].safeParse(v[k]);
    if (one.success && v[k] !== null && v[k] !== "") (out as Record<string, number>)[k] = one.data;
  }
  return out;
}

/** A monthly target scaled to the period (e.g. 20 visits/month over 90 days ≈ 59). */
export const scaledTarget = (perMonth: number, months: number) => Math.round(perMonth * months);

// ---------- formatting ----------
export const egp = (n: number | null) => (n == null ? "—" : `${Math.round(n).toLocaleString("en-US")} EGP`);
export const pctText = (r: Rate) => (r.pct == null ? "—" : `${r.pct}%`);
