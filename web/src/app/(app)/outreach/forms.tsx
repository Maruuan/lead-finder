"use client";

import { useActionState, useState } from "react";
import {
  approveMessagesAction, confirmReplyAction, createCampaignAction, decideReviewAction, draftMessagesAction, editDraftAction,
  gateAction, logReplyAction, saveTemplateAction, submitForApprovalAction, type OutState,
} from "@/app/actions/outreach";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ALLOWED_VARS, CHANNELS, REPLY_LABELS, STATE_LABEL, VAR_HELP, type ReplyLabel } from "@/lib/outreach";

const select = "h-10 w-full rounded-md border border-input bg-transparent px-2 text-sm";
const area = "w-full rounded-md border border-input bg-transparent p-2 text-sm";
const Err = ({ m }: { m?: string }) => (m ? <p className="text-sm text-destructive">{m}</p> : null);
function Status({ s }: { s: OutState }) {
  return (
    <div aria-live="polite">
      {s.error && <p role="alert" className="text-sm text-destructive">{s.error}</p>}
      {s.ok && <p role="status" className="text-sm text-emerald-700 dark:text-emerald-300">{s.ok}</p>}
    </div>
  );
}

export function CampaignForm() {
  const [s, action, pending] = useActionState<OutState, FormData>(createCampaignAction, {});
  const d = s.values ?? {}, e = s.fieldErrors ?? {};
  return (
    <form action={action} className="grid gap-3 rounded-lg border bg-card p-4 sm:grid-cols-2">
      <div className="flex flex-col gap-1.5"><Label htmlFor="name">Campaign name</Label><Input id="name" name="name" defaultValue={d.name} /><Err m={e.name} /></div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="channel">Channel</Label>
        <select id="channel" name="channel" className={select} defaultValue={d.channel ?? "whatsapp"} key={d.channel}>
          {Object.entries(CHANNELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>
      <div className="flex flex-col gap-1.5 sm:col-span-2">
        <Label htmlFor="purpose">What recipients agreed to hear about</Label>
        <Input id="purpose" name="purpose" defaultValue={d.purpose} placeholder="e.g. A marketing proposal for the clinic" /><Err m={e.purpose} />
      </div>
      <div className="flex flex-col gap-1.5"><Label htmlFor="minScore">Minimum score (optional)</Label><Input id="minScore" name="minScore" type="number" min={0} max={100} defaultValue={d.minScore} /></div>
      <div className="flex flex-col gap-1.5"><Label htmlFor="cities">Cities (optional, comma-separated)</Label><Input id="cities" name="cities" defaultValue={d.cities} placeholder="Cairo, Giza" /></div>
      <div className="sm:col-span-2"><Status s={s} /><Button type="submit" disabled={pending}>{pending ? "Creating…" : "Create campaign"}</Button></div>
    </form>
  );
}

export function TemplateForm({ campaignId, initial, language }: { campaignId: string; initial: string; language: "en" | "ar" }) {
  const [s, action, pending] = useActionState<OutState, FormData>(saveTemplateAction, {});
  const d = s.values ?? {}, e = s.fieldErrors ?? {};
  const lang = (d.language as "en" | "ar") ?? language;
  return (
    <form action={action} className="flex flex-col gap-3">
      <input type="hidden" name="campaignId" value={campaignId} />
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="language">Language</Label>
          <select id="language" name="language" className={`${select} w-36`} defaultValue={lang} key={lang}><option value="en">English</option><option value="ar">العربية</option></select>
        </div>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="body">Message</Label>
        <textarea id="body" name="body" rows={7} className={area} dir="auto" defaultValue={d.body ?? initial} aria-invalid={!!e.body} />
        <Err m={e.body} />
        <details className="text-xs text-muted-foreground">
          <summary className="cursor-pointer">Variables you can use</summary>
          <ul className="mt-1 space-y-0.5">{ALLOWED_VARS.map((v) => <li key={v}><code>{`{{${v}}}`}</code> — {VAR_HELP[v]}</li>)}</ul>
        </details>
      </div>
      <Status s={s} />
      <div><Button type="submit" variant="outline" disabled={pending}>{pending ? "Saving…" : "Save as new version"}</Button></div>
    </form>
  );
}

export function ActionButton({ kind, campaignId, label, variant = "default" }: { kind: "submit" | "draft"; campaignId: string; label: string; variant?: "default" | "outline" }) {
  const [s, action, pending] = useActionState<OutState, FormData>(kind === "submit" ? submitForApprovalAction : draftMessagesAction, {});
  return (
    <form action={action} className="flex flex-col items-start gap-1">
      <input type="hidden" name="campaignId" value={campaignId} />
      <Button type="submit" variant={variant} disabled={pending}>{pending ? "Working…" : label}</Button>
      <Status s={s} />
    </form>
  );
}

type Msg = { id: string; clinic: string; clinicId: string; to: string; state: string; body: string; gateReasons: string[]; blockedReason: string | null; replies: number };

export function MessagesTable({ messages, sendingEnabled }: { messages: Msg[]; sendingEnabled: boolean }) {
  const [approveS, approve, p1] = useActionState<OutState, FormData>(approveMessagesAction, {});
  const [gateS, gate, p2] = useActionState<OutState, FormData>(gateAction, {});
  const [sel, setSel] = useState<Set<string>>(new Set());
  const toggle = (id: string) => setSel((x) => { const n = new Set(x); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const ids = [...sel];
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-start gap-3 rounded-md border bg-muted/40 p-3">
        <form action={approve}>{ids.map((i) => <input key={i} type="hidden" name="messageId" value={i} />)}
          <Button type="submit" size="sm" disabled={p1 || !ids.length}>Approve selected drafts</Button></form>
        <form action={gate}>{ids.map((i) => <input key={i} type="hidden" name="messageId" value={i} />)}<input type="hidden" name="mode" value="check" />
          <Button type="submit" size="sm" variant="outline" disabled={p2 || !ids.length}>Check the gate</Button></form>
        <form action={gate} className="flex flex-wrap items-center gap-2">{ids.map((i) => <input key={i} type="hidden" name="messageId" value={i} />)}<input type="hidden" name="mode" value="send_manual" />
          <label className="flex items-center gap-1.5 text-xs"><input type="checkbox" name="confirmManual" value="yes" className="size-4" />I sent these myself, exactly as written</label>
          <Button type="submit" size="sm" variant="outline" disabled={p2 || !ids.length}>Record as sent</Button></form>
        <div className="w-full text-xs text-muted-foreground">
          {sendingEnabled ? "Sending is ON: “Record as sent” passes only if every check of the gate is met." : "Sending is OFF (Compliance). The gate blocks every send, including manual ones — “Check the gate” shows what else is missing."}
        </div>
        <div className="w-full"><Status s={approveS} /><Status s={gateS} /></div>
      </div>
      <ul className="divide-y rounded-lg border">
        {messages.map((m) => (
          <li key={m.id} className="space-y-2 p-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <input type="checkbox" aria-label={`Select message to ${m.clinic}`} checked={sel.has(m.id)} onChange={() => toggle(m.id)} className="size-4" />
              <a className="font-medium underline" href={`/clinics/${m.clinicId}`}>{m.clinic}</a>
              <span className="text-muted-foreground">→ {m.to}</span>
              <Badge tone={m.state === "sent" ? "success" : m.state === "blocked" ? "danger" : m.state === "escalated" ? "info" : m.state === "eligible" ? "success" : "neutral"}>{STATE_LABEL[m.state] ?? m.state}</Badge>
              {m.replies > 0 && <Badge tone="info">{m.replies} repl{m.replies === 1 ? "y" : "ies"}</Badge>}
            </div>
            <p className="whitespace-pre-wrap rounded-md bg-muted p-2" dir="auto">{m.body}</p>
            {(m.gateReasons.length > 0 || m.blockedReason) && (
              <ul className="list-disc ps-5 text-xs text-amber-800 dark:text-amber-300">
                {(m.gateReasons.length ? m.gateReasons : [m.blockedReason!]).map((r, i) => <li key={i}>{r}</li>)}
              </ul>
            )}
            <div className="flex flex-wrap gap-4">
              {["drafted", "approved", "eligible", "blocked"].includes(m.state) && <EditDraft id={m.id} body={m.body} />}
              {["sent", "replied", "escalated"].includes(m.state) && <ReplyForm messageId={m.id} />}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function EditDraft({ id, body }: { id: string; body: string }) {
  const [s, action, pending] = useActionState<OutState, FormData>(editDraftAction, {});
  return (
    <details className="w-full">
      <summary className="cursor-pointer text-xs underline">Edit this draft</summary>
      <form action={action} className="mt-2 flex flex-col gap-2">
        <input type="hidden" name="messageId" value={id} />
        <textarea name="body" rows={4} className={area} dir="auto" defaultValue={body} aria-label="Message text" />
        <Status s={s} />
        <div><Button type="submit" size="sm" variant="outline" disabled={pending}>Save edit</Button></div>
      </form>
    </details>
  );
}

function ReplyForm({ messageId }: { messageId: string }) {
  const [s, action, pending] = useActionState<OutState, FormData>(logReplyAction, {});
  return (
    <details className="w-full">
      <summary className="cursor-pointer text-xs underline">Log a reply</summary>
      <form action={action} className="mt-2 flex flex-col gap-2">
        <input type="hidden" name="messageId" value={messageId} />
        <textarea name="text" rows={3} className={area} dir="auto" placeholder="Paste or summarise what they replied" aria-label="Reply text" />
        <Status s={s} />
        <div><Button type="submit" size="sm" disabled={pending}>Log reply</Button></div>
      </form>
    </details>
  );
}

export function ConfirmReplyForm({ interactionId, suggestion }: { interactionId: string; suggestion: ReplyLabel | null }) {
  const [s, action, pending] = useActionState<OutState, FormData>(confirmReplyAction, {});
  if (s.ok) return <p role="status" className="text-sm text-emerald-700 dark:text-emerald-300">{s.ok}</p>;
  return (
    <form action={action} className="flex flex-wrap items-end gap-2">
      <input type="hidden" name="interactionId" value={interactionId} />
      <select name="label" aria-label="Classification" className={`${select} w-64`} defaultValue={suggestion ?? ""} required>
        <option value="" disabled>Choose…</option>
        {Object.entries(REPLY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}{k === suggestion ? " (AI suggestion)" : ""}</option>)}
      </select>
      <Button type="submit" size="sm" disabled={pending}>Confirm</Button>
      <Status s={s} />
    </form>
  );
}

export function ReviewForm({ approvalId }: { approvalId: string }) {
  const [s, action, pending] = useActionState<OutState, FormData>(decideReviewAction, {});
  if (s.ok) return <p role="status" className="text-sm text-emerald-700 dark:text-emerald-300">{s.ok}</p>;
  return (
    <form action={action} className="flex flex-col gap-3">
      <input type="hidden" name="approvalId" value={approvalId} />
      <fieldset className="flex flex-wrap gap-2">
        <legend className="sr-only">Your decision</legend>
        {([["approve", "Approve"], ["changes", "Request changes"], ["reject", "Reject"]] as const).map(([k, l]) => (
          <label key={k} className="flex min-h-10 cursor-pointer items-center gap-2 rounded-md border px-3 text-sm">
            <input type="radio" name="decision" value={k} required className="size-4" />{l}
          </label>
        ))}
      </fieldset>
      <Input name="note" placeholder="Note (required for changes / reject)" aria-label="Note" />
      <Status s={s} />
      <div><Button type="submit" disabled={pending}>{pending ? "Saving…" : "Decide"}</Button></div>
    </form>
  );
}
