"""M5 outreach jobs. Nothing here can send by itself: `send_manual` only records a send the founder made
by hand, and it goes through the same gate (app.compliance.gate.attempt_send) as any future sender.

- draft_outreach   (ai):      drafts for an APPROVED campaign + APPROVED template, only to contact points
                              with an active, evidenced permission on the campaign's channel
- outreach_gate    (default): mode "check" (dry run of the gate) or "send_manual" (record a manual send)
- classify_reply   (ai):      local-AI suggestion for a logged reply; a person confirms it in the app
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select

from app.ai.guard import DataClassViolation
from app.ai.providers import ProviderError
from app.ai.runner import AIValidationError, run_json
from app.compliance.audit import audit
from app.compliance.gate import attempt_send, check
from app.db import session
from app.jobs.context import JobContext
from app.models_menes import (
    Branch,
    Campaign,
    CampaignTemplate,
    Clinic,
    Contact,
    ContactPoint,
    Interaction,
    LeadScore,
    OutreachMessage,
    Permission,
    ResearchProfile,
    SuppressionEntry,
)
from app.outreach.render import render, variables
from app.prompts import load_prompt

LINE_SCHEMA: dict[str, Any] = {"type": "object", "additionalProperties": False, "required": ["sentence"],
                               "properties": {"sentence": {"type": "string", "maxLength": 300}}}
REPLY_LABELS = ["interested", "referral_to_marketing", "wrong_contact", "info_request", "not_interested", "unsubscribe", "no_response"]
REPLY_SCHEMA: dict[str, Any] = {"type": "object", "additionalProperties": False, "required": ["label", "note"],
                                "properties": {"label": {"type": "string", "enum": REPLY_LABELS},
                                               "note": {"type": "string", "maxLength": 400}}}
OPEN_STATUSES = ["new", "researching", "qualified"]
INTERACTION_CHANNEL = {"email": "email", "whatsapp": "whatsapp", "phone": "call"}


def _personal_line(s: Any, clinic: Clinic, purpose: str, language: str, job_id: Any) -> tuple[str, str]:
    rp = s.execute(select(ResearchProfile).where(ResearchProfile.clinic_id == clinic.id)
                   .order_by(ResearchProfile.version.desc()).limit(1)).scalar_one_or_none()
    facts = [f["claim"] for f in (rp.findings if rp else [])][:5]  # findings only: they are cited facts
    if not facts:
        return "", "no research findings"
    try:
        res = run_json(stage="outreach_line", data_classes=["P", "B"], job_id=job_id, schema=LINE_SCHEMA,
                       prompt=load_prompt("outreach_line").render(purpose=purpose or "our services", clinic_name=clinic.name,
                                                                  language="Arabic" if language == "ar" else "English",
                                                                  facts="\n".join(f"- {x}" for x in facts)))
        return str(res.data["sentence"]).strip(), "ok"
    except (ProviderError, AIValidationError, DataClassViolation) as e:
        return "", f"unavailable: {e}"[:200]


def draft(ctx: JobContext) -> dict[str, Any]:
    cid = int(ctx.params["campaign_id"])
    now = datetime.now(UTC)
    with session() as s:
        camp = s.get(Campaign, cid)
        if camp is None or camp.status != "approved":
            raise ValueError("The campaign must be approved before drafting.")
        tq = select(CampaignTemplate).where(CampaignTemplate.campaign_id == cid, CampaignTemplate.status == "approved")
        if ctx.params.get("template_id"):
            tq = tq.where(CampaignTemplate.id == int(ctx.params["template_id"]))
        tpl = s.execute(tq.order_by(CampaignTemplate.version.desc()).limit(1)).scalar_one_or_none()
        if tpl is None:
            raise ValueError("The campaign has no approved template version.")
        rules = camp.targeting_rules or {}
        statuses = rules.get("statuses") or OPEN_STATUSES
        cities = [c.lower() for c in rules.get("cities") or []]
        min_score = rules.get("min_score")
        limit = min(int(ctx.params.get("limit") or rules.get("limit") or 100), 500)

        # Only contact points with an active, unexpired permission on the campaign channel.
        q = (select(ContactPoint, Clinic).join(Clinic, Clinic.id == ContactPoint.clinic_id)
             .join(Permission, Permission.contact_point_id == ContactPoint.id)
             .where(ContactPoint.channel == camp.channel, Permission.channel == camp.channel, Permission.status == "active",
                    Permission.withdrawn_at.is_(None), (Permission.retain_until.is_(None)) | (Permission.retain_until > now),
                    Clinic.status.in_(statuses))
             .distinct().order_by(ContactPoint.id))
        rows = s.execute(q).all()
        skipped = {"already_in_campaign": 0, "suppressed": 0, "city": 0, "score": 0, "limit": 0}
        existing = set(s.execute(select(OutreachMessage.contact_point_id).where(OutreachMessage.campaign_id == cid)).scalars())
        made: list[dict[str, Any]] = []
        ai_down = 0
        for n, (cp, clinic) in enumerate(rows):
            ctx.progress(int(90 * n / max(1, len(rows))), f"Drafting {n + 1} of {len(rows)}…")
            if cp.id in existing:
                skipped["already_in_campaign"] += 1
                continue
            supp = s.execute(select(SuppressionEntry.id).where(
                ((SuppressionEntry.scope == "clinic") & (SuppressionEntry.ref_id == clinic.id))
                | (SuppressionEntry.value_hash == cp.value_hash)
                | ((SuppressionEntry.scope == "contact") & (SuppressionEntry.ref_id == cp.contact_id)))).first()
            if supp:
                skipped["suppressed"] += 1
                continue
            branches = s.execute(select(Branch).where(Branch.clinic_id == clinic.id)).scalars().all()
            if cities and not any((b.city or "").lower() in cities for b in branches):
                skipped["city"] += 1
                continue
            if min_score is not None:
                sc = s.execute(select(LeadScore.total).where(LeadScore.clinic_id == clinic.id)
                               .order_by(LeadScore.computed_at.desc()).limit(1)).scalar_one_or_none()
                if sc is None or sc < int(min_score):
                    skipped["score"] += 1
                    continue
            if len(made) >= limit:
                skipped["limit"] += 1
                continue
            contact = s.get(Contact, cp.contact_id) if cp.contact_id else None
            line, ai = (_personal_line(s, clinic, camp.purpose, tpl.language, ctx.job_id)
                        if "personal_line" in variables(tpl.body) else ("", "not used"))
            ai_down += ai.startswith("unavailable")
            body = render(tpl.body, {
                "clinic_name": clinic.name, "contact_name": (contact.full_name if contact else "") or "",
                "area": next((b.area for b in branches if b.area), "") or "", "specialty": (clinic.specialties or [""])[0],
                "personal_line": line, "sender_name": str(ctx.params.get("sender_name") or "Menes Lab"),
            })
            m = OutreachMessage(campaign_id=cid, template_version_id=tpl.id, clinic_id=clinic.id, contact_point_id=cp.id,
                                state="drafted", draft_body=body)
            s.add(m)
            s.flush()
            made.append({"message_id": m.id, "clinic": clinic.name, "personal_line": bool(line)})
        audit(s, actor=f"job:{ctx.job_id}", action="outreach_drafted", entity="campaign", entity_id=cid,
              after={"drafted": len(made), "template_version": tpl.version, "skipped": skipped})
        total = s.execute(select(func.count()).select_from(OutreachMessage).where(OutreachMessage.campaign_id == cid)).scalar_one()
    return {"campaign_id": cid, "drafted": len(made), "eligible_contacts": len(rows), "skipped": skipped,
            "template_version": tpl.version, "ai_unavailable": ai_down, "messages_in_campaign": total, "drafts": made[:100]}


def _manual_sender(cp: ContactPoint, body: str) -> None:
    """The founder sent the message by hand (e.g. from the clinic's WhatsApp). Nothing is transmitted here."""


def gate(ctx: JobContext) -> dict[str, Any]:
    mode = str(ctx.params.get("mode") or "check")
    if mode not in ("check", "send_manual"):
        raise ValueError("mode must be check or send_manual")
    ids = [int(x) for x in ctx.params.get("message_ids") or []][:500]
    actor = str(ctx.params.get("actor") or f"job:{ctx.job_id}")
    results: dict[str, int] = {"eligible": 0, "blocked": 0, "sent": 0, "skipped": 0}
    reasons: dict[str, int] = {}
    now = datetime.now(UTC)
    with session() as s:
        for mid in ids:
            m = s.get(OutreachMessage, mid)
            if m is None or m.state not in ("approved", "eligible", "blocked"):
                results["skipped"] += 1  # only approved drafts are checked or sent
                continue
            if mode == "check":
                r = check(s, m, now)
                m.gate_checked_at, m.gate_reasons = now, r.reasons
                m.state = "eligible" if r.ok else ("approved" if m.state == "eligible" else m.state)
                results["eligible" if r.ok else "blocked"] += 1
            else:
                r = attempt_send(s, m, _manual_sender, actor=actor)
                m.gate_checked_at, m.gate_reasons = now, r.reasons
                if r.ok:
                    results["sent"] += 1
                    cp = s.get(ContactPoint, m.contact_point_id)
                    ch = INTERACTION_CHANNEL.get(cp.channel if cp else "")
                    if ch:
                        s.add(Interaction(clinic_id=m.clinic_id, contact_id=cp.contact_id if cp else None, channel=ch, direction="out",
                                          summary=f"Campaign message sent (manual): {(m.draft_body or '')[:200]}", outreach_message_id=m.id))
                else:
                    results["blocked"] += 1
            for x in r.reasons:
                key = x.split(" (")[0]
                reasons[key] = reasons.get(key, 0) + 1
    return {"mode": mode, **results, "reasons": reasons}


def classify_reply(ctx: JobContext) -> dict[str, Any]:
    iid = int(ctx.params["interaction_id"])
    with session() as s:
        it = s.get(Interaction, iid)
        if it is None:
            raise ValueError("reply not found")
        msg = s.get(OutreachMessage, it.outreach_message_id) if it.outreach_message_id else None
        try:
            res = run_json(stage="reply_classify", data_classes=["P"], job_id=ctx.job_id, schema=REPLY_SCHEMA,
                           prompt=load_prompt("reply_classify").render(message=(msg.draft_body if msg else "") or "(not recorded)",
                                                                       reply=it.summary))
            it.ai_suggestion, it.ai_note = res.data["label"], res.data["note"]
            return {"interaction_id": iid, "suggestion": it.ai_suggestion, "ai": "ok"}
        except (ProviderError, AIValidationError, DataClassViolation) as e:
            it.ai_note = f"AI not available — please classify it yourself. ({e})"[:400]
            return {"interaction_id": iid, "suggestion": None, "ai": f"unavailable: {e}"[:200]}
