"use client";

import { useActionState } from "react";
import { changePasswordAction, type FormState } from "@/app/actions/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const FIELDS = [
  { name: "current", label: "Current password", auto: "current-password" },
  { name: "next", label: "New password", auto: "new-password" },
  { name: "confirm", label: "Confirm new password", auto: "new-password" },
] as const;

export function ChangePasswordForm() {
  const [state, action, pending] = useActionState<FormState, FormData>(changePasswordAction, {});
  return (
    <form action={action} className="flex max-w-sm flex-col gap-4">
      {FIELDS.map((f) => (
        <div key={f.name} className="flex flex-col gap-2">
          <Label htmlFor={f.name}>{f.label}</Label>
          <Input id={f.name} name={f.name} type="password" autoComplete={f.auto} required minLength={f.name === "current" ? 1 : 12} />
        </div>
      ))}
      <div aria-live="polite">
        {state.error && <p className="text-sm text-destructive">{state.error}</p>}
        {state.ok && <p className="text-sm text-emerald-700 dark:text-emerald-300">{state.ok}</p>}
      </div>
      <Button type="submit" disabled={pending}>
        {pending ? "Saving…" : "Change password"}
      </Button>
    </form>
  );
}
