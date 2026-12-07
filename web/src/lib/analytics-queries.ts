import "server-only";
import {
  costs, dealFunnel, inRange, perUnit, rate, readAnalyticsSettings, retention, timeToClose,
  type AnalyticsSettings, type DealRow, type Range,
} from "@/lib/analytics";
import { db } from "@/lib/db";
import type { Stage } from "@/lib/pipeline";

export async function loadAnalyticsSettings(): Promise<AnalyticsSettings> {
  const row = await db().setting.findUnique({ where: { key: "analytics" } });
  return readAnalyticsSettings(row?.value);
}

export async function earliestRecord(): Promise<Date | null> {
  const r = await db().clinic.aggregate({ _min: { createdAt: true } });
  return r._min.createdAt;
}

const n = (v: bigint | number | string | null | undefined) => Number(v ?? 0);

/** Job types whose external spend counts as research / remote / field cost. */
const RESEARCH_JOBS = ["import_clinics", "research_clinic", "research_clinics", "score_clinics"];
const REMOTE_JOBS = ["draft_outreach", "outreach_gate", "classify_reply"];
const FIELD_JOBS = ["plan_field_visits"];

async function spend(r: Range) {
  const rows = await db().$queryRaw<{ type: string | null; usd: string }[]>`
    SELECT j.type, coalesce(sum(coalesce(u.actual_usd, u.estimated_usd)), 0)::text AS usd
    FROM api_usage u LEFT JOIN jobs j ON j.id = u.job_id
    WHERE u.created_at >= ${r.from} AND u.created_at < ${r.to} GROUP BY j.type`;
  const by = (types: string[]) => rows.filter((x) => x.type && types.includes(x.type)).reduce((a, x) => a + Number(x.usd), 0);
  return { total: rows.reduce((a, x) => a + Number(x.usd), 0), research: by(RESEARCH_JOBS), remote: by(REMOTE_JOBS), field: by(FIELD_JOBS) };
}

async function research(r: Range, s: AnalyticsSettings) {
  const [row] = await db().$queryRaw<{ researched: bigint; dm: bigint; verified: bigint }[]>`
    WITH latest AS (
      SELECT DISTINCT ON (clinic_id) clinic_id, details FROM research_profiles
      WHERE created_at >= ${r.from} AND created_at < ${r.to} ORDER BY clinic_id, version DESC)
    SELECT count(*) AS researched,
      count(*) FILTER (WHERE (jsonb_typeof(details->'candidates') = 'array' AND jsonb_array_length(details->'candidates') > 0)
        OR EXISTS (SELECT 1 FROM contacts c WHERE c.clinic_id = latest.clinic_id AND c.role IS NOT NULL)) AS dm,
      count(*) FILTER (WHERE EXISTS (SELECT 1 FROM contact_points p WHERE p.clinic_id = latest.clinic_id AND p.verified_at IS NOT NULL)
        OR EXISTS (SELECT 1 FROM contacts c WHERE c.clinic_id = latest.clinic_id AND c.role_verified)) AS verified
    FROM latest`;
  const [hp] = await db().$queryRaw<{ c: bigint }[]>`
    SELECT count(*) AS c FROM (
      SELECT DISTINCT ON (clinic_id) clinic_id, total, computed_at FROM lead_scores
      WHERE computed_at < ${r.to} ORDER BY clinic_id, computed_at DESC) s
    WHERE s.total >= ${s.high_priority_min_score} AND s.computed_at >= ${r.from}`;
  return { researched: n(row?.researched), dmIdentified: n(row?.dm), verified: n(row?.verified), highPriority: n(hp?.c) };
}

async function field(r: Range) {
  const rows = await db().$queryRaw<{ outcome: string | null; g: number; visits: bigint; days: bigint }[]>`
    SELECT outcome::text, GROUPING(outcome) AS g, count(*) AS visits, count(DISTINCT (planned_for, assigned_to)) AS days FROM field_visits
    WHERE status = 'done' AND coalesce(planned_for, updated_at::date) >= ${r.from}::date AND coalesce(planned_for, updated_at::date) < ${r.to}::timestamptz
    GROUP BY GROUPING SETS ((outcome), ())`;
  const total = rows.find((x) => Number(x.g) === 1);
  const groups = rows.filter((x) => Number(x.g) === 0 && x.outcome);
  const by = (o: string) => n(groups.find((x) => x.outcome === o)?.visits);
  const perms = await db().permission.groupBy({ by: ["method"], where: { obtainedAt: { gte: r.from, lt: r.to } }, _count: true });
  return {
    visits: n(total?.visits),
    fieldDays: n(total?.days),
    outcomes: Object.fromEntries(groups.map((x) => [x.outcome!, n(x.visits)])) as Record<string, number>,
    rightPerson: by("decision_maker_met") + by("referred_to_marketing") + by("permission_obtained"),
    permissionsAtVisits: by("permission_obtained"),
    permissionsByMethod: Object.fromEntries(perms.map((p) => [p.method, p._count])) as Record<string, number>,
  };
}

async function remote(r: Range) {
  const [row] = await db().$queryRaw<{ sent: bigint; clinics: bigint; replied: bigint; positive: bigint; unsub: bigint; drafted: bigint; blocked: bigint }[]>`
    WITH sent AS (SELECT id, clinic_id FROM outreach_messages WHERE sent_at >= ${r.from} AND sent_at < ${r.to})
    SELECT (SELECT count(*) FROM sent) AS sent, (SELECT count(DISTINCT clinic_id) FROM sent) AS clinics,
      (SELECT count(DISTINCT i.outreach_message_id) FROM interactions i JOIN sent ON sent.id = i.outreach_message_id WHERE i.direction = 'in') AS replied,
      (SELECT count(DISTINCT i.outreach_message_id) FROM interactions i JOIN sent ON sent.id = i.outreach_message_id
        WHERE i.direction = 'in' AND i.classification IN ('interested', 'info_request', 'referral_to_marketing')) AS positive,
      (SELECT count(DISTINCT i.outreach_message_id) FROM interactions i JOIN sent ON sent.id = i.outreach_message_id
        WHERE i.direction = 'in' AND i.classification = 'unsubscribe') AS unsub,
      (SELECT count(*) FROM outreach_messages WHERE created_at >= ${r.from} AND created_at < ${r.to}) AS drafted,
      (SELECT count(*) FROM outreach_messages WHERE state = 'blocked' AND updated_at >= ${r.from} AND updated_at < ${r.to}) AS blocked`;
  return { sent: n(row?.sent), clinics: n(row?.clinics), replied: n(row?.replied), positive: n(row?.positive), unsubscribed: n(row?.unsub), drafted: n(row?.drafted), blocked: n(row?.blocked) };
}

export async function loadDeals(): Promise<DealRow[]> {
  const rows = await db().opportunity.findMany({
    select: { id: true, sourceChannel: true, stage: true, createdAt: true, retainerEndedAt: true, stageHistory: { select: { toStage: true, changedAt: true }, orderBy: { changedAt: "asc" } } },
  });
  return rows.map((o) => ({
    id: String(o.id), channel: o.sourceChannel, stage: o.stage as Stage, createdAt: o.createdAt, retainerEndedAt: o.retainerEndedAt,
    stages: o.stageHistory.map((h) => h.toStage as Stage),
    wonAt: o.stage === "won" ? (o.stageHistory.filter((h) => h.toStage === "won").at(-1)?.changedAt ?? o.createdAt) : null,
  }));
}

export type Analytics = Awaited<ReturnType<typeof loadAnalytics>>;

export async function loadAnalytics(r: Range, s: AnalyticsSettings, now = new Date()) {
  const [usd, res, fld, rem, deals] = await Promise.all([spend(r), research(r, s), field(r), remote(r), loadDeals()]);
  const cohort = deals.filter((d) => inRange(d.createdAt, r));
  const wonInPeriod = deals.filter((d) => d.stage === "won" && inRange(d.wonAt, r));
  const c = costs({ toolUsd: usd.total, visits: fld.visits, fieldDays: fld.fieldDays, months: r.months, s });
  const fieldVisitCost = fld.visits * s.field_cost_per_visit_egp + fld.fieldDays * s.field_cost_per_day_egp + usd.field * s.usd_to_egp;
  const byChannel = (ch: DealRow["channel"]) => ({
    funnel: dealFunnel(cohort.filter((d) => d.channel === ch)),
    wonInPeriod: wonInPeriod.filter((d) => d.channel === ch).length,
  });
  return {
    spend: usd,
    costs: c,
    research: {
      researched: res.researched,
      costPerClinic: perUnit(usd.research * s.usd_to_egp, res.researched),
      dmRate: rate(res.dmIdentified, res.researched),
      verifiedRate: rate(res.verified, res.researched),
      highPriority: res.highPriority,
    },
    field: {
      ...fld,
      costPerVisit: c.fieldCostKnown ? perUnit(fieldVisitCost, fld.visits) : null,
      accessRate: rate(fld.rightPerson, fld.visits),
      permissionRate: rate(fld.permissionsAtVisits, fld.visits),
      ...byChannel("field"),
    },
    remote: { ...rem, replyRate: rate(rem.replied, rem.sent), positiveRate: rate(rem.positive, rem.sent), ...byChannel("remote") },
    inbound: byChannel("inbound"),
    all: {
      funnel: dealFunnel(cohort),
      wonInPeriod: wonInPeriod.length,
      cac: perUnit(c.totalEgp, wonInPeriod.length),
      timeToClose: timeToClose(deals, r),
      retention: retention(deals, now < r.to ? now : r.to, s.retention_days),
      activeClients: deals.filter((d) => d.stage === "won" && !d.retainerEndedAt).length,
    },
  };
}
