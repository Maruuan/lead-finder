"""Sending gate, data-class guard and normalization (docs/MENES_LAB_PLAN.md §2)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.ai.guard import DataClassViolation, assert_allowed
from app.compliance.gate import attempt_send, plus_years
from app.compliance.normalize import normalize_value, value_hash
from tests.conftest import needs_services


# ── pure units ────────────────────────────────────────────────────────────────
def test_normalization_and_hash_match_across_formats() -> None:
    assert normalize_value("email", "  Info@Clinic.EG ") == "info@clinic.eg"
    assert normalize_value("phone", "+20 100 123 4567") == "+201001234567"
    assert normalize_value("phone", "0020 100-123-4567") == "+201001234567"
    assert normalize_value("instagram_dm", "@Clinic.Cairo/") == "clinic.cairo"
    assert value_hash("phone", "+20 100 123 4567") == value_hash("whatsapp", "00201001234567")  # same number, both channels
    assert value_hash("email", "a@b.eg") != value_hash("phone", "a@b.eg")


def test_ai_guard() -> None:
    assert_allowed("ollama", ["P", "B"], cloud_ai_for_public_data=False)  # local: anything
    with pytest.raises(DataClassViolation, match="personal data"):
        assert_allowed("gemini", ["P"], cloud_ai_for_public_data=True)  # P never leaves, even with the flag on
    with pytest.raises(DataClassViolation, match="disabled"):
        assert_allowed("gemini", ["B"], cloud_ai_for_public_data=False)
    assert_allowed("gemini", ["B"], cloud_ai_for_public_data=True)
    with pytest.raises(DataClassViolation, match="without a declared data class"):
        assert_allowed("ollama", [], cloud_ai_for_public_data=True)


def test_plus_years_leap_day() -> None:
    assert plus_years(datetime(2028, 2, 29, tzinfo=UTC), 3) == datetime(2031, 2, 28, tzinfo=UTC)


# ── gate against the real schema (each test runs in a rolled-back transaction) ─
@pytest.fixture
def s() -> Iterator[Session]:
    from app.db import engine

    conn = engine().connect()
    tx = conn.begin()
    session = Session(bind=conn)
    yield session
    session.close()
    tx.rollback()
    conn.close()


def _world(s: Session, *, flag_on: bool = True, perm: bool = True, phone: str = "+20 100 123 4567") -> dict[str, object]:
    from app.models_menes import Campaign, CampaignTemplate, Clinic, ContactPoint, OutreachMessage, Permission

    s.execute(text("UPDATE system_flags SET value=:v WHERE key='sending_enabled'"), {"v": flag_on})
    c = Clinic(name="Smile Dental", name_normalized="smile dental")
    s.add(c)
    s.flush()
    cp = ContactPoint(clinic_id=c.id, channel="phone", value=phone, value_hash=value_hash("phone", phone))
    camp = Campaign(name="Pilot", channel="phone", status="approved", approved_by="founder", approved_at=datetime.now(UTC))
    s.add_all([cp, camp])
    s.flush()
    tpl = CampaignTemplate(campaign_id=camp.id, version=1, body="Hello {{clinic}}", status="approved", approved_by="founder",
                           approved_at=datetime.now(UTC))
    s.add(tpl)
    s.flush()
    if perm:
        s.add(Permission(contact_point_id=cp.id, channel="phone", purpose="marketing follow-up", method="field_visit",
                         obtained_at=datetime.now(UTC), evidence_text="Visit 2026-12-01: manager agreed to a call",
                         scope="Menes Lab services", recorded_by="founder"))
    msg = OutreachMessage(campaign_id=camp.id, template_version_id=tpl.id, clinic_id=c.id, contact_point_id=cp.id,
                          state="approved", draft_body="Hello Smile Dental")
    s.add(msg)
    s.flush()
    return {"clinic": c, "cp": cp, "camp": camp, "tpl": tpl, "msg": msg}


class Recorder:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def __call__(self, cp: object, body: str) -> None:
        self.sent.append((getattr(cp, "value"), body))


def _audits(s: Session, msg_id: int) -> list[str]:
    from app.models_menes import AuditLog

    return [a.action for a in s.execute(select(AuditLog).where(AuditLog.entity_id == str(msg_id))).scalars()]


@needs_services
def test_default_flag_off_blocks_everything(s: Session) -> None:
    w = _world(s, flag_on=False)
    rec = Recorder()
    r = attempt_send(s, w["msg"], rec, actor="test")  # type: ignore[arg-type]
    assert not r.ok and rec.sent == []
    assert any("sending is disabled" in x for x in r.reasons)
    assert w["msg"].state == "blocked" and "sending is disabled" in w["msg"].blocked_reason  # type: ignore[attr-defined]
    assert _audits(s, w["msg"].id) == ["send_blocked"]  # type: ignore[attr-defined]


@needs_services
def test_all_conditions_met_sends_once_and_extends_retention(s: Session) -> None:
    from app.models_menes import Permission

    w = _world(s)
    rec = Recorder()
    r = attempt_send(s, w["msg"], rec, actor="test")  # type: ignore[arg-type]
    assert r.ok, r.reasons
    assert rec.sent == [("+20 100 123 4567", "Hello Smile Dental")] and w["msg"].state == "sent"  # type: ignore[attr-defined]
    p = s.execute(select(Permission).where(Permission.contact_point_id == w["cp"].id)).scalar_one()  # type: ignore[attr-defined]
    assert p.retain_until is not None and p.retain_until > datetime.now(UTC) + timedelta(days=365 * 3 - 2)
    assert _audits(s, w["msg"].id) == ["sent"]  # type: ignore[attr-defined]


@needs_services
@pytest.mark.parametrize("breaker", ["no_permission", "withdrawn", "suppressed_number", "suppressed_clinic",
                                     "campaign_draft", "template_unapproved", "channel_mismatch"])
def test_each_rule_blocks(s: Session, breaker: str) -> None:
    from app.models_menes import Permission, SuppressionEntry

    w = _world(s, perm=breaker != "no_permission")
    if breaker == "withdrawn":
        p = s.execute(select(Permission).where(Permission.contact_point_id == w["cp"].id)).scalar_one()  # type: ignore[attr-defined]
        p.status, p.withdrawn_at = "withdrawn", datetime.now(UTC)
    elif breaker == "suppressed_number":  # same number, typed differently, suppressed for WhatsApp
        s.add(SuppressionEntry(scope="contact_point", value_hash=value_hash("whatsapp", "0020-100-123-4567"),
                               reason="requested_no_contact", source="field visit"))
    elif breaker == "suppressed_clinic":
        s.add(SuppressionEntry(scope="clinic", ref_id=w["clinic"].id, reason="not_interested", source="call"))  # type: ignore[attr-defined]
    elif breaker == "campaign_draft":
        w["camp"].status = "draft"  # type: ignore[attr-defined]
    elif breaker == "template_unapproved":
        w["tpl"].status = "pending_approval"  # type: ignore[attr-defined]
    elif breaker == "channel_mismatch":
        w["camp"].channel = "email"  # type: ignore[attr-defined]
    s.flush()
    rec = Recorder()
    r = attempt_send(s, w["msg"], rec, actor="test")  # type: ignore[arg-type]
    assert not r.ok and rec.sent == [], breaker
    assert w["msg"].state == "blocked"  # type: ignore[attr-defined]


@needs_services
def test_database_guard_rails(s: Session) -> None:
    from sqlalchemy.exc import DBAPIError

    from app.models_menes import Permission

    w = _world(s, perm=False)
    s.add(Permission(contact_point_id=w["cp"].id, channel="phone", purpose="x", method="inbound",  # type: ignore[attr-defined]
                     obtained_at=datetime.now(UTC), evidence_text="   ", scope="x", recorded_by="x"))
    with pytest.raises(DBAPIError, match="permissions_evidence_required"):
        s.flush()


def test_flags_default_off_in_migration() -> None:
    from pathlib import Path

    sql = next(Path(__file__).resolve().parents[2].glob("web/prisma/migrations/*menes_lab_m0/migration.sql")).read_text()
    assert "('sending_enabled', false" in sql and "('cloud_ai_for_public_data', false" in sql
