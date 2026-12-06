import Link from "next/link";
import { EmptyState, PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { isDemo } from "@/lib/env";
import { CHANNELS, REPLY_LABELS, type OutreachChannel, type ReplyLabel } from "@/lib/outreach";
import { CampaignForm, ConfirmReplyForm } from "./forms";

export default async function OutreachPage() {
  await requireUser();
  const [campaigns, sending, toConfirm] = await Promise.all([
    db().campaign.findMany({ where: { status: { not: "archived" } }, orderBy: { createdAt: "desc" }, include: { _count: { select: { messages: true } }, messages: { select: { state: true } } } }),
    db().systemFlag.findUnique({ where: { key: "sending_enabled" } }),
    db().interaction.findMany({ where: { direction: "in", outreachMessageId: { not: null }, classification: null }, orderBy: { occurredAt: "asc" }, include: { clinic: { select: { name: true } } }, take: 30 }),
  ]);
  return (
    <>
      <PageHeader title="Remote outreach" description="Campaigns → versioned templates → founder approval → drafts to permitted contacts only → the gate." />
      <p role="status" className={`mb-4 rounded-md border px-4 py-2 text-sm ${sending?.value ? "border-red-300 bg-red-50 text-red-900 dark:border-red-800 dark:bg-red-950 dark:text-red-200" : "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200"}`}>
        Sending is <strong>{sending?.value ? "ON" : "OFF"}</strong>. {sending?.value ? "Every send still needs an approved campaign + template, an approved draft, an active evidenced permission and no suppression." : "You can prepare and approve everything; the gate blocks every send until it is turned on in Compliance."}
      </p>

      {toConfirm.length > 0 && (
        <section className="mb-6 rounded-lg border border-sky-300 p-4 dark:border-sky-800">
          <h2 className="mb-2 font-semibold">Replies to confirm ({toConfirm.length})</h2>
          <p className="mb-3 text-xs text-muted-foreground">Nothing happens until you confirm. “Asked us to stop” adds the contact to the do-not-contact list; positive replies go to Founder approvals.</p>
          <ul className="divide-y">
            {toConfirm.map((r) => (
              <li key={String(r.id)} className="space-y-2 py-3 text-sm">
                <p><Link className="font-medium underline" href={`/clinics/${r.clinicId}`}>{r.clinic.name}</Link> <span className="text-muted-foreground">· {r.occurredAt.toISOString().slice(0, 10)}</span></p>
                <p className="rounded-md bg-muted p-2" dir="auto">{r.summary}</p>
                {r.aiSuggestion ? <p className="text-xs">AI suggests: <strong>{REPLY_LABELS[r.aiSuggestion as ReplyLabel]}</strong>{r.aiNote ? ` — ${r.aiNote}` : ""}</p>
                  : <p className="text-xs text-muted-foreground">{r.aiNote ?? "Waiting for the AI suggestion (or classify it yourself)."}</p>}
                {!isDemo() && <ConfirmReplyForm interactionId={String(r.id)} suggestion={(r.aiSuggestion as ReplyLabel) ?? null} />}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="space-y-2">
        <h2 className="font-semibold">Campaigns</h2>
        {campaigns.length === 0 ? <EmptyState title="No campaigns yet">Create one below. Drafts only ever go to contacts with an evidenced permission (from field visits).</EmptyState> : (
          <ul className="divide-y rounded-lg border">
            {campaigns.map((c) => {
              const sent = c.messages.filter((m) => ["sent", "replied", "escalated"].includes(m.state)).length;
              return (
                <li key={String(c.id)} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
                  <span><Link className="font-medium underline" href={`/outreach/${c.id}`}>{c.name}</Link> <span className="text-muted-foreground">· {CHANNELS[c.channel as OutreachChannel]}</span></span>
                  <span className="flex items-center gap-2 text-muted-foreground">{c._count.messages} message(s) · {sent} sent <Badge tone={c.status === "approved" ? "success" : c.status === "pending_approval" ? "info" : "neutral"}>{c.status.replace("_", " ")}</Badge></span>
                </li>
              );
            })}
          </ul>
        )}
      </section>
      {!isDemo() && <section className="mt-6"><h2 className="mb-2 font-semibold">New campaign</h2><CampaignForm /></section>}
    </>
  );
}
