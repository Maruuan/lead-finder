"""api_usage logging, spend queries and budget guards."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, update

from app.db import session
from app.jobs.context import BudgetExceeded
from app.models import ApiUsage, Job
from app.settings_store import budget


def log_usage(
    *,
    job_id: uuid.UUID | None,
    provider: str,
    operation: str,
    units: dict[str, Any],
    estimated_usd: float = 0.0,
    actual_usd: float | None = None,
    status: str = "ok",
    latency_ms: int | None = None,
    model: str | None = None,
) -> None:
    """One row per external call. Also adds the cost to the job's spent_usd."""
    cost = Decimal(str(round(actual_usd if actual_usd is not None else estimated_usd, 5)))
    with session() as s:
        s.add(
            ApiUsage(
                job_id=job_id, provider=provider, operation=operation, model=model, units=units,
                estimated_usd=Decimal(str(round(estimated_usd, 5))),
                actual_usd=None if actual_usd is None else Decimal(str(round(actual_usd, 5))),
                status=status, latency_ms=latency_ms,
            )
        )
        if job_id is not None and cost:
            s.execute(update(Job).where(Job.id == job_id).values(spent_usd=Job.spent_usd + cost))


def month_spend_usd(now: datetime | None = None) -> float:
    n = now or datetime.now(UTC)
    start = datetime(n.year, n.month, 1, tzinfo=UTC)
    amount = func.coalesce(ApiUsage.actual_usd, ApiUsage.estimated_usd)
    with session() as s:
        total = s.execute(select(func.coalesce(func.sum(amount), 0)).where(ApiUsage.created_at >= start)).scalar_one()
    return float(total)


def ensure_monthly_budget(estimate_usd: float) -> None:
    cap = budget()["monthly_cap_usd"]
    spent = month_spend_usd()
    if spent + estimate_usd > cap:
        raise BudgetExceeded(
            f"Monthly budget would be exceeded: spent ${spent:.2f} + estimated ${estimate_usd:.2f} > cap ${cap:.2f}. "
            "Raise the cap in Settings to continue."
        )
