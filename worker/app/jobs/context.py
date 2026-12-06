"""What a job handler gets: params + a way to report progress (also the heartbeat)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import update

from app.db import session
from app.models import Job


class BudgetExceeded(Exception):
    """Raised by CostMeter when the next paid call would exceed the job's cap."""


class WaitingExternal(Exception):  # noqa: N818 - control flow, not an error
    """Handler started an external run; the job parks as waiting_external until it finishes."""

    def __init__(self, apify_run_id: str, stage: str = "Waiting for Apify run") -> None:
        super().__init__(apify_run_id)
        self.apify_run_id = apify_run_id
        self.stage = stage


@dataclass
class JobContext:
    job_id: uuid.UUID
    type: str
    params: dict[str, Any] = field(default_factory=dict)
    apify_run_id: str | None = None  # set when resuming after an external run finished

    def progress(self, pct: int, stage: str | None = None) -> None:
        values: dict[str, Any] = {"progress": max(0, min(100, pct)), "heartbeat_at": datetime.now(UTC)}
        if stage is not None:
            values["stage"] = stage[:200]
        with session() as s:
            s.execute(update(Job).where(Job.id == self.job_id).values(**values))

    def update_params(self, **values: Any) -> None:
        """Persist extra params (they survive a waiting_external pause/resume)."""
        self.params.update(values)
        with session() as s:
            s.execute(update(Job).where(Job.id == self.job_id).values(params=dict(self.params)))
