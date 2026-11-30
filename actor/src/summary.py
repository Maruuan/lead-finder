"""Run summary written to the key-value store key OUTPUT (spec §5.4)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from src.budget import Budget
from src.models import SCHEMA_VERSION


@dataclass
class RunSummary:
    mode: str
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    counts: Counter[str] = field(default_factory=Counter)
    skipped: list[dict[str, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    stopped_reason: str | None = None

    def skip(self, username: str, reason: str) -> None:
        self.skipped.append({"username": username, "reason": reason})
        self.counts["skipped"] += 1

    def error(self, message: str) -> None:
        self.errors.append(message[:500])

    def to_output(
        self, budget: Budget, own_compute_usd: float | None, kv_store_id: str | None
    ) -> dict[str, Any]:
        sub = float(budget.spent_usd)
        own = own_compute_usd or 0.0
        return {
            "schemaVersion": SCHEMA_VERSION,
            "mode": self.mode,
            "startedAt": self.started_at.isoformat(),
            "finishedAt": datetime.now(UTC).isoformat(),
            "counts": dict(self.counts),
            "skipped": self.skipped,
            "skippedByReason": dict(Counter(s["reason"].split(":")[0] for s in self.skipped)),
            "errors": self.errors,
            "stoppedReason": self.stopped_reason,
            "estimatedCostUsd": round(sub + own, 4),
            "costBreakdown": {
                "subActorsUsd": round(sub, 4),
                "orchestratorComputeUsd": round(own, 4) if own_compute_usd is not None else None,
                "budgetUsd": float(budget.cap_usd),
                "calls": budget.calls,
            },
            "keyValueStoreId": kv_store_id,
        }
