"""M5: template rendering, drafting only to permitted contacts, the gate on manual sends, reply suggestions."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.outreach.render import render, variables
from tests.conftest import needs_services


def test_render() -> None:
    body = "Hello {{ contact_name }}, {{personal_line}} — {{sender_name}}"
    assert variables(body) == ["contact_name", "personal_line", "sender_name"]
    assert render(body, {"contact_name": "Dr. Mona", "sender_name": "Menes Lab"}) == "Hello Dr. Mona, — Menes Lab"
    assert render("Hi {{contact_name}} , welcome", {}) == "Hi, welcome"
    with pytest.raises(ValueError, match="unknown template variables: price"):
        render("{{price}}", {})


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Any:
    from app.ai import runner
    from app.ai.providers import OllamaProvider
    from app.compliance.normalize import value_hash
    from app.db import session
    from app.models import Job
    from app.models_menes import (Branch, Campaign, CampaignTemplate, Clinic, Contact, ContactPoint, Permission,
                                  ResearchProfile, SuppressionEntry, SystemFlag)
    from devtools.fake_ollama import app as fake

    monkeypatch.setattr(runner, "provider_for", lambda stage: OllamaProvider("http://testserver", "fake", TestClient(fake)))
    tag = uuid.uuid4().hex[:6]
    now = datetime.now(UTC)
    ids: dict[str, Any] = {"clinics": []}
    with session() as s:
        camp = Campaign(name=f"Test {tag}", channel="whatsapp", status="approved", approved_by="user:test", approved_at=now,
                        purpose="A marketing proposal", targeting_rules={})
        s.add(camp)
        s.flush()
        tpl = CampaignTemplate(campaign_id=camp.id, version=1, language="en", status="approved", approved_by="user:test", approved_at=now,
                               body="Hello {{contact_name}}, {{personal_line}} Following our visit to {{clinic_name}}. — {{sender_name}}")
        s.add(tpl)

        def clinic(name: str, permit: bool, suppress: bool = False) -> int:
            c = Clinic(name=f"{name} {tag}", name_normalized=f"{name.lower()} {tag}", status="qualified", specialties=["Dental"])
            s.add(c)
            s.flush()
            ids["clinics"].append(c.id)
            s.add(Branch(clinic_id=c.id, city="Cairo", area="Maadi"))
            p = Contact(clinic_id=c.id, full_name=f"Dr. {name}", role="Owner", role_verified=True, verification_method="field_visit")
            s.add(p)
            s.flush()
            phone = f"+2010{uuid.uuid4().int % 10**8:08d}"
            cp = ContactPoint(clinic_id=c.id, contact_id=p.id, channel="whatsapp", value=phone, value_hash=value_hash("whatsapp", phone))
            s.add(cp)
            s.flush()
            if permit:
                s.add(Permission(contact_point_id=cp.id, channel="whatsapp", purpose="proposal", method="field_visit", obtained_at=now,
                                 evidence_text="agreed at the visit", scope="proposal", recorded_by="user:test",
                                 retain_until=now + timedelta(days=1000)))
            if suppress:
                s.add(SuppressionEntry(scope="contact_point", value_hash=cp.value_hash, reason="requested_no_contact", source="test"))
            s.add(ResearchProfile(clinic_id=c.id, version=1, findings=[{"claim": "Active on Instagram.", "evidence": ["ig:profile"]}],
                                  hypotheses=[], details={}))
            return c.id
        ids["ok"] = clinic("Okay", permit=True)
        ids["noperm"] = clinic("Noperm", permit=False)
        ids["supp"] = clinic("Supp", permit=True, suppress=True)
        job = Job(type="draft_outreach", status="running", params={})
        s.add(job)
        s.flush()
        ids["camp"], ids["job"] = camp.id, job.id
        flag = s.get(SystemFlag, "sending_enabled")
        assert flag is not None and flag.value is False
    yield ids
    with session() as s:
        f = s.get(SystemFlag, "sending_enabled")
        if f is not None:
            f.value = False
        s.delete(s.get(Campaign, ids["camp"]))
        for cid in ids["clinics"]:
            for e in s.execute(select(SuppressionEntry).where(SuppressionEntry.source == "test")).scalars():
                s.delete(e)
            for p in s.execute(select(Permission).join(ContactPoint, ContactPoint.id == Permission.contact_point_id)
                               .where(ContactPoint.clinic_id == cid)).scalars():
                s.delete(p)
            s.delete(s.get(Clinic, cid))


@needs_services
def test_draft_gate_and_manual_send(world: Any) -> None:
    from app.db import session
    from app.jobs.context import JobContext
    from app.jobs.outreach import draft, gate
    from app.models_menes import OutreachMessage, Permission, SystemFlag

    ctx = JobContext(job_id=world["job"], type="draft_outreach", params={"campaign_id": world["camp"]})
    res = draft(ctx)
    assert res["drafted"] == 1 and res["skipped"]["suppressed"] == 1 and res["eligible_contacts"] == 2  # no-permission clinic never considered
    again = draft(ctx)
    assert again["drafted"] == 0 and again["skipped"]["already_in_campaign"] == 1
    with session() as s:
        m = s.execute(select(OutreachMessage).where(OutreachMessage.campaign_id == world["camp"])).scalar_one()
        assert m.state == "drafted" and m.clinic_id == world["ok"]
        assert m.draft_body == f"Hello Dr. Okay, We noticed your clinic is active on Instagram. Following our visit to {s.get(__import__('app.models_menes', fromlist=['Clinic']).Clinic, world['ok']).name}. — Menes Lab"  # type: ignore[union-attr]
        mid = m.id

    # a draft that was not approved is never checked or sent
    g = gate(JobContext(job_id=world["job"], type="outreach_gate", params={"mode": "send_manual", "message_ids": [mid]}))
    assert g["skipped"] == 1
    with session() as s:
        m = s.get(OutreachMessage, mid)
        assert m is not None
        m.state, m.approved_by = "approved", "user:test"
    # sending flag is OFF → check reports it, manual send is blocked and logged
    g = gate(JobContext(job_id=world["job"], type="outreach_gate", params={"mode": "check", "message_ids": [mid]}))
    assert g["blocked"] == 1 and "sending is disabled" in g["reasons"]
    g = gate(JobContext(job_id=world["job"], type="outreach_gate", params={"mode": "send_manual", "message_ids": [mid]}))
    assert g["blocked"] == 1
    with session() as s:
        m = s.get(OutreachMessage, mid)
        assert m is not None and m.state == "blocked" and "sending is disabled" in (m.blocked_reason or "")
        f = s.get(SystemFlag, "sending_enabled")
        assert f is not None
        f.value = True
    g = gate(JobContext(job_id=world["job"], type="outreach_gate", params={"mode": "check", "message_ids": [mid]}))
    assert g["eligible"] == 1
    g = gate(JobContext(job_id=world["job"], type="outreach_gate", params={"mode": "send_manual", "message_ids": [mid]}))
    assert g["sent"] == 1
    with session() as s:
        m = s.get(OutreachMessage, mid)
        assert m is not None and m.state == "sent" and m.sent_at is not None
        p = s.execute(select(Permission).where(Permission.contact_point_id == m.contact_point_id)).scalar_one()
        assert p.retain_until is not None and p.retain_until > datetime.now(UTC) + timedelta(days=3 * 365 - 2)


@needs_services
def test_reply_suggestion_only(world: Any) -> None:
    from app.db import session
    from app.jobs.context import JobContext
    from app.jobs.outreach import classify_reply
    from app.models_menes import Interaction

    with session() as s:
        it = Interaction(clinic_id=world["ok"], channel="whatsapp", direction="in", summary="Please stop messaging us.")
        s.add(it)
        s.flush()
        iid = it.id
    r = classify_reply(JobContext(job_id=world["job"], type="classify_reply", params={"interaction_id": iid}))
    assert r["suggestion"] == "unsubscribe"
    with session() as s:
        it2 = s.get(Interaction, iid)
        assert it2 is not None and it2.ai_suggestion == "unsubscribe" and it2.classification is None  # a person confirms
