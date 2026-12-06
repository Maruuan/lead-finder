"""W5 field visits: pick clinics for a day in an area, group them into routes, write a frozen brief for each.

Selection is plain code (scores, follow-ups, suppression, cool-down). The local AI only writes the
suggested introduction and questions; if it is unavailable, standard questions are used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.guard import DataClassViolation
from app.ai.providers import ProviderError
from app.ai.runner import AIValidationError, run_json
from app.models import Account
from app.models_menes import (
    Branch,
    Clinic,
    Contact,
    FieldVisit,
    Interaction,
    LeadScore,
    ResearchProfile,
    SuppressionEntry,
)
from app.prompts import load_prompt
from app.research.signals import instagram_stats

ELIGIBLE_STATUSES = ("new", "researching", "qualified")
COOLDOWN_DAYS = 21  # don't re-visit a clinic within 3 weeks unless a follow-up is due
DEFAULT_QUESTIONS = [
    "Who looks after marketing or social media for the clinic?",
    "Do you work with a marketing agency or freelancer today?",
    "Which services would you most like more patients for?",
    "When is the best time to catch the decision-maker?",
    "May we follow up with them about this — by WhatsApp, phone or email? (Record the permission with evidence.)",
]
VISIT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["introduction", "questions", "watch_outs"],
    "properties": {
        "introduction": {"type": "string", "maxLength": 600},
        "questions": {"type": "array", "minItems": 3, "maxItems": 6, "items": {"type": "string", "maxLength": 300}},
        "watch_outs": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 300}},
    },
}


@dataclass
class Candidate:
    clinic_id: int
    branch_id: int
    name: str
    area: str
    lat: float | None
    lng: float | None
    score: int | None
    follow_up_due: bool = False
    reasons: list[str] = field(default_factory=list)

    @property
    def priority(self) -> tuple[int, int]:
        return (1 if self.follow_up_due else 0, self.score if self.score is not None else -1)


def _norm(s: str | None) -> str:
    return " ".join((s or "").lower().split())


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in km (haversine)."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def order_route(cands: list[Candidate]) -> list[Candidate]:
    """Nearest-neighbour order starting from the highest priority; stops without coordinates go last (by priority)."""
    with_xy = [c for c in cands if c.lat is not None and c.lng is not None]
    without = sorted((c for c in cands if c.lat is None or c.lng is None), key=lambda c: c.priority, reverse=True)
    if not with_xy:
        return without
    rest = sorted(with_xy, key=lambda c: c.priority, reverse=True)
    route = [rest.pop(0)]
    while rest:
        last = route[-1]
        nxt = min(rest, key=lambda c: km((last.lat, last.lng), (c.lat, c.lng)))  # type: ignore[arg-type]
        rest.remove(nxt)
        route.append(nxt)
    return route + without


def cluster(cands: list[Candidate]) -> list[tuple[str, list[Candidate]]]:
    """Group by area (one route per area); routes with the best clinics come first."""
    groups: dict[str, list[Candidate]] = {}
    for c in cands:
        groups.setdefault(c.area or "Area unknown", []).append(c)
    ordered = sorted(groups.items(), key=lambda kv: max(c.priority for c in kv[1]), reverse=True)
    return [(area, order_route(items)) for area, items in ordered]


def find_candidates(s: Session, *, day: date, city: str | None, area: str | None,
                    clinic_ids: list[int] | None = None) -> tuple[list[Candidate], dict[str, int]]:
    skipped = {"suppressed": 0, "already_planned": 0, "recently_visited": 0, "status": 0}
    q = select(Branch, Clinic).join(Clinic, Clinic.id == Branch.clinic_id).order_by(Branch.id)
    if clinic_ids:
        q = q.where(Clinic.id.in_(clinic_ids))
    else:
        if city:
            q = q.where(func.lower(Branch.city) == _norm(city))
        if area:
            q = q.where(func.lower(Branch.area) == _norm(area))
    rows = s.execute(q).all()
    ids = {c.id for _, c in rows}
    suppressed = set(s.execute(select(SuppressionEntry.ref_id).where(
        SuppressionEntry.scope == "clinic", SuppressionEntry.ref_id.in_(ids))).scalars())
    planned = set(s.execute(select(FieldVisit.clinic_id).where(
        FieldVisit.status == "planned", FieldVisit.clinic_id.in_(ids))).scalars())
    visits = s.execute(select(FieldVisit).where(FieldVisit.status == "done", FieldVisit.clinic_id.in_(ids))
                       .order_by(FieldVisit.updated_at.desc())).scalars().all()
    last_visit: dict[int, FieldVisit] = {}
    for v in visits:
        last_visit.setdefault(v.clinic_id, v)
    scores: dict[int, LeadScore] = {}
    for row in s.execute(select(LeadScore).where(LeadScore.clinic_id.in_(ids))
                        .order_by(LeadScore.computed_at.desc())).scalars():
        scores.setdefault(row.clinic_id, row)

    out: dict[int, Candidate] = {}
    seen: set[int] = set()
    for b, c in rows:
        if c.id in seen:
            continue  # one branch per clinic per plan (and each skipped clinic counted once)
        seen.add(c.id)
        if c.id in suppressed:
            skipped["suppressed"] += 1
            continue
        if c.status not in ELIGIBLE_STATUSES and not clinic_ids:
            skipped["status"] += 1
            continue
        if c.id in planned:
            skipped["already_planned"] += 1
            continue
        lv = last_visit.get(c.id)
        due = bool(lv and lv.follow_up_on and lv.follow_up_on <= day)
        if lv and not due and not clinic_ids:
            visited_on = (lv.planned_for or lv.updated_at.date())
            if lv.outcome in ("not_interested", "requested_no_contact") or (day - visited_on).days < COOLDOWN_DAYS:
                skipped["recently_visited"] += 1
                continue
        sc = scores.get(c.id)
        cand = Candidate(c.id, b.id, c.name, (b.area or "").strip(), float(b.lat) if b.lat is not None else None,
                         float(b.lng) if b.lng is not None else None, sc.total if sc else None, due)
        if due and lv:
            cand.reasons.append(f"Follow-up due ({lv.follow_up_on}) after visit outcome '{lv.outcome}'")
        if sc:
            cand.reasons.append(f"Score {sc.total}/100 ({sc.band})")
            rec = (sc.rationale or {}).get("recommendation")
            if rec:
                cand.reasons.append(str(rec[0]))
        else:
            cand.reasons.append("Not scored yet — research it before or after the visit")
        out[c.id] = cand
    return list(out.values()), skipped


def _facts(s: Session, clinic: Clinic, branch: Branch, now: datetime) -> dict[str, Any]:
    rp = s.execute(select(ResearchProfile).where(ResearchProfile.clinic_id == clinic.id)
                   .order_by(ResearchProfile.version.desc()).limit(1)).scalar_one_or_none()
    sc = s.execute(select(LeadScore).where(LeadScore.clinic_id == clinic.id)
                   .order_by(LeadScore.computed_at.desc()).limit(1)).scalar_one_or_none()
    people = s.execute(select(Contact).where(Contact.clinic_id == clinic.id).order_by(Contact.id)).scalars().all()
    history = s.execute(select(Interaction).where(Interaction.clinic_id == clinic.id)
                        .order_by(Interaction.occurred_at.desc()).limit(5)).scalars().all()
    past = s.execute(select(FieldVisit).where(FieldVisit.clinic_id == clinic.id, FieldVisit.status == "done")
                     .order_by(FieldVisit.updated_at.desc()).limit(3)).scalars().all()
    ig = instagram_stats(s, clinic.id, now)
    has_ig = s.execute(select(Account.id).where(Account.clinic_id == clinic.id)).first() is not None
    return {
        "clinic": {"id": clinic.id, "name": clinic.name, "specialties": list(clinic.specialties), "website": clinic.website,
                   "status": clinic.status},
        "branch": {"id": branch.id, "name": branch.name, "address": branch.address, "area": branch.area, "city": branch.city,
                   "lat": float(branch.lat) if branch.lat is not None else None,
                   "lng": float(branch.lng) if branch.lng is not None else None,
                   "maps_url": branch.maps_url, "phone": branch.public_phone, "opening_hours": branch.opening_hours},
        "score": ({"total": sc.total, "band": sc.band, "recommendation": ((sc.rationale or {}).get("recommendation") or [""])[0],
                   "dimensions": {"commercial": sc.commercial, "marketing_opportunity": sc.marketing_opportunity,
                                  "scale_growth": sc.scale_growth, "decision_maker_access": sc.decision_maker_access,
                                  "geography": sc.geography}} if sc else None),
        "research": ({"version": rp.version, "summary": rp.opportunity_summary,
                      "findings": [f["claim"] for f in (rp.findings or [])][:5],
                      "hypotheses": [h["statement"] for h in (rp.hypotheses or [])][:4],
                      "services": list((rp.details or {}).get("services") or [])[:8]} if rp else None),
        "people": [{"name": p.full_name, "role": p.role, "verified": p.role_verified} for p in people][:6],
        "instagram": ({k: ig.get(k) for k in ("username", "followers", "posts_30d", "last_post_days")} if has_ig else None),
        "history": [{"date": h.occurred_at.date().isoformat(), "channel": h.channel, "summary": h.summary[:200]} for h in history],
        "past_visits": [{"date": (v.planned_for or v.updated_at.date()).isoformat(), "outcome": v.outcome,
                         "next_action": v.next_action} for v in past],
    }


def _facts_text(f: dict[str, Any]) -> str:
    lines: list[str] = []
    if f["score"]:
        lines.append(f"Lead score {f['score']['total']}/100 ({f['score']['band']}).")
    r = f["research"]
    if r:
        if r["summary"]:
            lines.append(f"Research summary: {r['summary']}")
        lines += [f"Fact: {x}" for x in r["findings"]]
        lines += [f"Unverified idea: {x}" for x in r["hypotheses"]]
        if r["services"]:
            lines.append("Services mentioned: " + ", ".join(r["services"]))
    else:
        lines.append("No research yet.")
    ig = f["instagram"]
    if ig and ig.get("followers") is not None:
        lines.append(f"Instagram @{ig['username']}: {ig['followers']} followers, {ig.get('posts_30d')} posts in 30 days, "
                     f"last post {ig.get('last_post_days')} days ago.")
    for p in f["people"]:
        lines.append(f"Person: {p['name']} — {p['role'] or 'role unknown'} ({'verified' if p['verified'] else 'UNVERIFIED'}).")
    for v in f["past_visits"]:
        lines.append(f"Earlier visit {v['date']}: outcome {v['outcome']}; next action: {v['next_action'] or '-'}.")
    for h in f["history"]:
        lines.append(f"Contact {h['date']} ({h['channel']}): {h['summary']}")
    return "\n".join(lines)


def write_brief(s: Session, clinic: Clinic, branch: Branch, reasons: list[str], job_id: Any, now: datetime) -> dict[str, Any]:
    facts = _facts(s, clinic, branch, now)
    prompt = load_prompt("visit_brief")
    talk: dict[str, Any]
    try:
        res = run_json(stage="visit_brief", data_classes=["P", "B"], job_id=job_id, schema=VISIT_SCHEMA,
                       prompt=prompt.render(clinic_name=clinic.name, specialties=", ".join(clinic.specialties) or "unknown",
                                            branch=", ".join(x for x in (branch.address, branch.area, branch.city) if x) or "unknown",
                                            facts=_facts_text(facts)))
        talk = {**res.data, "ai_status": "ok", "provider": res.provider, "model": res.model, "prompt_version": prompt.version}
    except (ProviderError, AIValidationError, DataClassViolation) as e:
        unverified = [p["name"] for p in facts["people"] if p["name"] and not p["verified"]]
        talk = {"introduction": (f"Hello — I'm from Menes Lab, a marketing agency that works with clinics. "
                                 f"Could I speak briefly with whoever handles marketing for {clinic.name}?"),
                "questions": DEFAULT_QUESTIONS,
                "watch_outs": [f"{n}'s role is unverified — confirm it before relying on it." for n in unverified][:3],
                "ai_status": f"unavailable: {e}"[:300], "prompt_version": None}
    return {**facts, "why_selected": reasons, "talk": talk, "generated_at": now.isoformat()}


def plan(s: Session, *, day: date, city: str | None, area: str | None, max_visits: int, job_id: Any,
         clinic_ids: list[int] | None = None, assigned_to: str | None = None, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    cands, skipped = find_candidates(s, day=day, city=city, area=area, clinic_ids=clinic_ids)
    chosen = sorted(cands, key=lambda c: c.priority, reverse=True)[:max(1, max_visits)]
    routes = cluster(chosen)
    created: list[dict[str, Any]] = []
    for area_name, stops in routes:
        label = f"{day.isoformat()} · {area_name}"
        for n, c in enumerate(stops, start=1):
            clinic, branch = s.get(Clinic, c.clinic_id), s.get(Branch, c.branch_id)
            assert clinic is not None and branch is not None
            brief = write_brief(s, clinic, branch, c.reasons, job_id, now)
            brief["route_stop"] = n
            v = FieldVisit(clinic_id=c.clinic_id, branch_id=c.branch_id, planned_for=day, route_cluster=label,
                           brief_snapshot=brief, status="planned", assigned_to=assigned_to)
            s.add(v)
            s.flush()
            created.append({"visit_id": v.id, "clinic_id": c.clinic_id, "clinic": c.name, "route": label, "stop": n,
                            "score": c.score, "ai": brief["talk"]["ai_status"]})
    return {"planned": len(created), "candidates": len(cands), "routes": [r for r, _ in routes], "skipped": skipped,
            "visits": created, "ai_unavailable": sum(1 for v in created if v["ai"] != "ok"),
            "day": day.isoformat(), "cooldown_days": COOLDOWN_DAYS}


def parse_day(value: Any) -> date:
    if not value:
        return (datetime.now(UTC) + timedelta(days=1)).date()
    return date.fromisoformat(str(value)[:10])
