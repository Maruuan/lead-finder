"use client";

import { useActionState } from "react";
import { endRetainerAction, saveAnalyticsSettingsAction, type AnalyticsState } from "@/app/actions/analytics";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { AnalyticsSettings } from "@/lib/analytics";

const Err = ({ m }: { m?: string }) => (m ? <p className="text-sm text-destructive">{m}</p> : null);

const GROUPS: { title: string; note?: string; fields: { key: keyof AnalyticsSettings; label: string; hint?: string }[] }[] = [
  {
    title: "Cost assumptions",
    note: "Tool spend (AI, search, scraping) is logged automatically in USD. Field and other costs aren't, so enter your own figures. 0 means not entered yet.",
    fields: [
      { key: "usd_to_egp", label: "USD → EGP rate", hint: "Converts logged tool spend" },
      { key: "field_cost_per_visit_egp", label: "Field cost per visit (EGP)", hint: "e.g. printed material, a gift" },
      { key: "field_cost_per_day_egp", label: "Field cost per field day (EGP)", hint: "e.g. transport, staff day rate" },
      { key: "other_costs_egp_per_month", label: "Other acquisition costs per month (EGP)", hint: "Counted in customer acquisition cost" },
    ],
  },
  {
    title: "Definitions",
    fields: [
      { key: "high_priority_min_score", label: "High-priority score (0–100)", hint: "Lead score at or above this counts as high priority" },
      { key: "retention_days", label: "Retention checkpoint (days)", hint: "Still a client this many days after winning" },
    ],
  },
  {
    title: "Monthly pilot targets",
    note: "From your plan. Over longer periods the target is scaled to the number of months.",
    fields: [
      { key: "target_researched", label: "Clinics researched" },
      { key: "target_high_priority_min", label: "High-priority clinics (from)" },
      { key: "target_high_priority_max", label: "High-priority clinics (to)" },
      { key: "target_visits", label: "Field visits" },
      { key: "target_clients", label: "Signed clients" },
    ],
  },
];

export function AnalyticsSettingsForm({ current }: { current: AnalyticsSettings }) {
  const [state, action, pending] = useActionState<AnalyticsState, FormData>(saveAnalyticsSettingsAction, {});
  const v = state.values ?? {};
  const e = state.fieldErrors ?? {};
  return (
    <form action={action} className="flex flex-col gap-5">
      {GROUPS.map((g) => (
        <fieldset key={g.title} className="flex flex-col gap-3">
          <legend className="mb-1 font-medium">{g.title}</legend>
          {g.note && <p className="-mt-1 text-xs text-muted-foreground">{g.note}</p>}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {g.fields.map((f) => (
              <div key={f.key} className="flex flex-col gap-1.5">
                <Label htmlFor={`a-${f.key}`}>{f.label}</Label>
                <Input id={`a-${f.key}`} name={f.key} inputMode="decimal" defaultValue={v[f.key] ?? String(current[f.key])} aria-invalid={!!e[f.key]} aria-describedby={f.hint ? `a-${f.key}-h` : undefined} />
                {f.hint && <p id={`a-${f.key}-h`} className="text-xs text-muted-foreground">{f.hint}</p>}
                <Err m={e[f.key]} />
              </div>
            ))}
          </div>
        </fieldset>
      ))}
      <div aria-live="polite">
        {state.error && <p role="alert" className="text-sm text-destructive">{state.error}</p>}
        {state.ok && <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">{state.ok}</p>}
      </div>
      <div><Button type="submit" disabled={pending}>{pending ? "Saving…" : "Save assumptions"}</Button></div>
    </form>
  );
}

export function EndRetainerForm({ opportunityId }: { opportunityId: string }) {
  const [state, action, pending] = useActionState<AnalyticsState, FormData>(endRetainerAction, {});
  const v = state.values ?? {};
  const e = state.fieldErrors ?? {};
  if (state.ok) return <p role="status" className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200">{state.ok}</p>;
  return (
    <form action={action} className="flex flex-col gap-3">
      <input type="hidden" name="opportunityId" value={opportunityId} />
      <div className="grid gap-3 sm:grid-cols-[auto_1fr]">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="endedOn">Ended on</Label>
          <Input id="endedOn" name="endedOn" type="date" defaultValue={v.endedOn} aria-invalid={!!e.endedOn} />
          <Err m={e.endedOn} />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="reason">Why it ended</Label>
          <Input id="reason" name="reason" defaultValue={v.reason} aria-invalid={!!e.reason} />
          <Err m={e.reason} />
        </div>
      </div>
      <div aria-live="polite">{state.error && <p role="alert" className="text-sm text-destructive">{state.error}</p>}</div>
      <div><Button type="submit" variant="outline" disabled={pending}>{pending ? "Saving…" : "Record retainer ended"}</Button></div>
    </form>
  );
}
