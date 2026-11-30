"""ig-lead-finder: entry point. Validates input, runs one mode, writes OUTPUT."""

from __future__ import annotations

import logging
import os
from decimal import Decimal
from typing import Any

from apify import Actor
from pydantic import ValidationError

from src.budget import Budget, BudgetExceeded
from src.context import RunContext
from src.models import ActorInput, Mode
from src.modes import analyze_account, enrich_leads, find_leads
from src.sources.apify_official import ApifyOfficialSource
from src.sources.fixtures import FixtureRunner
from src.sources.runner import ActorRunner, ApifyActorRunner
from src.summary import RunSummary

log = logging.getLogger(__name__)

MODES = {
    Mode.ANALYZE_ACCOUNT: analyze_account.run,
    Mode.FIND_LEADS: find_leads.run,
    Mode.ENRICH_LEADS: enrich_leads.run,
}

# Kept back from maxBudgetUsd for this orchestrator's own compute (256 MB, a few
# minutes ≈ $0.01) so the total stays under the cap.
ORCHESTRATOR_RESERVE_USD = Decimal("0.02")


class KvMediaStore:
    def __init__(self, store: Any) -> None:
        self.store = store

    async def set_value(self, key: str, value: bytes, content_type: str) -> None:
        await self.store.set_value(key, value, content_type=content_type)

    async def public_url(self, key: str) -> str:
        return str(await self.store.get_public_url(key))


async def _own_compute_usd() -> float | None:
    run_id = Actor.configuration.actor_run_id
    if not run_id or not Actor.is_at_home():
        return None
    try:
        run = await Actor.apify_client.run(run_id).get()
    except Exception:  # noqa: BLE001
        return None
    return run.usage_total_usd if run else None


async def main() -> None:
    async with Actor:
        raw = await Actor.get_input() or {}
        try:
            inp = ActorInput.model_validate(raw)
        except ValidationError as exc:
            msg = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'input'}: {e['msg']}" for e in exc.errors()
            )
            await Actor.fail(status_message=f"Invalid input: {msg}")
            return

        cap = max(Decimal("0.01"), Decimal(str(inp.max_budget_usd)) - ORCHESTRATOR_RESERVE_USD)
        budget = Budget(cap_usd=cap)
        fixtures = os.environ.get("IG_LEAD_FINDER_FIXTURES")
        runner: ActorRunner = (
            FixtureRunner(fixtures, budget) if fixtures else ApifyActorRunner(budget)
        )
        if fixtures:
            log.warning("Using offline fixtures from %s (no real scraping, no cost)", fixtures)

        kv = await Actor.open_key_value_store()
        summary = RunSummary(mode=inp.mode.value)

        saved = 0

        async def push(item: dict[str, Any]) -> None:
            nonlocal saved
            await Actor.push_data(item)
            saved += 1
            await Actor.set_status_message(
                f"{inp.mode.value}: {saved} accounts saved, ${budget.spent_usd:.3f} spent"
            )

        ctx = RunContext(
            inp=inp,
            source=ApifyOfficialSource(runner),
            budget=budget,
            summary=summary,
            push=push,
            media_store=KvMediaStore(kv),
        )

        failure: BaseException | None = None
        try:
            await MODES[inp.mode](ctx)
        except BudgetExceeded as exc:
            summary.stopped_reason = f"budget: {exc}"
            log.warning("Stopped at budget cap: %s", exc)
        except Exception as exc:  # noqa: BLE001 - always write OUTPUT, then fail
            summary.error(f"fatal: {exc!r}")
            failure = exc

        output = summary.to_output(budget, await _own_compute_usd(), getattr(kv, "id", None))
        await Actor.set_value("OUTPUT", output)
        done = (
            f"{inp.mode.value} finished: {output['counts']}, ${output['estimatedCostUsd']:.3f}"
            + (f" (stopped: {summary.stopped_reason})" if summary.stopped_reason else "")
        )
        if failure:
            await Actor.fail(exception=failure, status_message=f"Failed: {failure}")
            return
        await Actor.set_status_message(done, is_terminal=True)
