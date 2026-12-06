"use client";

import { useActionState } from "react";
import { researchClinicAction, researchNewClinicsAction, rescoreAllAction, type ResearchState } from "@/app/actions/clinics";
import { Button } from "@/components/ui/button";

const ACTIONS = { one: researchClinicAction, allNew: researchNewClinicsAction, rescore: rescoreAllAction } as const;

export function ResearchButton({ kind, label, clinicId, variant = "default" }: {
  kind: keyof typeof ACTIONS; label: string; clinicId?: string; variant?: "default" | "outline";
}) {
  const [state, action, pending] = useActionState<ResearchState, FormData>(ACTIONS[kind], {});
  return (
    <form action={action} className="flex flex-col items-start gap-1">
      {clinicId && <input type="hidden" name="clinicId" value={clinicId} />}
      <Button type="submit" variant={variant} disabled={pending}>{pending ? "Starting…" : label}</Button>
      <div aria-live="polite">{state.error && <p className="text-sm text-destructive">{state.error}</p>}</div>
    </form>
  );
}
