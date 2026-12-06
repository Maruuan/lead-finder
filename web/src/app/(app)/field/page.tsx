import Link from "next/link";
import { EmptyState, PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { isDemo } from "@/lib/env";
import { OUTCOMES, routeLink, type Outcome } from "@/lib/visit-outcome";
import { PlanForm } from "./forms";

type Brief = { branch?: { address?: string | null; area?: string | null; city?: string | null; lat?: number | null; lng?: number | null }; score?: { total: number; band: string } | null; route_stop?: number };
const iso = (d: Date) => d.toISOString().slice(0, 10);

export default async function FieldPage() {
  await requireUser();
  const today = new Date(`${iso(new Date())}T00:00:00Z`);
  const tomorrow = iso(new Date(today.getTime() + 86400000));
  const [planned, followUps, recent, cities, areas, permCount] = await Promise.all([
    db().fieldVisit.findMany({ where: { status: "planned" }, orderBy: [{ plannedFor: "asc" }, { routeCluster: "asc" }, { id: "asc" }], include: { clinic: { select: { name: true } } }, take: 200 }),
    db().fieldVisit.findMany({
      where: { status: "done", followUpOn: { lte: new Date(today.getTime() + 7 * 86400000) }, clinic: { status: { notIn: ["closed", "client"] } } },
      orderBy: { followUpOn: "asc" }, include: { clinic: { select: { name: true } } }, take: 30,
    }),
    db().fieldVisit.findMany({ where: { status: "done" }, orderBy: { updatedAt: "desc" }, include: { clinic: { select: { name: true } } }, take: 10 }),
    db().branch.groupBy({ by: ["city"], where: { city: { not: null } }, _count: { _all: true }, orderBy: { _count: { city: "desc" } }, take: 40 }),
    db().branch.groupBy({ by: ["area"], where: { area: { not: null } }, _count: { _all: true }, orderBy: { _count: { area: "desc" } }, take: 80 }),
    db().permission.count({ where: { method: "field_visit", status: "active" } }),
  ]);

  // group planned visits: day → route
  const days = new Map<string, Map<string, typeof planned>>();
  for (const v of planned) {
    const day = v.plannedFor ? iso(v.plannedFor) : "Unscheduled";
    const route = v.routeCluster ?? "Route";
    if (!days.has(day)) days.set(day, new Map());
    const r = days.get(day)!;
    if (!r.has(route)) r.set(route, []);
    r.get(route)!.push(v);
  }

  return (
    <>
      <PageHeader title="Field operations" description={`${planned.length} planned visit${planned.length === 1 ? "" : "s"} · ${followUps.length} follow-up${followUps.length === 1 ? "" : "s"} due this week · ${permCount} active permission${permCount === 1 ? "" : "s"} from visits`} />
      {!isDemo() && <PlanForm cities={cities.map((c) => c.city!).filter(Boolean)} areas={areas.map((a) => a.area!).filter(Boolean)} defaultDay={tomorrow} />}
      <p className="mt-2 text-xs text-muted-foreground">
        Picks the highest-scoring clinics in the area (follow-ups that are due come first), skips do-not-contact clinics, clinics already planned and
        clinics visited in the last 3 weeks, groups them into one route per area, and writes a brief for each visit with the local AI.
      </p>

      <section className="mt-6 space-y-6" aria-label="Planned visits">
        {days.size === 0 && <EmptyState title="No visits planned">Plan a day above, or use “Plan a visit” on a clinic page.</EmptyState>}
        {[...days.entries()].map(([day, routes]) => (
          <div key={day}>
            <h2 className="mb-2 text-sm font-semibold">{day === iso(today) ? `Today · ${day}` : day}</h2>
            <div className="grid gap-3 lg:grid-cols-2">
              {[...routes.entries()].map(([route, visits]) => {
                const stops = visits.map((v) => (v.briefSnapshot ?? {}) as Brief).map((b) => ({
                  lat: b.branch?.lat ?? null, lng: b.branch?.lng ?? null, address: [b.branch?.address, b.branch?.area, b.branch?.city].filter(Boolean).join(", "),
                }));
                const link = routeLink(stops);
                return (
                  <div key={route} className="rounded-lg border bg-card p-4">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <p className="font-medium">{route.split(" · ").slice(1).join(" · ") || route}</p>
                      {link && <a className="text-sm underline" href={link} target="_blank" rel="noopener noreferrer">Route in Google Maps</a>}
                    </div>
                    <ol className="divide-y text-sm">
                      {visits.map((v, i) => {
                        const b = (v.briefSnapshot ?? {}) as Brief;
                        return (
                          <li key={String(v.id)} className="flex items-center justify-between gap-2 py-2">
                            <Link href={`/field/${v.id}`} className="flex min-h-9 items-center gap-2 underline-offset-4 hover:underline">
                              <span className="text-muted-foreground tabular-nums">{b.route_stop ?? i + 1}.</span>{v.clinic.name}
                            </Link>
                            <span className="text-xs text-muted-foreground">{b.score ? `${b.score.total} · ${b.score.band}` : "not scored"}</span>
                          </li>
                        );
                      })}
                    </ol>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </section>

      <div className="mt-8 grid gap-4 lg:grid-cols-2">
        <section className="rounded-lg border p-4">
          <h2 className="mb-2 font-semibold">Follow-ups due (next 7 days)</h2>
          {followUps.length === 0 ? <p className="text-sm text-muted-foreground">None.</p> : (
            <ul className="divide-y text-sm">
              {followUps.map((v) => (
                <li key={String(v.id)} className="flex flex-wrap justify-between gap-2 py-2">
                  <Link className="underline" href={`/clinics/${v.clinicId}`}>{v.clinic.name}</Link>
                  <span className="text-muted-foreground">{v.followUpOn ? iso(v.followUpOn) : ""} · {v.nextAction ?? OUTCOMES[v.outcome as Outcome] ?? ""}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="rounded-lg border p-4">
          <h2 className="mb-2 font-semibold">Recent outcomes</h2>
          {recent.length === 0 ? <p className="text-sm text-muted-foreground">No completed visits yet.</p> : (
            <ul className="divide-y text-sm">
              {recent.map((v) => (
                <li key={String(v.id)} className="flex flex-wrap justify-between gap-2 py-2">
                  <Link className="underline" href={`/field/${v.id}`}>{v.clinic.name}</Link>
                  <Badge tone={v.outcome === "permission_obtained" || v.outcome === "decision_maker_met" ? "success" : v.outcome === "requested_no_contact" ? "danger" : "neutral"}>
                    {OUTCOMES[v.outcome as Outcome] ?? v.outcome}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}
