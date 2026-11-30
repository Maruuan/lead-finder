"""Mode enrich_leads: usernames → profile + light metrics (filters applied)."""

from __future__ import annotations

from src.budget import BudgetExceeded
from src.context import RunContext
from src.enrichment import evaluate, output_item
from src.sources.apify_official import PROFILE, PROFILE_BATCH


async def run(ctx: RunContext) -> None:
    inp, s = ctx.inp, ctx.summary
    excluded = set(inp.exclude_usernames)
    todo = [u for u in inp.usernames if u not in excluded]
    for u in inp.usernames:
        if u in excluded:
            s.skip(u, "excluded")

    for i in range(0, len(todo), PROFILE_BATCH):
        batch = todo[i : i + PROFILE_BATCH]
        fits = ctx.budget.affordable_count(PROFILE, {"profile": 1})
        if fits < len(batch):
            batch = batch[:fits]
            if not batch:
                raise BudgetExceeded("no budget left for more profiles")
        profiles = {p.username: p for p in await ctx.source.get_profiles(batch)}
        for u in batch:
            profile = profiles.get(u)
            if profile is None:
                s.skip(u, "not_found")
                continue
            reason, detection, found = await evaluate(profile, inp)
            if reason:
                s.skip(u, reason)
                continue
            await ctx.push(output_item(profile, "input", ["input"], detection, found))
            s.counts["accounts"] += 1
        if len(batch) < len(todo[i : i + PROFILE_BATCH]):
            raise BudgetExceeded("budget ran out before all usernames were enriched")
