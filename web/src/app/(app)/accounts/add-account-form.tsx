"use client";

import { useActionState, useState } from "react";
import { addAccountAction, type AddAccountState } from "@/app/actions/accounts";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { AnalyzePrices } from "@/lib/settings";

export function AddAccountForm({ prices }: { prices: AnalyzePrices }) {
  const [state, action, pending] = useActionState<AddAccountState, FormData>(addAccountAction, {});
  const [maxPosts, setMaxPosts] = useState(30);
  // Same formula as the server (lib/settings.ts estimateAnalyze; prices from Settings).
  const estimate = prices.profileUsd + prices.postUsd * maxPosts + prices.overheadUsd;

  return (
    <form action={action} className="flex flex-col gap-4 rounded-lg border bg-card p-5">
      <div className="grid gap-4 sm:grid-cols-[1fr_9rem]">
        <div className="flex flex-col gap-2">
          <Label htmlFor="username">Instagram username or profile URL</Label>
          <Input id="username" name="username" placeholder="@brand or https://instagram.com/brand" required autoComplete="off" />
        </div>
        <div className="flex flex-col gap-2">
          <Label htmlFor="maxPosts">Posts to analyze</Label>
          <Input id="maxPosts" name="maxPosts" type="number" min={1} max={200} value={maxPosts}
            onChange={(e) => setMaxPosts(Math.max(1, Math.min(200, Number(e.target.value) || 1)))} />
        </div>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" name="refresh" className="size-4" />
        Refresh (scrape again even if cached)
      </label>
      {state.needsConfirm && (
        <label className="flex items-center gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200">
          <input type="checkbox" name="confirm" className="size-4" required />
          This run is estimated at ${state.needsConfirm.estimateUsd.toFixed(2)}, above your confirmation threshold. Tick to confirm.
        </label>
      )}
      <div aria-live="polite">{state.error && <p className="text-sm text-destructive">{state.error}</p>}</div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          Estimated cost ≈ <span className="font-medium text-foreground">${estimate.toFixed(2)}</span> (Apify). Cached accounts cost nothing.
        </p>
        <Button type="submit" disabled={pending}>{pending ? "Starting…" : "Analyze account"}</Button>
      </div>
    </form>
  );
}
