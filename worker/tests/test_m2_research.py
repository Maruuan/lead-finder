"""M2 end-to-end: research one clinic against a fake website + fake Ollama, then the AI-down fallback."""

from __future__ import annotations

import socket
import uuid
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.conftest import needs_services

SITE = {
    "https://smile-m2.eg/": ('<title>Smile M2 Dental</title><a href="/about">About</a>'
                             '<a href="https://instagram.com/smile.m2.test/">IG</a><a href="mailto:hello@smile-m2.eg">m</a>'
                             '<p>Dental implants and whitening. We opened a new branch in Maadi.</p>'),
    "https://smile-m2.eg/about": ("<p>Founded by Dr. Mona Adel, medical director.</p>"),
}


def _reader() -> Any:
    from app.research.website import SiteReader

    def handler(req: httpx.Request) -> httpx.Response:
        if str(req.url) in SITE:
            return httpx.Response(200, text=SITE[str(req.url)], headers={"content-type": "text/html"})
        return httpx.Response(404)

    return SiteReader(http=httpx.Client(transport=httpx.MockTransport(handler)),
                      resolver=lambda h, p: [(socket.AF_INET, 1, 6, "", ("93.184.216.34", p))])


@pytest.fixture
def clinic() -> Any:
    from app.db import session
    from app.models import Account, Job
    from app.models_menes import Branch, Clinic

    tag = uuid.uuid4().hex[:6]
    with session() as s:
        c = Clinic(name=f"Smile M2 {tag}", name_normalized=f"smile m2 {tag}", specialties=["Dental"], website="smile-m2.eg")
        s.add(c)
        s.flush()
        s.add(Branch(clinic_id=c.id, city="Cairo", area="Maadi"))
        job = Job(type="research_clinic", status="running", params={"clinic_id": c.id})
        s.add(job)
        s.flush()
        cid, jid = c.id, job.id
    yield cid, jid
    with session() as s:
        for a in s.execute(select(Account).where(Account.clinic_id == cid)).scalars():
            s.delete(a)
        s.delete(s.get(Clinic, cid))  # cascades research/scores/contacts


@needs_services
def test_research_with_fake_ollama(clinic: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ai import runner
    from app.ai.providers import OllamaProvider
    from app.db import session
    from app.jobs.context import JobContext
    from app.jobs.research_clinic import research_one
    from app.models import Account
    from app.models_menes import Contact, ContactPoint, LeadScore, ResearchProfile
    from devtools.fake_ollama import app as fake

    cid, jid = clinic
    monkeypatch.setattr(runner, "provider_for", lambda stage: OllamaProvider("http://testserver", "fake", TestClient(fake)))
    out = research_one(JobContext(job_id=jid, type="research_clinic", params={}), cid, reader=_reader())
    assert out["ai"] == "ok" and out["pages"] == 2 and out["version"] == 1

    with session() as s:
        rp = s.execute(select(ResearchProfile).where(ResearchProfile.clinic_id == cid)).scalar_one()
        claims = [f["claim"] for f in rp.findings]
        assert "The clinic won a national award." not in claims  # cited web:99 → demoted
        assert any(h["statement"] == "The clinic won a national award." for h in rp.hypotheses)
        assert all(set(f["evidence"]) <= {e["id"] for e in rp.details["evidence"]} for f in rp.findings)
        assert rp.provider == "ollama" and rp.data_classes_sent == ["P", "B"] and rp.prompt_version == "1.0.0"
        assert rp.details["pages_read"] == 2 and rp.details["https"] is True
        assert len(rp.details["growth_signals"]) == 1
        contact = s.execute(select(Contact).where(Contact.clinic_id == cid)).scalar_one()
        assert contact.full_name == "Dr. Mona Adel" and contact.role_verified is False and contact.data_class == "P"
        pt = s.execute(select(ContactPoint).where(ContactPoint.clinic_id == cid)).scalar_one()
        assert pt.value == "hello@smile-m2.eg" and pt.data_class == "B" and pt.is_business_listing
        acc = s.execute(select(Account).where(Account.clinic_id == cid)).scalar_one()
        assert acc.username == "smile.m2.test"
        sc = s.execute(select(LeadScore).where(LeadScore.clinic_id == cid)).scalar_one()
        assert sc.geography == 15 and sc.commercial >= 20 and sc.total == out["score"]
        assert sc.rationale["recommendation"]


@needs_services
def test_research_when_ai_is_down_still_saves_facts(clinic: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ai import runner
    from app.ai.providers import OllamaProvider
    from app.db import session
    from app.jobs.context import JobContext
    from app.jobs.research_clinic import research_one
    from app.models_menes import ResearchProfile

    def down(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    cid, jid = clinic
    monkeypatch.setattr(runner, "provider_for",
                        lambda stage: OllamaProvider("http://ollama:11434", "m", httpx.Client(transport=httpx.MockTransport(down))))
    out = research_one(JobContext(job_id=jid, type="research_clinic", params={}), cid, reader=_reader())
    assert out["ai"].startswith("unavailable") and out["score"] > 0
    with session() as s:
        rp = s.execute(select(ResearchProfile).where(ResearchProfile.clinic_id == cid)).scalar_one()
        assert rp.provider is None and rp.data_classes_sent == []
        assert rp.findings[0]["evidence"] == ["web:1"] and rp.details["ai_status"].startswith("unavailable")
