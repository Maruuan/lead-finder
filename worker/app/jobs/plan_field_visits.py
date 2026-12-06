"""Job: plan_field_visits (queue ai) — W5. Params: day (YYYY-MM-DD), city, area?, max_visits?, clinic_ids?."""

from __future__ import annotations

from typing import Any

from app.compliance.audit import audit
from app.db import session
from app.field.planner import parse_day, plan
from app.jobs.context import JobContext


def run(ctx: JobContext) -> dict[str, Any]:
    p = ctx.params
    day = parse_day(p.get("day"))
    clinic_ids = [int(x) for x in p.get("clinic_ids") or []] or None
    if not clinic_ids and not p.get("city"):
        raise ValueError("Choose a city (or specific clinics) to plan visits.")
    ctx.progress(10, "Choosing clinics and writing visit briefs…")
    with session() as s:
        res = plan(s, day=day, city=p.get("city"), area=p.get("area") or None,
                   max_visits=min(int(p.get("max_visits") or 8), 30), job_id=ctx.job_id, clinic_ids=clinic_ids,
                   assigned_to=p.get("assigned_to"))
        audit(s, actor=f"job:{ctx.job_id}", action="field_visits_planned", entity="field_visits", entity_id=None,
              after={"day": res["day"], "planned": res["planned"], "routes": res["routes"]})
    return res
