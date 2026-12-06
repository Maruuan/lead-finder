import Link from "next/link";
import { notFound } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { isDemo } from "@/lib/env";
import { ResearchButton } from "../research-buttons";
import { ResearchBrief, ScoreBreakdown } from "./research-panel";
import { PlanClinicForm } from "../../field/forms";
import { AddToPipelineForm } from "../../pipeline/forms";
import { STAGE_LABEL, type Stage } from "@/lib/pipeline";
import { OUTCOMES, type Outcome } from "@/lib/visit-outcome";

function mapsLink(b: { mapsUrl: string | null; lat: unknown; lng: unknown; address: string | null; city: string | null }, name: string) {
  if (b.mapsUrl) return b.mapsUrl;
  if (b.lat != null && b.lng != null) return `https://www.google.com/maps/search/?api=1&query=${b.lat},${b.lng}`;
  const q = [name, b.address, b.city].filter(Boolean).join(", ");
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

function Section({ title, children, note }: { title: string; children: React.ReactNode; note?: string }) {
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle>{title}</CardTitle>
        {note && <p className="text-xs text-muted-foreground">{note}</p>}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export default async function ClinicPage({ params }: { params: Promise<{ id: string }> }) {
  await requireUser();
  const { id } = await params;
  if (!/^\d{1,18}$/.test(id)) notFound();
  const c = await db().clinic.findUnique({
    where: { id: BigInt(id) },
    include: {
      branches: { orderBy: { id: "asc" } },
      contacts: { include: { points: true } },
      contactPoints: { include: { permissions: true }, orderBy: { id: "asc" } },
      socialAccounts: { select: { username: true, followers: true, lastScrapedAt: true } },
      interactions: { orderBy: { occurredAt: "desc" }, take: 10 },
      research: { orderBy: { version: "desc" }, take: 1 },
      scores: { orderBy: { computedAt: "desc" }, take: 1 },
      fieldVisits: { orderBy: { id: "desc" }, take: 10 },
      opportunities: { orderBy: { id: "desc" }, take: 5 },
    },
  });
  if (!c) notFound();
  const sourceIds = [c.sourceId, ...c.branches.map((b) => b.sourceId)].filter((x): x is bigint => x != null);
  const sources = await db().source.findMany({ where: { id: { in: [...new Set(sourceIds)] } } });

  return (
    <>
      <PageHeader title={c.name} description={[c.specialties.join(", "), c.websiteDomain].filter(Boolean).join(" · ") || undefined}>
        <Badge>{c.status}</Badge>
        {!isDemo() && <ResearchButton kind="one" clinicId={String(c.id)} label={c.research[0] ? "Research again" : "Research this clinic"} />}
      </PageHeader>
      <div className="grid gap-4 lg:grid-cols-2">
        <Section title={`Branches (${c.branches.length})`}>
          <ul className="space-y-3 text-sm">
            {c.branches.map((b) => (
              <li key={String(b.id)} className="rounded-md border p-3">
                <p className="font-medium">{b.name ?? [b.area, b.city].filter(Boolean).join(", ") ?? "Main"}</p>
                <p className="text-muted-foreground">{[b.address, b.area, b.city].filter(Boolean).join(", ") || "No address"}</p>
                <div className="mt-1 flex flex-wrap gap-3">
                  <a className="underline" href={mapsLink(b, c.name)} target="_blank" rel="noopener noreferrer">Google Maps</a>
                  {b.publicPhone && <span>☎ {b.publicPhone}</span>}
                </div>
              </li>
            ))}
          </ul>
        </Section>

        <Section title="How to reach them" note="Business listings are public clinic channels. Personal contact data (P) stays on local AI only. No message can be sent without an evidenced permission.">
          {c.contactPoints.length === 0 ? <p className="text-sm text-muted-foreground">None recorded.</p> : (
            <ul className="divide-y text-sm">
              {c.contactPoints.map((p) => {
                const active = p.permissions.find((x) => x.status === "active");
                return (
                  <li key={String(p.id)} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <span><span className="text-muted-foreground">{p.channel}</span> {p.value}</span>
                    <span className="flex gap-1.5">
                      <Badge tone={p.isBusinessListing ? "neutral" : "warning"}>{p.isBusinessListing ? "business listing" : "personal (P)"}</Badge>
                      <Badge tone={active ? "success" : "neutral"}>{active ? `permission: ${active.method}` : "no permission"}</Badge>
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </Section>

        <Section title={`People (${c.contacts.length})`} note="Roles stay unverified until a visit or reply confirms them.">
          {c.contacts.length === 0 ? <p className="text-sm text-muted-foreground">No decision-maker identified yet.</p> : (
            <ul className="divide-y text-sm">
              {c.contacts.map((p) => (
                <li key={String(p.id)} className="flex items-center justify-between gap-2 py-2">
                  <span>{p.fullName ?? "Unnamed"} <span className="text-muted-foreground">{p.role ?? ""}</span></span>
                  <span className="flex gap-1.5">
                    <Badge tone="warning">P</Badge>
                    <Badge tone={p.roleVerified ? "success" : "neutral"}>{p.roleVerified ? "verified" : "unverified"}</Badge>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title="Social presence">
          {c.socialAccounts.length === 0 ? <p className="text-sm text-muted-foreground">No Instagram account linked.</p> : (
            <ul className="space-y-1 text-sm">
              {c.socialAccounts.map((a) => (
                <li key={a.username}>
                  {a.lastScrapedAt ? (
                    <Link className="underline" href={`/accounts/${a.username}`}>@{a.username}</Link>
                  ) : (
                    <>@{a.username} <span className="text-muted-foreground">— not analysed yet (Instagram → Analyze account)</span></>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title="Score" note="100 points: commercial 25 · marketing opportunity 25 · scale & growth 20 · decision-maker access 15 · geography 15.">
          {c.scores[0] ? <ScoreBreakdown score={c.scores[0]} /> : <p className="text-sm text-muted-foreground">Not scored yet — research the clinic first.</p>}
        </Section>

        <Section title="Research" note="Website pages + linked Instagram data, summarised by the local AI. Findings cite evidence; hypotheses are ideas to check on a visit.">
          {c.research[0] ? <ResearchBrief rp={c.research[0]} /> : <p className="text-sm text-muted-foreground">Not researched yet.</p>}
        </Section>

        <Section title={`Field visits (${c.fieldVisits.length})`}>
          {c.fieldVisits.length > 0 && (
            <ul className="mb-3 divide-y text-sm">
              {c.fieldVisits.map((v) => (
                <li key={String(v.id)} className="flex flex-wrap justify-between gap-2 py-2">
                  <Link className="underline" href={`/field/${v.id}`}>{v.plannedFor?.toISOString().slice(0, 10) ?? "Unscheduled"}</Link>
                  <span className="text-muted-foreground">{v.status === "done" ? OUTCOMES[v.outcome as Outcome] ?? v.outcome : v.status}</span>
                </li>
              ))}
            </ul>
          )}
          {!isDemo() && c.status !== "closed" && !c.fieldVisits.some((v) => v.status === "planned") && (
            <PlanClinicForm clinicId={String(c.id)} defaultDay={new Date(Date.now() + 86400000).toISOString().slice(0, 10)} />
          )}
        </Section>

        <Section title="Deals">
          {c.opportunities.length > 0 && (
            <ul className="mb-3 divide-y text-sm">
              {c.opportunities.map((o) => (
                <li key={String(o.id)} className="flex flex-wrap justify-between gap-2 py-2">
                  <Link className="underline" href={`/pipeline/${o.id}`}>{STAGE_LABEL[o.stage as Stage]}</Link>
                  <span className="text-muted-foreground">{o.sourceChannel} · opened {o.createdAt.toISOString().slice(0, 10)}</span>
                </li>
              ))}
            </ul>
          )}
          {c.opportunities.length === 0 && <p className="mb-3 text-sm text-muted-foreground">Not in the pipeline. A positive field visit adds it automatically.</p>}
          {!isDemo() && c.status !== "closed" && !c.opportunities.some((o) => o.stage !== "won" && o.stage !== "lost") && <AddToPipelineForm clinicId={String(c.id)} />}
        </Section>

        <Section title="Interactions">
          {c.interactions.length === 0 ? <p className="text-sm text-muted-foreground">No contact yet.</p> : (
            <ul className="divide-y text-sm">
              {c.interactions.map((x) => <li key={String(x.id)} className="py-2">{x.occurredAt.toISOString().slice(0, 10)} · {x.channel} · {x.summary}</li>)}
            </ul>
          )}
        </Section>

        <Section title="Sources">
          <ul className="space-y-1 text-sm text-muted-foreground">
            {sources.map((s) => <li key={String(s.id)}>{s.kind} · {s.note ?? s.url ?? ""} · {s.capturedAt.toISOString().slice(0, 10)}</li>)}
          </ul>
        </Section>
      </div>
    </>
  );
}
