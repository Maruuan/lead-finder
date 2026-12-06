"""Run-wide spend tracking and hard budget enforcement.

Spend = actual charges of finished sub-runs (their `usageTotalUsd`) + this run's own compute
(estimated from memory x elapsed time). Before each paid call we size it so that the worst
case still fits the remaining budget, and pass that as the sub-run's `max_total_charge_usd`.
"""

from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass, field

CU_USD = 0.4  # Apify compute unit (1 GB x 1 h), pay-as-you-go
SAFETY = 0.9  # never plan to use the last 10% (price drift, rounding)


class BudgetExhausted(Exception):
    pass


@dataclass
class SubRun:
    actor: str
    run_id: str | None
    items: int
    cost_usd: float
    status: str


@dataclass
class Budget:
    max_usd: float
    memory_mb: int = field(default_factory=lambda: int(os.environ.get("ACTOR_MEMORY_MBYTES", "512")))
    started: float = field(default_factory=time.monotonic)
    sub_runs: list[SubRun] = field(default_factory=list)

    def own_compute_usd(self) -> float:
        hours = (time.monotonic() - self.started) / 3600
        return self.memory_mb / 1024 * hours * CU_USD

    @property
    def sub_run_usd(self) -> float:
        return sum(r.cost_usd for r in self.sub_runs)

    @property
    def spent_usd(self) -> float:
        return self.sub_run_usd + self.own_compute_usd()

    @property
    def remaining_usd(self) -> float:
        return max(0.0, self.max_usd * SAFETY - self.spent_usd)

    def affordable_items(self, per_item_usd: float, fixed_usd: float = 0.0, wanted: int | None = None) -> int:
        """How many items we may request so the worst case still fits. 0 = can't afford any."""
        left = self.remaining_usd - fixed_usd
        if left <= 0 or per_item_usd <= 0:
            return 0 if left <= 0 else (wanted or 0)
        n = math.floor(left / per_item_usd)
        return min(n, wanted) if wanted is not None else n

    def record(self, run: SubRun) -> None:
        self.sub_runs.append(run)
