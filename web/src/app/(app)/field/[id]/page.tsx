import Link from "next/link";
import { notFound } from "next/navigation";
import { cancelVisitAction } from "@/app/actions/field";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { isDemo } from "@/lib/env";
import { OUTCOMES, type Outcome } from "@/lib/visit-outcome";
import { OutcomeForm } from "../forms";

type Brief = {
  clinic?: { name: string; specialties: string[]; website: string | null };
  branch?: { address: string | null; area: string | null; city: string | null; lat: number | null; lng: number | null; maps_url: string | null; phone: string | null; opening_hours: string | null };
  score?: { total: number; band: string; recommendation: string } | null;
  research?: { summary: string | null; findings: string[]; hypotheses: string[]; services: string[]; version: number } | null;
  people?: { name: string | null; role: string | null; verified: boolean }[];
  instagram?: { username: string; followers: number | null; posts_30d: number | null; last_post_days: number | null } | null;
  history?: { date: string; channel: string; summary: string }[];
  past_visits?: { date: string; outcome: string; next_action: string | null }[];
  why_selected?: string[];
  talk?: { introduction: string; questions: string[]; watch_outs: string[]; ai_status: string; model?: string };
  generated_at?: string;
};

function mapsHref(b: NonNullable<Brief["branch"]>, name: string) {
  if (b.maps_url) return b.maps_url;
  const q = b.lat != null && b.lng != null ? `${b.lat},${b.lng}` : [name, b.address, b.area, b.city].filter(Boolean).join(", ");
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border bg-card p-4">
      <h2 className="mb-2 font-semibold">{title}</h2>
      <div className="text-sm">{children}</div>
    </section>
  );
}

export default async function VisitPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ saved?: string }> }) {
  await requireUser();
  const { id } = await params;
  const { saved } = await searchParams;
  if (!/^\d{1,18}$/.test(id)) notFound();
  const v = await db().fieldVisit.findUnique({ where: { id: BigInt(id) }, include: { clinic: { select: { id: true, name: true, status: true } } } });
  if (!v) notFound();
  const b = (v.briefSnapshot ?? {}) as Brief;
  const people = await db().contact.findMany({ where: { clinicId: v.clinicId }, select: { fullName: true } });

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={v.clinic.name} description={`${v.plannedFor?.toISOString().slice(0, 10) ?? "Unscheduled"} · ${v.routeCluster?.split(" · ").slice(1).join(" · ") ?? ""}`}>
        <Badge tone={v.status === "done" ? "success" : v.status === "cancelled" ? "neutral" : "info"}>{v.status}</Badge>
      </PageHeader>
      {saved && <p role="status" className="mb-4 rounded-md bg-emerald-50 p-3 text-sm text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200">Outcome saved.</p>}

      <div className="space-y-4">
        {b.branch && (
          <Block title="Where">
            <p>{[b.branch.address, b.branch.area, b.branch.city].filter(Boolean).join(", ") || "No address on file"}</p>
            <div className="mt-2 flex flex-wrap gap-4">
              <a className="font-medium underline" href={mapsHref(b.branch, v.clinic.name)} target="_blank" rel="noopener noreferrer">Open in Google Maps</a>
              {b.branch.phone && <a className="underline" href={`tel:${b.branch.phone.replace(/[^\d+]/g, "")}`}>Call {b.branch.phone}</a>}
              <Link className="underline" href={`/clinics/${v.clinic.id}`}>Clinic record</Link>
            </div>
            {b.branch.opening_hours && <p className="mt-1 text-muted-foreground">Hours: {b.branch.opening_hours}</p>}
          </Block>
        )}

        <Block title="Why this clinic">
          <ul className="list-disc space-y-1 ps-5">{(b.why_selected ?? []).map((r, i) => <li key={i}>{r}</li>)}</ul>
        </Block>

        {b.talk && (
          <Block title="What to say">
            {b.talk.ai_status !== "ok" && <p className="mb-2 text-xs text-muted-foreground">Standard script (the local AI was not available when this brief was written).</p>}
            <p className="rounded-md bg-muted p-3">{b.talk.introduction}</p>
            <h3 className="mt-3 font-medium">Questions</h3>
            <ol className="mt-1 list-decimal space-y-1 ps-5">{b.talk.questions.map((q, i) => <li key={i}>{q}</li>)}</ol>
            {b.talk.watch_outs.length > 0 && (
              <>
                <h3 className="mt-3 font-medium">Watch out</h3>
                <ul className="mt-1 list-disc space-y-1 ps-5 text-amber-800 dark:text-amber-300">{b.talk.watch_outs.map((w, i) => <li key={i}>{w}</li>)}</ul>
              </>
            )}
          </Block>
        )}

        <Block title="What we know">
          {b.score && <p className="mb-2"><span className="font-medium">Score {b.score.total}/100</span> ({b.score.band}) — {b.score.recommendation}</p>}
          {b.research ? (
            <>
              {b.research.summary && <p className="mb-2">{b.research.summary}</p>}
              {b.research.findings.length > 0 && <ul className="list-disc space-y-1 ps-5">{b.research.findings.map((f, i) => <li key={i}>{f}</li>)}</ul>}
              {b.research.hypotheses.length > 0 && (
                <ul className="mt-2 list-disc space-y-1 ps-5 italic text-muted-foreground">{b.research.hypotheses.map((h, i) => <li key={i}>{h} (unverified)</li>)}</ul>
              )}
              {b.research.services.length > 0 && <p className="mt-2 text-muted-foreground">Services: {b.research.services.join(", ")}</p>}
            </>
          ) : <p className="text-muted-foreground">Not researched yet.</p>}
          {b.instagram && <p className="mt-2 text-muted-foreground">Instagram @{b.instagram.username}{b.instagram.followers != null ? ` · ${b.instagram.followers} followers` : ""}{b.instagram.last_post_days != null ? ` · last post ${b.instagram.last_post_days} days ago` : ""}</p>}
          {(b.people?.length ?? 0) > 0 && (
            <ul className="mt-2 space-y-1">
              {b.people!.map((p, i) => <li key={i}>{p.name ?? "Unnamed"} — {p.role ?? "role unknown"} <Badge tone={p.verified ? "success" : "warning"}>{p.verified ? "verified" : "unverified"}</Badge></li>)}
            </ul>
          )}
        </Block>

        {((b.history?.length ?? 0) > 0 || (b.past_visits?.length ?? 0) > 0) && (
          <Block title="History">
            <ul className="space-y-1">
              {b.past_visits?.map((p, i) => <li key={`v${i}`}>{p.date} · visit · {OUTCOMES[p.outcome as Outcome] ?? p.outcome}{p.next_action ? ` → ${p.next_action}` : ""}</li>)}
              {b.history?.map((h, i) => <li key={`h${i}`}>{h.date} · {h.channel} · {h.summary}</li>)}
            </ul>
          </Block>
        )}

        {v.status === "planned" && !isDemo() && (
          <Block title="Record the outcome">
            <OutcomeForm visitId={String(v.id)} knownPeople={people.map((p) => p.fullName).filter((x): x is string => !!x)} />
            <form action={cancelVisitAction} className="mt-6 flex flex-wrap items-end gap-2 border-t pt-4">
              <input type="hidden" name="visitId" value={String(v.id)} />
              <Input name="reason" placeholder="Reason (optional)" className="w-60" aria-label="Cancel reason" />
              <Button type="submit" variant="outline">Cancel visit</Button>
            </form>
          </Block>
        )}

        {v.status === "done" && (
          <Block title="Outcome">
            <p className="font-medium">{OUTCOMES[v.outcome as Outcome] ?? v.outcome}</p>
            {v.personReached && <p>Spoke with: {v.personReached}</p>}
            {v.nextAction && <p>Next: {v.nextAction}</p>}
            {v.followUpOn && <p>Follow up on {v.followUpOn.toISOString().slice(0, 10)}</p>}
            {v.notes && <p className="mt-2 whitespace-pre-wrap text-muted-foreground">{v.notes}</p>}
          </Block>
        )}
        <p className="text-xs text-muted-foreground">Brief frozen at planning time{b.generated_at ? ` (${b.generated_at.slice(0, 16).replace("T", " ")} UTC)` : ""}. It contains personal data (class P) — don&apos;t forward it outside Menes Lab.</p>
      </div>
    </div>
  );
}
