"""Runs an official Apify actor with budget control, retries and cost recording."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any, Protocol

from apify import Actor

from src.budget import Budget, BudgetExceeded
from src.retry import PermanentError, with_retries

log = logging.getLogger(__name__)

RETRYABLE_STATUSES = {"FAILED", "TIMED-OUT", "TIMED_OUT"}


class ActorRunner(Protocol):
    async def run(
        self, actor_id: str, run_input: dict[str, Any], events: dict[str, int]
    ) -> list[dict[str, Any]]: ...


class ApifyActorRunner:
    """Calls sub-actors via Actor.call (billed to the account running this actor)."""

    def __init__(self, budget: Budget, timeout: timedelta = timedelta(minutes=30)) -> None:
        self.budget = budget
        self.timeout = timeout

    async def run(
        self, actor_id: str, run_input: dict[str, Any], events: dict[str, int]
    ) -> list[dict[str, Any]]:
        async def attempt() -> list[dict[str, Any]]:
            cap = self.budget.reserve(actor_id, events)
            run = await Actor.call(
                actor_id,
                run_input,
                max_total_charge_usd=cap,
                timeout=self.timeout,
                logger=None,
                abort_with_parent=True,
            )
            if run is None:
                raise RuntimeError(f"{actor_id}: no run returned")
            status = str(getattr(run.status, "value", run.status)).upper()
            self.budget.record(actor_id, events, run.usage_total_usd, run.id)
            items = [
                item
                async for item in Actor.apify_client.dataset(run.default_dataset_id).iterate_items(
                    clean=True
                )
            ]
            log.info(
                "%s run %s: %s, %d items, charged $%s",
                actor_id,
                run.id,
                status,
                len(items),
                run.usage_total_usd,
            )
            if status in RETRYABLE_STATUSES and not items:
                raise RuntimeError(f"{actor_id}: run {run.id} ended {status}")
            # Aborted by the platform at max_total_charge_usd: keep what it produced.
            if status == "ABORTED" and self.budget.remaining <= 0:
                raise BudgetExceeded(f"{actor_id}: budget used up during run {run.id}")
            return items

        try:
            return await with_retries(attempt, what=actor_id, attempts=3)
        except (BudgetExceeded, PermanentError):
            raise
