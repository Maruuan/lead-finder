"""ig-lead-finder actor entry point."""

from __future__ import annotations

import logging
from typing import Any

from apify import Actor, Event
from pydantic import ValidationError

from src.budget import Budget, BudgetExhausted
from src.config import RunInput
from src.context import RunContext
from src.detect import Contacts
from src.media import download_post_media
from src.models import Post
from src.modes.analyze import analyze_account
from src.modes.enrich import enrich_leads
from src.modes.find_leads import find_leads
from src.output import Summary
from src.sources.apify_official import ApifyOfficialSource
from src.website_contacts import new_client, scan_website

MODES = {"analyze_account": analyze_account, "find_leads": find_leads, "enrich_leads": enrich_leads}
log = logging.getLogger(__name__)


async def main() -> None:
    async with Actor:
        raw = await Actor.get_input() or {}
        try:
            inp = RunInput.model_validate(raw)
        except ValidationError as e:
            msg = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'input'}: {x['msg']}" for x in e.errors())
            await Actor.fail(status_message=f"Invalid input: {msg}")
            return

        budget = Budget(max_usd=inp.max_budget_usd)
        summary = Summary(mode=inp.mode, budget=budget)
        source = ApifyOfficialSource(budget, tier=inp.pricing_tier)
        await source.load_prices()
        kv = await Actor.open_key_value_store()

        async with new_client() as http:

            run_id = Actor.configuration.actor_run_id  # lets sync callers find this run's cost + OUTPUT

            async def push(item: dict[str, Any]) -> None:
                await Actor.push_data({**item, "actorRunId": run_id})

            async def media(posts: list[Post]) -> tuple[dict[str, list[str]], dict[str, list[str]], list[str]]:
                keys, errors = await download_post_media(posts, http)
                urls = {pid: [await kv.get_public_url(k) for k in ks] for pid, ks in keys.items()}
                return keys, urls, errors

            async def scan(url: str) -> Contacts:
                return await scan_website(url, http)

            ctx = RunContext(inp, source, budget, summary, push, media, scan, media_store_id=kv.id)

            def on_abort(_: Any) -> None:
                ctx.stopped = True
                summary.aborted_reason = summary.aborted_reason or "aborted"

            Actor.on(Event.ABORTING, on_abort)
            await Actor.set_status_message(f"{inp.mode}: running (budget ${inp.max_budget_usd:.2f})")
            fatal: BaseException | None = None
            try:
                await MODES[inp.mode](ctx)
            except BudgetExhausted:
                summary.aborted_reason = "budget"
            except Exception as e:  # keep partial results + summary, then fail the run
                log.exception("run failed")
                summary.error("run", f"{type(e).__name__}: {e}")
                fatal = e

        out = summary.to_dict()
        await Actor.set_value("OUTPUT", out)
        status = (
            f"{inp.mode}: {out['counts'].get('output', 0)} account(s), "
            f"~${out['estimatedCostUsd']:.3f} spent"
            + (f", stopped: {summary.aborted_reason}" if summary.aborted_reason else "")
        )
        if fatal:
            await Actor.fail(status_message=f"Failed: {fatal} | {status}"[:1000], exception=fatal)
        else:
            await Actor.exit(status_message=status)
