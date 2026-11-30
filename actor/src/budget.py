"""Spend tracking against maxBudgetUsd (spec §5.5, DECISIONS D-15).

Before each paid sub-actor call the caller asks for an estimate to be reserved;
the call gets `max_total_charge_usd` = what is left, so the platform itself
aborts a sub-run that would overshoot. After the call the actual charge
(`usage_total_usd` from the run) replaces the estimate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

# Prices per event, verified 2026-11-30 from each actor's pricing (FREE tier,
# the highest, so estimates are conservative). See docs/upstream-schemas.md.
PRICES_USD: dict[str, dict[str, Decimal]] = {
    "apify/instagram-profile-scraper": {"profile": Decimal("0.0026")},
    "apify/instagram-post-scraper": {"post": Decimal("0.0017"), "post-details": Decimal("0.0010")},
    "apify/instagram-reel-scraper": {"reel": Decimal("0.0026"), "actor-start": Decimal("0.0010")},
    "apify/instagram-search-scraper": {"result": Decimal("0.0027")},
    "apify/instagram-hashtag-scraper": {"result": Decimal("0.0026")},
}

# Never start a paid call with less than this left: the sub-actor would be
# aborted almost immediately and still bill its minimum.
MIN_CALL_BUDGET = Decimal("0.01")


class BudgetExceeded(Exception):
    """Raised when a call can't be afforded; the run stops cleanly with partial results."""


@dataclass
class Budget:
    cap_usd: Decimal
    spent_usd: Decimal = Decimal("0")
    calls: list[dict[str, object]] = field(default_factory=list)

    @property
    def remaining(self) -> Decimal:
        return max(Decimal("0"), self.cap_usd - self.spent_usd)

    def estimate(self, actor: str, events: dict[str, int]) -> Decimal:
        prices = PRICES_USD.get(actor, {})
        return sum((prices.get(e, Decimal("0")) * n for e, n in events.items()), Decimal("0"))

    def affordable_count(
        self, actor: str, per_item_events: dict[str, int], fixed: Decimal = Decimal("0")
    ) -> int:
        """How many items (e.g. profiles) fit in the remaining budget."""
        unit = self.estimate(actor, per_item_events)
        if unit <= 0:
            return 10**9
        left = self.remaining - fixed
        return max(0, int(left / unit))

    def reserve(self, actor: str, events: dict[str, int]) -> Decimal:
        """Check the estimate fits; returns the cap to pass as max_total_charge_usd."""
        est = self.estimate(actor, events)
        if self.remaining < max(est, MIN_CALL_BUDGET):
            raise BudgetExceeded(
                f"{actor}: estimated ${est:.4f}, only ${self.remaining:.4f} left of ${self.cap_usd}"
            )
        return self.remaining

    def record(
        self, actor: str, events: dict[str, int], actual_usd: float | None, run_id: str | None
    ) -> None:
        est = self.estimate(actor, events)
        charged = Decimal(str(actual_usd)) if actual_usd is not None else est
        self.spent_usd += charged
        self.calls.append(
            {
                "actor": actor,
                "runId": run_id,
                "requested": events,
                "estimatedUsd": float(est),
                "chargedUsd": float(charged),
                "actualKnown": actual_usd is not None,
            }
        )
