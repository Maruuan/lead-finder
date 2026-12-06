import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { CHANNEL_LABEL, daysInStage, STAGE_LABEL, STAGES, type Stage } from "@/lib/pipeline";

const egp = (n: number) => new Intl.NumberFormat("en-EG", { maximumFractionDigits: 0 }).format(n);
const CHANNELS = ["remote", "field", "inbound"] as const;

export default async function PipelinePage({ searchParams }: { searchParams: Promise<{ channel?: string }> }) {
  await requireUser();
  const sp = await searchParams;
  const channel = CHANNELS.find((c) => c === sp.channel);
  const since = new Date(Date.now() - 90 * 86400000);
  const opps = await db().opportunity.findMany({
    where: { ...(channel ? { sourceChannel: channel } : {}), OR: [{ stage: { notIn: ["won", "lost"] } }, { stageChangedAt: { gte: since } }] },
    orderBy: [{ stageChangedAt: "asc" }],
    include: { clinic: { select: { name: true } } },
    take: 500,
  });
  const pendingSubjects = new Set((await db().approval.findMany({ where: { status: "pending", type: "opportunity" }, select: { subjectRef: true } })).map((a) => a.subjectRef));
  const byStage = new Map<Stage, typeof opps>(STAGES.map((s) => [s, []]));
  for (const o of opps) byStage.get(o.stage as Stage)!.push(o);
  const today = new Date().toISOString().slice(0, 10);
  const openValue = opps.filter((o) => o.stage !== "won" && o.stage !== "lost").reduce((s, o) => s + Number(o.valueEgp ?? 0), 0);

  return (
    <>
      <PageHeader title="Sales pipeline" description={`Open value EGP ${egp(openValue)}. Won and lost show the last 90 days. Stages change only when you move them.`} />
      <nav aria-label="Filter by source" className="mb-4 flex flex-wrap gap-2 text-sm">
        {[undefined, ...CHANNELS].map((c) => (
          <Link key={c ?? "all"} href={c ? `?channel=${c}` : "?"} aria-current={channel === c ? "page" : undefined}
            className={`rounded-md border px-3 py-1.5 ${channel === c ? "border-primary bg-accent font-medium" : ""}`}>
            {c ? CHANNEL_LABEL[c] : "All sources"}
          </Link>
        ))}
      </nav>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
        {STAGES.map((s) => {
          const items = byStage.get(s)!;
          const total = items.reduce((n, o) => n + Number(o.valueEgp ?? 0), 0);
          return (
            <section key={s} aria-label={STAGE_LABEL[s]} className="flex min-w-0 flex-col rounded-lg border bg-muted/30">
              <header className="border-b px-3 py-2">
                <p className="text-sm font-semibold">{STAGE_LABEL[s]} <span className="font-normal text-muted-foreground">({items.length})</span></p>
                {total > 0 && <p className="text-xs text-muted-foreground">EGP {egp(total)}</p>}
              </header>
              <ul className="flex flex-col gap-2 p-2">
                {items.map((o) => (
                  <li key={String(o.id)}>
                    <Link href={`/pipeline/${o.id}`} className="block rounded-md border bg-card p-2 text-sm hover:bg-accent">
                      <p className="font-medium">{o.clinic.name}</p>
                      <p className="text-xs text-muted-foreground">
                        {CHANNEL_LABEL[o.sourceChannel]} · {daysInStage(o.stageChangedAt)}d{o.valueEgp ? ` · EGP ${egp(Number(o.valueEgp))}` : ""}
                      </p>
                      {o.nextStep && (
                        <p className={`mt-1 text-xs ${o.nextStepOn && o.nextStepOn.toISOString().slice(0, 10) < today ? "text-destructive" : ""}`}>
                          → {o.nextStep}{o.nextStepOn ? ` (${o.nextStepOn.toISOString().slice(0, 10)})` : ""}
                        </p>
                      )}
                      {pendingSubjects.has(`opportunity:${o.id}`) && <p className="mt-1 text-xs font-medium text-sky-700 dark:text-sky-300">Waiting for your decision</p>}
                    </Link>
                  </li>
                ))}
                {items.length === 0 && <li className="px-1 py-2 text-xs text-muted-foreground">—</li>}
              </ul>
            </section>
          );
        })}
      </div>
    </>
  );
}
