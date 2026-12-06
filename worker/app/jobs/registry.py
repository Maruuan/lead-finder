"""Job type → (handler, queue). New pipelines register here."""

from collections.abc import Callable
from typing import Any

from app.jobs import analyze_account, import_clinics, outreach, ping, plan_field_visits, research_clinic
from app.jobs.context import JobContext

Handler = Callable[[JobContext], dict[str, Any]]

HANDLERS: dict[str, tuple[Handler, str]] = {
    "ping": (ping.run, "default"),
    "analyze_account": (analyze_account.run, "default"),
    "import_clinics": (import_clinics.run, "default"),
    "plan_field_visits": (plan_field_visits.run, "ai"),
    "draft_outreach": (outreach.draft, "ai"),
    "outreach_gate": (outreach.gate, "default"),
    "classify_reply": (outreach.classify_reply, "ai"),
    "research_clinic": (research_clinic.run, "ai"),
    "research_clinics": (research_clinic.run_batch, "ai"),
    "score_clinics": (research_clinic.run_rescore, "default"),
}


def queue_for(job_type: str) -> str:
    entry = HANDLERS.get(job_type)
    if entry is None:
        raise KeyError(f"unknown job type: {job_type}")
    return entry[1]
