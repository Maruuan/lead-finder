import { notFound } from "next/navigation";
import { setCampaignPausedAction } from "@/app/actions/outreach";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { isDemo } from "@/lib/env";
import { CHANNELS, type OutreachChannel } from "@/lib/outreach";
import { ActionButton, MessagesTable, TemplateForm } from "../forms";

const DEFAULT_EN = `Hello {{contact_name}},

Thank you for meeting us at {{clinic_name}}. {{personal_line}}

As agreed, here is a short proposal on how we can help the clinic reach more patients online. Would a 20-minute call this week suit you?

— {{sender_name}}
Reply STOP and we won't message you again.`;
const TONE = { approved: "success", pending_approval: "info", draft: "neutral", retired: "neutral", paused: "warning", archived: "neutral" } as const;

export default async function CampaignPage({ params }: { params: Promise<{ id: string }> }) {
  await requireUser();
  const { id } = await params;
  if (!/^\d{1,18}$/.test(id)) notFound();
  const c = await db().campaign.findUnique({
    where: { id: BigInt(id) },
    include: {
      templates: { orderBy: { version: "desc" } },
      messages: { orderBy: { id: "asc" }, include: { clinic: { select: { name: true } }, contactPoint: { select: { value: true } }, _count: { select: { replies: { where: { direction: "in" } } } } } },
    },
  });
  if (!c) notFound();
  const sending = await db().systemFlag.findUnique({ where: { key: "sending_enabled" } });
  const rules = (c.targetingRules ?? {}) as { min_score?: number | null; cities?: string[] };
  const approvedTpl = c.templates.filter((t) => t.status === "approved");
  const hasDraft = c.templates.some((t) => t.status === "draft");
  const latest = c.templates[0];

  return (
    <div className="space-y-4">
      <PageHeader title={c.name} description={`${CHANNELS[c.channel as OutreachChannel]} · For: ${c.purpose}${rules.min_score != null ? ` · score ≥ ${rules.min_score}` : ""}${rules.cities?.length ? ` · ${rules.cities.join(", ")}` : ""}`}>
        <Badge tone={TONE[c.status]}>{c.status.replace("_", " ")}</Badge>
      </PageHeader>

      {(c.status === "pending_approval" || c.templates.some((t) => t.status === "pending_approval")) && (
        <p role="status" className="rounded-md border border-sky-300 bg-sky-50 px-4 py-2 text-sm text-sky-900 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-200">
          Waiting for your decision in <a className="font-medium underline" href="/approvals">Founder approvals</a>.
        </p>
      )}
      {!isDemo() && (
        <div className="flex flex-wrap items-start gap-3">
          {(hasDraft || c.status === "draft") && <ActionButton kind="submit" campaignId={id} label="Submit for approval" />}
          {c.status === "approved" && approvedTpl.length > 0 && <ActionButton kind="draft" campaignId={id} label="Create drafts" variant="outline" />}
          {(c.status === "approved" || c.status === "paused") && (
            <form action={setCampaignPausedAction}>
              <input type="hidden" name="campaignId" value={id} /><input type="hidden" name="pause" value={String(c.status === "approved")} />
              <Button type="submit" variant="outline">{c.status === "approved" ? "Pause campaign" : "Resume (needs approval again)"}</Button>
            </form>
          )}
        </div>
      )}

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border bg-card p-4">
          <h2 className="mb-3 font-semibold">Template versions</h2>
          {c.templates.length === 0 ? <p className="text-sm text-muted-foreground">None yet.</p> : (
            <ul className="space-y-3 text-sm">
              {c.templates.map((t) => (
                <li key={String(t.id)} className="rounded-md border p-2">
                  <p className="mb-1 flex flex-wrap items-center gap-2">v{t.version} · {t.language === "ar" ? "العربية" : "English"} <Badge tone={TONE[t.status]}>{t.status.replace("_", " ")}</Badge>
                    {t.approvedBy && t.status === "approved" && <span className="text-xs text-muted-foreground">by {t.approvedBy} {t.approvedAt?.toISOString().slice(0, 10)}</span>}</p>
                  <p className="whitespace-pre-wrap text-muted-foreground" dir="auto">{t.body}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
        {!isDemo() && c.status !== "archived" && (
          <div className="rounded-lg border bg-card p-4">
            <h2 className="mb-1 font-semibold">Write a new version</h2>
            <p className="mb-3 text-xs text-muted-foreground">Approved versions never change. Saving creates a new draft version that needs approval.</p>
            <TemplateForm campaignId={id} initial={latest?.body ?? DEFAULT_EN} language={(latest?.language as "en" | "ar") ?? "en"} />
          </div>
        )}
      </section>

      <section className="rounded-lg border bg-card p-4">
        <h2 className="mb-3 font-semibold">Messages ({c.messages.length})</h2>
        {c.messages.length === 0 ? <p className="text-sm text-muted-foreground">No drafts yet. Once the campaign and a template are approved, “Create drafts” writes one per contact with an active permission on {CHANNELS[c.channel as OutreachChannel]}.</p> : (
          <MessagesTable sendingEnabled={!!sending?.value} messages={c.messages.map((m) => ({
            id: String(m.id), clinic: m.clinic.name, clinicId: String(m.clinicId), to: m.contactPoint?.value ?? "—", state: m.state, body: m.draftBody ?? "",
            gateReasons: m.gateReasons, blockedReason: m.blockedReason, replies: m._count.replies,
          }))} />
        )}
      </section>
    </div>
  );
}
