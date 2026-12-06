"use client";

import { useActionState, useState } from "react";
import { planClinicVisitAction, planVisitsAction, recordOutcomeAction, type FieldState } from "@/app/actions/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { OUTCOMES, type Outcome } from "@/lib/visit-outcome";

const select = "h-10 w-full rounded-md border border-input bg-transparent px-2 text-sm";

export function PlanForm({ cities, areas, defaultDay }: { cities: string[]; areas: string[]; defaultDay: string }) {
  const [state, action, pending] = useActionState<FieldState, FormData>(planVisitsAction, {});
  return (
    <form action={action} className="grid gap-3 rounded-lg border bg-card p-4 sm:grid-cols-5 sm:items-end">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="city">City</Label>
        <select id="city" name="city" required className={select} defaultValue={cities[0] ?? ""}>
          {cities.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="area">Area (optional)</Label>
        <Input id="area" name="area" list="areas" placeholder="All areas" />
        <datalist id="areas">{areas.map((a) => <option key={a} value={a} />)}</datalist>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="day">Day</Label>
        <Input id="day" name="day" type="date" required defaultValue={defaultDay} />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="maxVisits">Visits</Label>
        <Input id="maxVisits" name="maxVisits" type="number" min={1} max={30} defaultValue={8} required />
      </div>
      <Button type="submit" disabled={pending || cities.length === 0}>{pending ? "Planning…" : "Plan visits"}</Button>
      <div aria-live="polite" className="sm:col-span-5">{state.error && <p className="text-sm text-destructive">{state.error}</p>}</div>
    </form>
  );
}

export function PlanClinicForm({ clinicId, defaultDay }: { clinicId: string; defaultDay: string }) {
  const [state, action, pending] = useActionState<FieldState, FormData>(planClinicVisitAction, {});
  return (
    <form action={action} className="flex flex-wrap items-end gap-2">
      <input type="hidden" name="clinicId" value={clinicId} />
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="visit-day">Visit on</Label>
        <Input id="visit-day" name="day" type="date" required defaultValue={defaultDay} className="w-44" />
      </div>
      <Button type="submit" variant="outline" disabled={pending}>{pending ? "Planning…" : "Plan a visit"}</Button>
      <div aria-live="polite" className="w-full">{state.error && <p className="text-sm text-destructive">{state.error}</p>}</div>
    </form>
  );
}

function Field({ id, label, error, children, hint }: { id: string; label: string; error?: string; children: React.ReactNode; hint?: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
      {error && <p id={`${id}-err`} className="text-sm text-destructive">{error}</p>}
    </div>
  );
}

export function OutcomeForm({ visitId, knownPeople }: { visitId: string; knownPeople: string[] }) {
  const [state, action, pending] = useActionState<FieldState, FormData>(recordOutcomeAction, {});
  const [outcome, setOutcome] = useState<Outcome | "">("");
  const e = state.fieldErrors ?? {};
  const d = state.values ?? {};
  const needsPerson = outcome === "decision_maker_met" || outcome === "referred_to_marketing" || outcome === "permission_obtained";
  return (
    <form action={action} className="flex flex-col gap-4">
      <input type="hidden" name="visitId" value={visitId} />
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">What happened?</legend>
        {(Object.keys(OUTCOMES) as Outcome[]).map((k) => (
          <label key={k} className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-md border px-3 py-2 text-sm ${outcome === k ? "border-primary bg-accent" : ""}`}>
            <input type="radio" name="outcome" value={k} required defaultChecked={d.outcome === k} onChange={() => setOutcome(k)} className="size-4" />
            {OUTCOMES[k]}
          </label>
        ))}
        {e.outcome && <p className="text-sm text-destructive">{e.outcome}</p>}
      </fieldset>

      {outcome === "requested_no_contact" && (
        <p role="note" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-900 dark:border-red-800 dark:bg-red-950 dark:text-red-200">
          Saving adds this clinic and all its known numbers/emails to the do-not-contact list and withdraws any permissions. It will not be planned for visits again.
        </p>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="personName" label={needsPerson ? "Person you spoke with" : "Person you spoke with (optional)"} error={e.personName}>
          <Input id="personName" name="personName" defaultValue={d.personName} list="people" autoComplete="off" aria-invalid={!!e.personName} />
          <datalist id="people">{knownPeople.map((p) => <option key={p} value={p} />)}</datalist>
        </Field>
        <Field id="personRole" label="Their role (as they told you)" error={e.personRole}>
          <Input id="personRole" name="personRole" defaultValue={d.personRole} placeholder="e.g. Owner, Marketing manager" />
        </Field>
      </div>

      {outcome === "permission_obtained" && (
        <fieldset className="flex flex-col gap-3 rounded-md border border-emerald-300 p-3 dark:border-emerald-800">
          <legend className="px-1 text-sm font-medium">Permission (evidence is required)</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id="permChannel" label="Channel they agreed to" error={e.permChannel}>
              <select id="permChannel" name="permChannel" className={select} defaultValue={d.permChannel || "whatsapp"} key={d.permChannel}>
                <option value="whatsapp">WhatsApp</option><option value="phone">Phone call</option><option value="email">Email</option>
                <option value="instagram_dm">Instagram DM</option><option value="linkedin">LinkedIn</option>
              </select>
            </Field>
            <Field id="permValue" label="Number / email / handle" error={e.permValue}>
              <Input id="permValue" name="permValue" defaultValue={d.permValue} inputMode="email" autoComplete="off" aria-invalid={!!e.permValue} />
            </Field>
          </div>
          <Field id="permPurpose" label="What they agreed to hear about" error={e.permPurpose}>
            <Input id="permPurpose" name="permPurpose" defaultValue={d.permPurpose} placeholder="e.g. A marketing proposal for the clinic" aria-invalid={!!e.permPurpose} />
          </Field>
          <Field id="permScope" label="Limits they set (optional)" hint="e.g. 'Only after 4 pm', 'one follow-up only'">
            <Input id="permScope" name="permScope" defaultValue={d.permScope} />
          </Field>
          <Field id="permEvidence" label="Evidence" error={e.permEvidence} hint="Who agreed, when, where, and in their words. This is your proof of consent.">
            <textarea id="permEvidence" name="permEvidence" defaultValue={d.permEvidence} rows={3} className="rounded-md border border-input bg-transparent p-2 text-sm" aria-invalid={!!e.permEvidence} />
          </Field>
        </fieldset>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="nextAction" label="Next action (optional)">
          <Input id="nextAction" name="nextAction" defaultValue={d.nextAction} placeholder="e.g. Send proposal on WhatsApp" />
        </Field>
        <Field id="followUpOn" label={outcome === "asked_to_return" ? "Come back on" : "Follow up on (optional)"} error={e.followUpOn}>
          <Input id="followUpOn" name="followUpOn" defaultValue={d.followUpOn} type="date" aria-invalid={!!e.followUpOn} />
        </Field>
      </div>
      <Field id="notes" label="Notes">
        <textarea id="notes" name="notes" defaultValue={d.notes} rows={3} className="rounded-md border border-input bg-transparent p-2 text-sm" />
      </Field>
      <div aria-live="polite">{state.error && <p role="alert" className="text-sm text-destructive">{state.error}</p>}</div>
      <Button type="submit" disabled={pending} className="h-11">{pending ? "Saving…" : "Save outcome"}</Button>
    </form>
  );
}
