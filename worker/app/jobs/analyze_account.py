"""Job `analyze_account`: actor analyze_account -> Postgres + /data/media.

Flow: cache check -> budget checks -> run-sync (small) or async run (large / sync timeout)
-> ingest. An async run parks the job as waiting_external; the Apify webhook or the poller
re-queues it and this handler resumes with ctx.apify_run_id set.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select

from app.config import get_settings
from app.costs import ensure_monthly_budget, log_usage
from app.db import session
from app.jobs.context import JobContext, WaitingExternal
from app.models import Account
from app.scraper.client import TERMINAL, ScraperClient, SyncTimeout, run_cost_usd
from app.scraper.ingest import MediaStats, store_post_media, store_profile_pic, upsert_account, upsert_posts
from app.settings_store import apify_prices, budget, cache_window_days
from app.usernames import normalize_username

log = logging.getLogger(__name__)
SYNC_MAX_POSTS = 60  # beyond this a run may exceed run-sync's 300 s limit -> go async


def estimate_usd(max_posts: int) -> float:
    per_1k = (apify_prices().get("per_1k") or {})
    profile = float(per_1k.get("profile", 2.6)) / 1000
    post = float(per_1k.get("post", 2.7)) / 1000
    return profile + post * max_posts + 0.02  # + orchestrator compute and reel re-fetches


def make_client() -> ScraperClient:
    cfg = get_settings()
    return ScraperClient(cfg.apify_token, cfg.apify_actor_id, cfg.apify_api_base_url)


def run(ctx: JobContext) -> dict[str, Any]:
    client = make_client()
    if ctx.apify_run_id:  # resumed after the external run finished
        return _resume(ctx, client)

    username = normalize_username(str(ctx.params.get("username", "")))
    if not username:
        raise ValueError(f"Not a valid Instagram username: {ctx.params.get('username')!r}")
    force = bool(ctx.params.get("force_refresh"))
    max_posts = int(ctx.params.get("max_posts", 30))

    with session() as s:
        acc = s.execute(select(Account).where(Account.username == username)).scalar_one_or_none()
        fresh_until = (acc.last_scraped_at + timedelta(days=cache_window_days())) if acc and acc.last_scraped_at else None
        if acc is not None and fresh_until and fresh_until > datetime.now(UTC) and not force:
            acc.is_seed = True  # e.g. a known lead promoted to a seed: no new scrape needed
            return {"cached": True, "account_username": username, "fresh_until": fresh_until.isoformat()}

    est = estimate_usd(max_posts)
    ensure_monthly_budget(est)
    cap = budget()["per_job_cap_usd"]
    run_input = {
        "mode": "analyze_account",
        "seedUsername": username,
        "maxPostsPerAccount": max_posts,
        "downloadMedia": True,
        "scanWebsiteForContacts": True,
        "maxBudgetUsd": cap,
        "pricingTier": (apify_prices().get("plan") or "FREE").upper(),
    }
    ctx.update_params(estimate_usd=est)

    if max_posts > SYNC_MAX_POSTS:
        return _start_async(ctx, client, run_input, cap)

    ctx.progress(10, f"Scraping @{username} on Apify (up to {max_posts} posts)…")
    started = datetime.now().astimezone()
    try:
        res = client.run_sync(run_input, max_charge_usd=cap)
    except SyncTimeout:
        # The run keeps going on Apify after the 408: park the job and pick it up when it finishes.
        found = client.find_recent_run(started, terminal_only=False)
        if found is None:
            raise
        raise WaitingExternal(str(found["id"]), "Still running on Apify…") from None
    return _ingest(ctx, client, res.items, res.run, username, latency_ms=res.latency_ms)


def _start_async(ctx: JobContext, client: ScraperClient, run_input: dict[str, Any], cap: float) -> dict[str, Any]:
    cfg = get_settings()
    hook = f"{cfg.public_base_url.rstrip('/')}/api/webhooks/apify" if cfg.public_base_url and cfg.apify_webhook_secret else None
    started = client.start(run_input, max_charge_usd=cap, webhook_url=hook, webhook_secret=cfg.apify_webhook_secret)
    log_usage(job_id=ctx.job_id, provider="apify", operation="actor:start", units={"run_id": started["id"], "mode": run_input["mode"]})
    raise WaitingExternal(str(started["id"]), "Running on Apify" + ("" if hook else " (checking every minute)"))


def _resume(ctx: JobContext, client: ScraperClient) -> dict[str, Any]:
    assert ctx.apify_run_id
    ctx.progress(60, "Apify run finished, fetching results…")
    run_info = client.get_run(ctx.apify_run_id)
    if run_info.get("status") not in TERMINAL:  # early/duplicate notification: keep waiting
        raise WaitingExternal(ctx.apify_run_id, "Still running on Apify…")
    if run_info.get("status") != "SUCCEEDED":
        out = client.run_output(run_info)
        _log_run(ctx, run_info, out, items=0)
        raise RuntimeError(f"Apify run {ctx.apify_run_id} ended {run_info.get('status')}: {run_info.get('statusMessage') or ''}")
    items = client.dataset_items(str(run_info["defaultDatasetId"]))
    username = normalize_username(str(ctx.params.get("username", ""))) or ""
    return _ingest(ctx, client, items, run_info, username, latency_ms=None)


def _log_run(ctx: JobContext, run_info: dict[str, Any] | None, out: dict[str, Any] | None, *, items: int,
             latency_ms: int | None = None) -> float | None:
    actual = run_cost_usd(run_info, out)
    log_usage(
        job_id=ctx.job_id, provider="apify", operation="actor:analyze_account",
        units={"run_id": (run_info or {}).get("id"), "items": items, "sub_runs": len((out or {}).get("subRuns") or [])},
        estimated_usd=float(ctx.params.get("estimate_usd") or 0), actual_usd=actual,
        status="ok" if run_info and run_info.get("status") == "SUCCEEDED" else "failed", latency_ms=latency_ms,
    )
    return actual


def _ingest(ctx: JobContext, client: ScraperClient, items: list[dict[str, Any]], run_info: dict[str, Any] | None,
            username: str, *, latency_ms: int | None) -> dict[str, Any]:
    out = client.run_output(run_info) if run_info else None
    cost = _log_run(ctx, run_info, out, items=len(items), latency_ms=latency_ms)
    item = next((i for i in items if str(i.get("username", "")).lower() == username), None)
    if item is None:
        reasons = {s["username"]: s["reason"] for s in ((out or {}).get("skipped") or {}).get("items", [])}
        why = {"private": "the account is private", "not_found_or_unavailable": "the account was not found"}.get(
            reasons.get(username, ""), "the scraper returned no data"
        )
        raise RuntimeError(f"Could not analyze @{username}: {why}.")

    ctx.progress(70, "Saving profile and posts…")
    stats = MediaStats()
    with session() as s, httpx.Client(headers={"User-Agent": "Mozilla/5.0"}) as http:
        acc = upsert_account(s, item, seed=True, full=True)
        posts = upsert_posts(s, acc, list(item.get("posts") or []), light=False)
        store_profile_pic(s, acc, item.get("profilePicUrl"), http)
        store_id = item.get("mediaStoreId")
        total = max(1, len(posts))
        for n, p in enumerate(item.get("posts") or []):
            row = posts.get(str(p.get("id")))
            if row is not None and store_id and p.get("mediaKeys"):
                store_post_media(s, client, str(store_id), row, list(p["mediaKeys"]), stats)
            if n % 5 == 0:
                ctx.progress(70 + int(25 * n / total), f"Downloading media {n + 1}/{total}…")
        account_id = acc.id
    log_usage(job_id=ctx.job_id, provider="apify", operation="kv_download",
              units={"files": stats.files, "bytes": stats.bytes, "cached": stats.skipped_cached, "errors": len(stats.errors)})
    return {
        "account_username": username,
        "account_id": account_id,
        "posts": len(posts),
        "media_files": stats.files,
        "media_errors": stats.errors[:20],
        "cost_usd": cost,
        "apify_run_id": (run_info or {}).get("id"),
        "aborted_reason": (out or {}).get("abortedReason"),
        "actor_errors": ((out or {}).get("errors") or [])[:20],
    }
