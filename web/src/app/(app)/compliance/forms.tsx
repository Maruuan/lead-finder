"use client";

import { useActionState, useState } from "react";
import { addSuppressionAction, setFlagAction, type FormState } from "@/app/actions/compliance";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const LABELS: Record<string, string> = {
  sending_enabled: "Outbound marketing sending",
  cloud_ai_for_public_data: "Cloud AI for public business content",
};

export function FlagForm({ flagKey, value, note, updatedBy }: { flagKey: string; value: boolean; note: string; updatedBy: string }) {
  const [state, action, pending] = useActionState<FormState, FormData>(setFlagAction, {});
  const [confirming, setConfirming] = useState(false);
  return (
    <form action={action} className="rounded-md border p-3">
      <input type="hidden" name="key" value={flagKey} />
      <input type="hidden" name="value" value={String(!value)} />
      <div className="flex items-center justify-between gap-3">
        <div>
          <p className="text-sm font-medium">{LABELS[flagKey] ?? flagKey}: <span className={value ? "text-red-600" : "text-emerald-700 dark:text-emerald-400"}>{value ? "ON" : "OFF"}</span></p>
          <p className="text-xs text-muted-foreground">{note} Last changed by {updatedBy}.</p>
        </div>
        {value ? (
          <Button type="submit" variant="outline" size="sm" disabled={pending}>Turn off</Button>
        ) : !confirming ? (
          <Button type="button" variant="outline" size="sm" onClick={() => setConfirming(true)}>Turn on…</Button>
        ) : null}
      </div>
      {!value && confirming && (
        <div className="mt-3 flex flex-col gap-2">
          <Label htmlFor={`confirm-${flagKey}`} className="text-xs">Type <code>ENABLE {flagKey}</code> to confirm</Label>
          <div className="flex gap-2">
            <Input id={`confirm-${flagKey}`} name="confirm" autoComplete="off" />
            <Button type="submit" variant="destructive" size="sm" disabled={pending}>Turn on</Button>
          </div>
        </div>
      )}
      <div aria-live="polite" className="mt-2 text-sm">
        {state.error && <p className="text-destructive">{state.error}</p>}
        {state.ok && <p className="text-emerald-700 dark:text-emerald-400">{state.ok}</p>}
      </div>
    </form>
  );
}

export function SuppressionForm() {
  const [state, action, pending] = useActionState<FormState, FormData>(addSuppressionAction, {});
  const select = "h-9 rounded-md border border-input bg-transparent px-2 text-sm";
  return (
    <form action={action} className="grid gap-2 sm:grid-cols-2">
      <select name="channel" aria-label="Channel" className={select} defaultValue="phone">
        <option value="phone">Phone / WhatsApp</option>
        <option value="email">Email</option>
        <option value="instagram_dm">Instagram</option>
        <option value="linkedin">LinkedIn</option>
      </select>
      <Input name="value" placeholder="Number, email or handle" aria-label="Value" required />
      <select name="reason" aria-label="Reason" className={select} defaultValue="requested_no_contact">
        <option value="requested_no_contact">Requested no contact</option>
        <option value="not_interested">Not interested</option>
        <option value="bounced">Bounced / invalid</option>
        <option value="legal">Legal</option>
      </select>
      <Input name="source" placeholder="Where (e.g. visit 3 Dec, phone call)" aria-label="Source" required />
      <div className="sm:col-span-2 flex items-center gap-3">
        <Button type="submit" size="sm" disabled={pending}>Add to do-not-contact</Button>
        <span aria-live="polite" className="text-sm">
          {state.error && <span className="text-destructive">{state.error}</span>}
          {state.ok && <span className="text-emerald-700 dark:text-emerald-400">{state.ok}</span>}
        </span>
      </div>
    </form>
  );
}
