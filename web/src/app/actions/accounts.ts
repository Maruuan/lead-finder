"use server";

import { redirect } from "next/navigation";
import { z } from "zod";
import { db } from "@/lib/db";
import { log } from "@/lib/log";
import { requireUser } from "@/lib/auth/session";
import { DEMO_MESSAGE, isDemo } from "@/lib/env";
import { cacheWindowDays, estimateAnalyzeUsd, getBudget } from "@/lib/settings";
import { normalizeUsername } from "@/lib/usernames";
import { enqueueJob } from "@/lib/worker";
import { monthSpendUsd } from "@/lib/queries";

export type AddAccountState = { error?: string; needsConfirm?: { estimateUsd: number } };

const schema = z.object({
  username: z.string().min(1).max(200),
  maxPosts: z.coerce.number().int().min(1).max(200).default(30),
  refresh: z.enum(["on"]).optional(),
  confirm: z.enum(["on"]).optional(),
});

const ACTIVE = ["queued", "running", "waiting_external"] as const;

/** Creates (or reuses) an analyze_account job and sends the user to its live progress page. */
export async function addAccountAction(_prev: AddAccountState, form: FormData): Promise<AddAccountState> {
  await requireUser();
  if (isDemo()) return { error: DEMO_MESSAGE };
  const parsed = schema.safeParse(Object.fromEntries(form));
  if (!parsed.success) return { error: "Enter an Instagram username or profile URL." };
  const username = normalizeUsername(parsed.data.username);
  if (!username) return { error: "That doesn't look like an Instagram username (letters, digits, dot, underscore; max 30)." };
  const force = parsed.data.refresh === "on";
  const maxPosts = parsed.data.maxPosts;

  // 1) Already being scraped? Go watch that job instead of paying twice.
  const running = await db().job.findFirst({
    where: { type: "analyze_account", status: { in: [...ACTIVE] }, params: { path: ["username"], equals: username } },
    orderBy: { createdAt: "desc" },
  });
  if (running) redirect(`/jobs/${running.id}`);

  // 2) Fresh in cache and no Refresh requested? Open the account page, no job, no cost.
  const acc = await db().account.findUnique({ where: { username } });
  const windowMs = (await cacheWindowDays()) * 86_400_000;
  if (!force && acc?.lastScrapedAt && Date.now() - acc.lastScrapedAt.getTime() < windowMs) {
    if (!acc.isSeed) await db().account.update({ where: { id: acc.id }, data: { isSeed: true } });
    redirect(`/accounts/${username}`);
  }

  // 3) Cost guard rails: monthly cap (hard) and confirmation above the threshold.
  const [estimate, budget, spent] = await Promise.all([estimateAnalyzeUsd(maxPosts), getBudget(), monthSpendUsd()]);
  if (spent + estimate > budget.monthly_cap_usd) {
    return { error: `This would exceed the monthly budget ($${spent.toFixed(2)} spent of $${budget.monthly_cap_usd}). Raise it in Settings.` };
  }
  if (estimate > budget.confirm_above_usd && parsed.data.confirm !== "on") {
    return { needsConfirm: { estimateUsd: estimate } };
  }

  const job = await db().job.create({
    data: {
      type: "analyze_account",
      stage: "Queued",
      params: { username, force_refresh: force, max_posts: maxPosts },
      budgetCapUsd: budget.per_job_cap_usd,
      accountId: acc?.id ?? null,
    },
  });
  try {
    await enqueueJob(job.id);
  } catch (e) {
    log.error("enqueue failed", { jobId: job.id, err: String(e) });
    await db().job.update({ where: { id: job.id }, data: { status: "failed", error: "Could not reach the worker.", finishedAt: new Date() } });
  }
  redirect(`/jobs/${job.id}`);
}

/** Retry = a new job with the same type and params (the failed one stays for the record). */
export async function retryJobAction(form: FormData): Promise<void> {
  await requireUser();
  if (isDemo()) redirect("/jobs");
  const id = String(form.get("jobId") ?? "");
  const old = await db().job.findUnique({ where: { id } });
  if (!old || !["failed", "aborted_budget", "canceled"].includes(old.status)) redirect("/jobs");
  const job = await db().job.create({
    data: { type: old.type, params: old.params ?? {}, stage: "Queued", budgetCapUsd: old.budgetCapUsd, accountId: old.accountId },
  });
  await enqueueJob(job.id).catch(async () => {
    await db().job.update({ where: { id: job.id }, data: { status: "failed", error: "Could not reach the worker.", finishedAt: new Date() } });
  });
  redirect(`/jobs/${job.id}`);
}

/** "Refresh" button on the account page: same flow as the form, cache bypassed. */
export async function refreshAccountAction(form: FormData): Promise<void> {
  await requireUser();
  const fd = new FormData();
  fd.set("username", String(form.get("username") ?? ""));
  fd.set("maxPosts", String(form.get("maxPosts") ?? "30"));
  fd.set("refresh", "on");
  fd.set("confirm", "on"); // the button itself states the estimate
  const res = await addAccountAction({}, fd); // redirects on success
  redirect(`/accounts/${String(form.get("username"))}?error=${encodeURIComponent(res.error ?? "Could not start refresh")}`);
}
