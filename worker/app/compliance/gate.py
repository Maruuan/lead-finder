"""The sending gate (docs/MENES_LAB_PLAN.md §2, rule 1).

Every outbound marketing send MUST go through `attempt_send`. It re-checks everything at send
time (permissions can be withdrawn, suppressions added, flags turned off) and logs every attempt,
including blocked ones. There is deliberately no other code path that sends.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.compliance.audit import audit
from app.models_menes import (
    Campaign,
    CampaignTemplate,
    ContactPoint,
    OutreachMessage,
    Permission,
    SuppressionEntry,
    SystemFlag,
)

Sender = Callable[[ContactPoint, str], None]  # (destination, body) -> raises on failure


@dataclass
class GateResult:
    ok: bool
    reasons: list[str] = field(default_factory=list)


def flag(s: Session, key: str) -> bool:
    row = s.get(SystemFlag, key)
    return bool(row and row.value)  # missing flag = off


def check(s: Session, msg: OutreachMessage, now: datetime | None = None) -> GateResult:
    now = now or datetime.now(UTC)
    reasons: list[str] = []
    if not flag(s, "sending_enabled"):
        reasons.append("sending is disabled (system flag sending_enabled=false)")

    camp = s.get(Campaign, msg.campaign_id)
    if camp is None or camp.status != "approved":
        reasons.append(f"campaign not approved (status={camp.status if camp else 'missing'})")
    tpl = s.get(CampaignTemplate, msg.template_version_id) if msg.template_version_id else None
    if tpl is None or tpl.status != "approved" or tpl.campaign_id != msg.campaign_id:
        reasons.append("message template version not approved for this campaign")
    if not (msg.draft_body or "").strip():
        reasons.append("message body is empty")

    cp = s.get(ContactPoint, msg.contact_point_id) if msg.contact_point_id else None
    if cp is None:
        reasons.append("no contact point")
        return GateResult(False, reasons)
    if camp is not None and cp.channel != camp.channel:
        reasons.append(f"contact point channel {cp.channel} does not match campaign channel {camp.channel}")

    perms = s.execute(
        select(Permission).where(Permission.contact_point_id == cp.id, Permission.channel == cp.channel,
                                 Permission.status == "active")
    ).scalars().all()
    valid = [p for p in perms if p.withdrawn_at is None and (p.retain_until is None or p.retain_until > now)]
    if not valid:
        reasons.append(f"no active permission for {cp.channel} on this contact point")

    suppressed = s.execute(
        select(SuppressionEntry.reason).where(
            or_(
                (SuppressionEntry.scope == "clinic") & (SuppressionEntry.ref_id == cp.clinic_id),
                (SuppressionEntry.scope == "contact") & (SuppressionEntry.ref_id == cp.contact_id),
                (SuppressionEntry.scope == "contact_point") & (SuppressionEntry.ref_id == cp.id),
                SuppressionEntry.value_hash == cp.value_hash,
            )
        )
    ).scalars().first()
    if suppressed is not None:
        reasons.append(f"on suppression list ({suppressed})")
    return GateResult(not reasons, reasons)


def attempt_send(s: Session, msg: OutreachMessage, sender: Sender, *, actor: str) -> GateResult:
    """The only way to send. Blocked attempts are recorded on the message and in the audit log."""
    result = check(s, msg)
    before = {"state": msg.state}
    if not result.ok:
        msg.state, msg.blocked_reason = "blocked", "; ".join(result.reasons)[:1000]
        audit(s, actor=actor, action="send_blocked", entity="outreach_message", entity_id=msg.id,
              before=before, after={"state": "blocked", "reasons": result.reasons})
        return result
    cp = s.get(ContactPoint, msg.contact_point_id)
    assert cp is not None
    sender(cp, msg.draft_body or "")
    msg.state, msg.sent_at, msg.blocked_reason = "sent", datetime.now(UTC), None
    for p in s.execute(select(Permission).where(Permission.contact_point_id == cp.id, Permission.status == "active")).scalars():
        p.last_communication_at = msg.sent_at
        p.retain_until = plus_years(msg.sent_at, 3)  # keep consent records 3 years after last contact
    audit(s, actor=actor, action="sent", entity="outreach_message", entity_id=msg.id, before=before, after={"state": "sent"})
    return result


def plus_years(d: datetime, years: int) -> datetime:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 Feb -> 28 Feb
        return d.replace(year=d.year + years, day=28)
