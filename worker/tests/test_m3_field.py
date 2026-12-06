"""M3: visit planning — routes, exclusions, frozen briefs (fake Ollama and AI-down fallback)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.field.planner import Candidate, cluster, km, order_route
from tests.conftest import needs_services


def test_route_order_and_clusters() -> None:
    a = Candidate(1, 1, "A", "Zamalek", 30.0600, 31.2200, 90)
    b = Candidate(2, 2, "B", "Zamalek", 30.0650, 31.2250, 40)   # near A
    c = Candidate(3, 3, "C", "Zamalek", 30.1000, 31.3000, 70)   # far
    d = Candidate(4, 4, "D", "Zamalek", None, None, 99)         # no coordinates → last
    assert [x.name for x in order_route([c, b, d, a])] == ["A", "B", "C", "D"]
    e = Candidate(5, 5, "E", "", None, None, None, follow_up_due=True)
    routes = cluster([a, b, e])
    assert routes[0][0] == "Area unknown" and routes[1][0] == "Zamalek"  # follow-up due outranks any score
    assert 0.6 < km((30.06, 31.22), (30.065, 31.225)) < 0.8


@pytest.fixture
def area() -> Any:
    from app.db import session
    from app.models import Job
    from app.models_menes import Branch, Clinic, FieldVisit, LeadScore, SuppressionEntry

    tag = uuid.uuid4().hex[:6]
    city = f"TestCity{tag}"
    ids: dict[str, int] = {}
    with session() as s:
        def mk(name: str, area: str, total: int | None, status: str = "researching", lat: float | None = None) -> int:
            c = Clinic(name=f"{name} {tag}", name_normalized=f"{name.lower()} {tag}", specialties=["Dental"], status=status)
            s.add(c)
            s.flush()
            s.add(Branch(clinic_id=c.id, city=city, area=area, address="1 Main St", lat=lat, lng=31.2 if lat else None))
            if total is not None:
                left, parts = total, []
                for cap in (25, 25, 20, 15, 15):
                    parts.append(min(cap, left))
                    left -= parts[-1]
                s.add(LeadScore(clinic_id=c.id, commercial=parts[0], marketing_opportunity=parts[1], scale_growth=parts[2],
                                decision_maker_access=parts[3], geography=parts[4], total=total, band="60-79",
                                rationale={"recommendation": ["Research further; consider a field visit"]}))
            return c.id
        ids["top"] = mk("Top", "Maadi", 85, lat=29.96)
        ids["mid"] = mk("Mid", "Maadi", 60, lat=29.97)
        ids["other_area"] = mk("Dokki", "Dokki", 70)
        ids["unscored"] = mk("Unscored", "Maadi", None)
        ids["suppressed"] = mk("Supp", "Maadi", 95)
        s.add(SuppressionEntry(scope="clinic", ref_id=ids["suppressed"], reason="requested_no_contact", source="test"))
        ids["client"] = mk("Client", "Maadi", 99, status="client")
        ids["recent"] = mk("Recent", "Maadi", 90)
        s.add(FieldVisit(clinic_id=ids["recent"], status="done", outcome="asked_to_return",
                         planned_for=date.today() - timedelta(days=3), follow_up_on=date.today() + timedelta(days=30)))
        ids["due"] = mk("Due", "Maadi", 30)
        s.add(FieldVisit(clinic_id=ids["due"], status="done", outcome="asked_to_return",
                         planned_for=date.today() - timedelta(days=3), follow_up_on=date.today()))
        job = Job(type="plan_field_visits", status="running", params={})
        s.add(job)
        s.flush()
        jid = job.id
    yield city, ids, jid
    with session() as s:
        for cid in ids.values():
            for e in s.execute(select(SuppressionEntry).where(SuppressionEntry.ref_id == cid)).scalars():
                s.delete(e)
            s.delete(s.get(Clinic, cid))


@needs_services
def test_plan_selects_routes_and_freezes_briefs(area: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ai import runner
    from app.ai.providers import OllamaProvider
    from app.db import session
    from app.field.planner import plan
    from app.models_menes import FieldVisit
    from devtools.fake_ollama import app as fake

    city, ids, jid = area
    monkeypatch.setattr(runner, "provider_for", lambda stage: OllamaProvider("http://testserver", "fake", TestClient(fake)))
    day = date.today() + timedelta(days=1)
    with session() as s:
        res = plan(s, day=day, city=city.upper(), area=None, max_visits=4, job_id=jid, now=datetime.now(UTC))
    assert res["skipped"] == {"suppressed": 1, "already_planned": 0, "recently_visited": 1, "status": 1}
    names = [v["clinic"].split()[0] for v in res["visits"]]
    # "Due" (score 30) beats "Unscored" for the 4 slots because its follow-up is due; stops are ordered by geography
    assert set(names) == {"Due", "Top", "Mid", "Dokki"} and res["routes"][0].endswith("Maadi")
    maadi = [v for v in res["visits"] if v["route"].endswith("Maadi")]
    assert [v["stop"] for v in maadi] == [1, 2, 3]
    with session() as s:
        v = s.execute(select(FieldVisit).where(FieldVisit.clinic_id == ids["top"], FieldVisit.status == "planned")).scalar_one()
        b = v.brief_snapshot or {}
        assert b["talk"]["ai_status"] == "ok" and "Menes Lab" in b["talk"]["introduction"]
        assert b["score"]["total"] == 85 and b["branch"]["area"] == "Maadi" and b["why_selected"][0].startswith("Score 85")
        # a second plan for the same day does not double-book
        again = plan(s, day=day, city=city, area="maadi", max_visits=10, job_id=jid)
        assert again["planned"] == 1 and again["visits"][0]["clinic"].startswith("Unscored")
        assert again["skipped"]["already_planned"] == 3


@needs_services
def test_plan_without_ai_uses_standard_questions(area: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ai import runner
    from app.ai.providers import OllamaProvider
    from app.db import session
    from app.field.planner import DEFAULT_QUESTIONS, plan

    def down(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    city, ids, jid = area
    monkeypatch.setattr(runner, "provider_for",
                        lambda stage: OllamaProvider("http://x:1", "m", httpx.Client(transport=httpx.MockTransport(down))))
    with session() as s:
        res = plan(s, day=date.today(), city=city, area="Dokki", max_visits=5, job_id=jid)
        assert res["planned"] == 1 and res["ai_unavailable"] == 1
        from app.models_menes import FieldVisit
        v = s.get(FieldVisit, res["visits"][0]["visit_id"])
        assert v is not None and v.brief_snapshot is not None
        assert v.brief_snapshot["talk"]["questions"] == DEFAULT_QUESTIONS
        assert v.brief_snapshot["talk"]["ai_status"].startswith("unavailable")
