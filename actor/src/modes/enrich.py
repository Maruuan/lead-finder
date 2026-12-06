"""Mode enrich_leads: usernames -> profile + light metrics (no filters, no media)."""

from __future__ import annotations

from src.budget import BudgetExhausted
from src.context import RunContext
from src.modes.common import evaluate_profile

BATCH = 50


async def enrich_leads(ctx: RunContext) -> None:
    s = ctx.summary
    excluded = set(ctx.inp.exclude_usernames)
    todo = [u for u in ctx.inp.usernames if u not in excluded]
    for u in ctx.inp.usernames:
        if u in excluded:
            s.skip(u, "excluded")
    try:
        for i in range(0, len(todo), BATCH):
            if ctx.stopped:
                break
            batch = todo[i : i + BATCH]
            res = await ctx.source.profiles(batch)
            s.inc("profiles", len(res.items))
            for e in res.errors:
                s.error(e.step, e.message, e.username)
            for u in res.missing:
                s.skip(u, "not_found_or_unavailable")
            for p in res.items:
                if p.is_private:
                    s.skip(p.username, "private")
                    continue
                item = await evaluate_profile(ctx, p, "input", [], apply_filters=False)
                if item:
                    await ctx.emit(item)
            if res.truncated_by_budget:
                raise BudgetExhausted("enrichment truncated by budget")
    except BudgetExhausted:
        s.aborted_reason = "budget"
