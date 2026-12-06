"""Job type → (handler, queue). New pipelines register here."""

from collections.abc import Callable
from typing import Any

from app.jobs import analyze_account, import_clinics, ping
from app.jobs.context import JobContext

Handler = Callable[[JobContext], dict[str, Any]]

HANDLERS: dict[str, tuple[Handler, str]] = {
    "ping": (ping.run, "default"),
    "analyze_account": (analyze_account.run, "default"),
    "import_clinics": (import_clinics.run, "default"),
}


def queue_for(job_type: str) -> str:
    entry = HANDLERS.get(job_type)
    if entry is None:
        raise KeyError(f"unknown job type: {job_type}")
    return entry[1]
