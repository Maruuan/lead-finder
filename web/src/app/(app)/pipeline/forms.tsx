"use client";

import { useActionState, useState } from "react";
import { addToPipelineAction, changeStageAction, decideApprovalAction, type DeskState } from "@/app/actions/pipeline";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DECISIONS, STAGE_LABEL, STAGES, type Decision, type Stage } from "@/lib/pipeline";

const select = "h-10 w-full rounded-md border border-input bg-transparent px-2 text-sm";
const Err = ({ m }: { m?: string }) => (m ? <p className="text-sm text-destructive">{m}</p> : null);

export function DecisionForm({ approvalId, recommended }: { approvalId: string; recommended: Decision | null }) {
  const [state, action, pending] = useActionState<DeskState, FormData>(decideApprovalAction, {});
  const d = state.values ?? {};
  const [decision, setDecision] = useState<Decision | "">((d.decision as Decision) ?? "");
  const e = state.fieldErrors ?? {};
  if (state.ok) return <p role="status" className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200">{state.ok}</p>;
  return (
    <form action={action} className="flex flex-col gap-3">
      <input type="hidden" name="approvalId" value={approvalId} />
      <fieldset className="flex flex-wrap gap-2">
        <legend className="sr-only">Your decision</legend>
        {(Object.keys(DECISIONS) as Decision[]).map((k) => (
          <label key={k} className={`flex min-h-10 cursor-pointer items-center gap-2 rounded-md border px-3 text-sm ${decision === k ? "border-primary bg-accent" : ""}`}>
            <input type="radio" name="decision" value={k} required defaultChecked={d.decision === k} onChange={() => setDecision(k)} className="size-4" />
            {DECISIONS[k].label}{recommended === k && <span className="text-xs text-muted-foreground">(suggested)</span>}
          </label>
        ))}
      </fieldset>
      <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`note-${approvalId}`}>{decision === "reject" ? "Reason for closing" : "Note / next step (optional)"}</Label>
          <Input id={`note-${approvalId}`} name="note" defaultValue={d.note} aria-invalid={!!e.note} />
          <Err m={e.note} />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`fu-${approvalId}`}>{decision === "follow_up" ? "Follow up on" : "Due (optional)"}</Label>
          <Input id={`fu-${approvalId}`} name="followUpOn" type="date" defaultValue={d.followUpOn} aria-invalid={!!e.followUpOn} />
          <Err m={e.followUpOn} />
        </div>
      </div>
      <div aria-live="polite">{state.error && <p role="alert" className="text-sm text-destructive">{state.error}</p>}</div>
      <div><Button type="submit" disabled={pending}>{pending ? "Saving…" : "Decide"}</Button></div>
    </form>
  );
}

export function StageForm({ opp }: { opp: { id: string; stage: Stage; valueEgp: string | null; nextStep: string | null; nextStepOn: string | null; lostReason: string | null } }) {
  const [state, action, pending] = useActionState<DeskState, FormData>(changeStageAction, {});
  const d = state.values ?? {};
  const [stage, setStage] = useState<Stage>((d.stage as Stage) ?? opp.stage);
  const e = state.fieldErrors ?? {};
  const closed = opp.stage === "won" || opp.stage === "lost";
  return (
    <form action={action} className="flex flex-col gap-3">
      <input type="hidden" name="opportunityId" value={opp.id} />
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="stage">Stage</Label>
          <select id="stage" name="stage" className={select} defaultValue={d.stage ?? opp.stage} key={d.stage} onChange={(x) => setStage(x.target.value as Stage)} disabled={closed}>
            {STAGES.map((s) => <option key={s} value={s}>{STAGE_LABEL[s]}</option>)}
          </select>
          {closed && <input type="hidden" name="stage" value={opp.stage} />}
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="valueEgp">Deal value (EGP){stage === "won" ? "" : " — optional"}</Label>
          <Input id="valueEgp" name="valueEgp" inputMode="decimal" defaultValue={d.valueEgp ?? opp.valueEgp ?? ""} aria-invalid={!!e.valueEgp} />
          <Err m={e.valueEgp} />
        </div>
      </div>
      {stage === "lost" && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="lostReason">Why was it lost?</Label>
          <Input id="lostReason" name="lostReason" defaultValue={d.lostReason ?? opp.lostReason ?? ""} aria-invalid={!!e.lostReason} />
          <Err m={e.lostReason} />
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="nextStep">Next step</Label>
          <Input id="nextStep" name="nextStep" defaultValue={d.nextStep ?? opp.nextStep ?? ""} placeholder="e.g. Send audit summary" />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="nextStepOn">Due</Label>
          <Input id="nextStepOn" name="nextStepOn" type="date" defaultValue={d.nextStepOn ?? opp.nextStepOn ?? ""} />
        </div>
      </div>
      <div aria-live="polite">
        {state.error && <p role="alert" className="text-sm text-destructive">{state.error}</p>}
        {state.ok && <p role="status" className="text-sm text-emerald-700 dark:text-emerald-300">{state.ok}</p>}
      </div>
      <div><Button type="submit" disabled={pending}>{pending ? "Saving…" : "Save"}</Button></div>
    </form>
  );
}

export function AddToPipelineForm({ clinicId }: { clinicId: string }) {
  const [state, action, pending] = useActionState<DeskState, FormData>(addToPipelineAction, {});
  return (
    <form action={action} className="flex flex-wrap items-end gap-2">
      <input type="hidden" name="clinicId" value={clinicId} />
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="channel">Lead came from</Label>
        <select id="channel" name="channel" className={`${select} w-40`} defaultValue="inbound">
          <option value="inbound">Inbound</option><option value="field">Field visit</option><option value="remote">Remote</option>
        </select>
      </div>
      <Button type="submit" variant="outline" disabled={pending}>{pending ? "Adding…" : "Add to pipeline"}</Button>
      <div aria-live="polite" className="w-full">{state.error && <p className="text-sm text-destructive">{state.error}</p>}</div>
    </form>
  );
}
