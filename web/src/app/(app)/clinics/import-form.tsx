"use client";

import { useActionState } from "react";
import { importClinicsAction, type ImportState } from "@/app/actions/clinics";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";

export function ImportForm() {
  const [state, action, pending] = useActionState<ImportState, FormData>(importClinicsAction, {});
  return (
    <form action={action} className="flex flex-col gap-3 rounded-lg border bg-card p-5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="file">Import clinics from CSV</Label>
        <input id="file" name="file" type="file" accept=".csv,text/csv" required
          className="text-sm file:mr-3 file:rounded-md file:border file:border-input file:bg-transparent file:px-3 file:py-1.5 file:text-sm" />
        <p className="text-xs text-muted-foreground">
          Arabic or English headers. Recognised columns: name, branch, address, area, city, phone, email, website, instagram,
          specialty, maps link, lat/lng, contact name/role/phone/email, notes. Duplicates are merged; unclear matches are listed for review.
        </p>
      </div>
      <div aria-live="polite">{state.error && <p className="text-sm text-destructive">{state.error}</p>}</div>
      <div><Button type="submit" disabled={pending}>{pending ? "Uploading…" : "Import"}</Button></div>
    </form>
  );
}
