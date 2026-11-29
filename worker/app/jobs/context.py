"""What a job handler gets: params + a way to report progress (also the heartbeat)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import update

from app.db import Job, session


class BudgetExceeded(Exception):
    """Raised by CostMeter when the next paid call would exceed the job's cap."""


@dataclass
class JobContext:
    job_id: uuid.UUID
    type: str
    params: dict[str, Any] = field(default_factory=dict)

    def progress(self, pct: int, stage: str | None = None) -> None:
        values: dict[str, Any] = {"progress": max(0, min(100, pct)), "heartbeat_at": datetime.now(UTC)}
        if stage is not None:
            values["stage"] = stage[:200]
        with session() as s:
            s.execute(update(Job).where(Job.id == self.job_id).values(**values))
