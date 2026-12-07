import { describe, expect, it } from "vitest";
import {
  ANALYTICS_DEFAULTS, analyticsSettingsSchema, costs, dealFunnel, median, perUnit, periodRange, rate, reached,
  readAnalyticsSettings, retention, scaledTarget, timeToClose, type DealRow,
} from "./analytics";

const d = (s: string) => new Date(`${s}T12:00:00Z`);
const deal = (p: Partial<DealRow>): DealRow => ({ id: "1", channel: "field", stage: "qualified", createdAt: d("2026-11-01"), stages: ["qualified"], wonAt: null, retainerEndedAt: null, ...p });

describe("periodRange", () => {
  const now = d("2026-12-07");
  it("this month, last month (crossing a year), 90 days, all time", () => {
    const m = periodRange("month", now);
    expect(m.from.toISOString()).toBe("2026-12-01T00:00:00.000Z");
    expect(m.months).toBe(1);
    const lm = periodRange("last_month", new Date("2027-01-10T00:00:00Z"));
    expect([lm.from.toISOString(), lm.to.toISOString()]).toEqual(["2026-12-01T00:00:00.000Z", "2027-01-01T00:00:00.000Z"]);
    expect(periodRange("d90", now).months).toBeCloseTo(2.96, 1);
    expect(periodRange("all", now, d("2026-09-15")).months).toBe(3);
    expect(periodRange("bogus", now).key).toBe("month");
  });
});

describe("rate / median / perUnit", () => {
  it("rounds to one decimal, flags small samples, handles zero", () => {
    expect(rate(1, 3)).toEqual({ n: 1, d: 3, pct: 33.3, fewData: true });
    expect(rate(5, 20).fewData).toBe(false);
    expect(rate(0, 0).pct).toBeNull();
    expect(median([5, 1, 3])).toBe(3);
    expect(median([1, 2, 3, 10])).toBe(2.5);
    expect(median([])).toBeNull();
    expect(perUnit(100, 0)).toBeNull();
    expect(perUnit(100, 4)).toBe(25);
  });
});

describe("deal funnel", () => {
  it("counts a stage as reached when any later stage appears; lost isn't progress", () => {
    expect(reached({ stage: "proposal", stages: ["qualified", "proposal"] }, "meeting")).toBe(true);
    expect(reached({ stage: "lost", stages: ["qualified", "lost"] }, "meeting")).toBe(false);
    expect(reached({ stage: "lost", stages: ["qualified", "meeting", "lost"] }, "meeting")).toBe(true);
    expect(reached({ stage: "won", stages: ["qualified", "won"] }, "proposal")).toBe(true);
  });
  it("cohort conversion: meeting of opened, proposal of meetings, close rate of decided", () => {
    const f = dealFunnel([
      deal({ stages: ["qualified"] }),
      deal({ stage: "lost", stages: ["qualified", "lost"] }),
      deal({ stage: "meeting", stages: ["qualified", "meeting"] }),
      deal({ stage: "won", stages: ["qualified", "meeting", "proposal", "won"] }),
    ]);
    expect(f.opened).toBe(4);
    expect([f.meeting.n, f.meeting.d]).toEqual([2, 4]);
    expect([f.proposal.n, f.proposal.d]).toEqual([1, 2]);
    expect([f.won, f.lost, f.open]).toEqual([1, 1, 2]);
    expect(f.closeRate.pct).toBe(50);
  });
});

describe("time to close and retention", () => {
  const r = { from: d("2026-12-01"), to: d("2026-12-31") };
  it("uses only deals won in the period", () => {
    const t = timeToClose([
      deal({ stage: "won", createdAt: d("2026-11-01"), wonAt: d("2026-12-01") }),
      deal({ stage: "won", createdAt: d("2026-12-01"), wonAt: d("2026-12-11") }),
      deal({ stage: "won", createdAt: d("2026-01-01"), wonAt: d("2026-02-01") }),
    ], r);
    expect(t).toEqual({ n: 2, medianDays: 20, averageDays: 20 });
  });
  it("only clients old enough count; an end after the checkpoint still counts as retained", () => {
    const asOf = d("2026-12-07");
    const ret = retention([
      deal({ stage: "won", wonAt: d("2026-08-01") }),
      deal({ stage: "won", wonAt: d("2026-08-01"), retainerEndedAt: d("2026-09-01") }),
      deal({ stage: "won", wonAt: d("2026-07-01"), retainerEndedAt: d("2026-11-30") }),
      deal({ stage: "won", wonAt: d("2026-11-20") }),
      deal({ stage: "lost" }),
    ], asOf, 90);
    expect([ret.n, ret.d]).toEqual([2, 3]);
  });
});

describe("costs and settings", () => {
  it("adds tools (converted), field and prorated other costs", () => {
    const s = { ...ANALYTICS_DEFAULTS, usd_to_egp: 50, field_cost_per_visit_egp: 100, field_cost_per_day_egp: 400, other_costs_egp_per_month: 3000 };
    const c = costs({ toolUsd: 2, visits: 6, fieldDays: 2, months: 2, s });
    expect(c).toEqual({ toolsEgp: 100, fieldEgp: 1400, otherEgp: 6000, totalEgp: 7500, fieldCostKnown: true });
    expect(costs({ toolUsd: 0, visits: 3, fieldDays: 1, months: 1, s: ANALYTICS_DEFAULTS }).fieldCostKnown).toBe(false);
  });
  it("reads stored settings field by field, falling back on bad values", () => {
    expect(readAnalyticsSettings(null)).toEqual(ANALYTICS_DEFAULTS);
    const s = readAnalyticsSettings({ usd_to_egp: "48.5", target_visits: -3, retention_days: "abc", target_clients: 8 });
    expect([s.usd_to_egp, s.target_visits, s.retention_days, s.target_clients]).toEqual([48.5, 20, 90, 8]);
  });
  it("validates the form", () => {
    const form = Object.fromEntries(Object.entries(ANALYTICS_DEFAULTS).map(([k, v]) => [k, String(v)]));
    expect(analyticsSettingsSchema.safeParse(form).success).toBe(true);
    expect(analyticsSettingsSchema.safeParse({ ...form, target_high_priority_max: "10" }).success).toBe(false);
    expect(analyticsSettingsSchema.safeParse({ ...form, usd_to_egp: "0" }).success).toBe(false);
    expect(analyticsSettingsSchema.safeParse({ ...form, field_cost_per_visit_egp: "-5" }).success).toBe(false);
    expect(scaledTarget(20, 2.96)).toBe(59);
  });
});
