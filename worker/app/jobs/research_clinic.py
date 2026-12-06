"""Jobs: research_clinic (one), research_clinics (batch), score_clinics (rescore, no network).

Research = website (a few pages) + linked Instagram data → evidence list → local AI brief with
citations checked in code → research_profiles (new version) → score (lead_scores).
If the AI is unavailable, the research is still saved with the facts we collected and scored.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.guard import DataClassViolation
from app.ai.providers import ProviderError
from app.ai.runner import AIValidationError, run_json
from app.clinics.normalize import instagram_handle
from app.compliance.audit import audit
from app.compliance.normalize import value_hash
from app.db import session
from app.jobs.context import JobContext
from app.models import Account
from app.models_menes import Branch, Clinic, Contact, ContactPoint, LeadScore, ResearchProfile, Source
from app.prompts import load_prompt
from app.research.brief import BRIEF_SCHEMA, EvidenceSet, enforce_citations
from app.research.scoring import score
from app.research.signals import build_signals, instagram_stats
from app.research.website import SiteReader, SiteResult
from app.settings_store import get_setting

log = logging.getLogger(__name__)


def _fallback_brief(site: SiteResult | None, ig: dict[str, Any], reason: str) -> dict[str, Any]:
    """Facts we can state without AI, each tied to evidence."""
    findings: list[dict[str, Any]] = []
    if site and site.pages:
        findings.append({"claim": f"Website reachable ({len(site.pages)} page(s) read){', served over HTTPS' if site.https else ''}.", "evidence": ["web:1"]})
        if site.socials:
            findings.append({"claim": "Website links to: " + ", ".join(sorted(site.socials)), "evidence": ["web:links"]})
    if ig.get("found"):
        findings.append({"claim": f"Instagram account @{ig['username']} is linked.", "evidence": ["ig:profile"]})
    quality = "none" if not (site and site.pages) else ("basic" if len(site.pages) < 2 else "good")
    return {"services": [], "findings": findings, "hypotheses": [], "decision_maker_candidates": [],
            "marketing_observations": {"website_quality": quality, "social_activity": "unknown", "notes": f"AI not used: {reason}"},
            "growth_signals": [], "opportunity_summary": ""}


def research_one(ctx: JobContext, clinic_id: int, reader: SiteReader | None = None) -> dict[str, Any]:
    prompt = load_prompt("clinic_research")
    with session() as s:
        c = s.get(Clinic, clinic_id)
        if c is None:
            raise ValueError(f"clinic {clinic_id} not found")
        branches = s.execute(select(Branch).where(Branch.clinic_id == clinic_id)).scalars().all()
        location = "; ".join(sorted({", ".join(x for x in (b.area, b.city) if x) for b in branches})) or "unknown"
        name, website, specialties = c.name, c.website, list(c.specialties)
        ig = instagram_stats(s, clinic_id)

    site = (reader or SiteReader()).read(website) if website else None
    source_ids: dict[str, int] = {}
    with session() as s:
        if site:
            for i, p in enumerate(site.pages, start=1):
                src = Source(kind="website", url=p.url, captured_by=f"job:{ctx.job_id}", note=p.title[:200] or None)
                s.add(src)
                s.flush()
                source_ids[f"web:{i}"] = src.id
    ev = _evidence_with(name, site, ig, source_ids)

    ai_status, provider, model = "ok", None, None
    try:
        res = run_json(stage="clinic_research", data_classes=["P", "B"], job_id=ctx.job_id, schema=BRIEF_SCHEMA,
                       prompt=prompt.render(clinic_name=name, specialties=", ".join(specialties) or "unknown",
                                            location=location, evidence=ev.render()))
        brief, provider, model = enforce_citations(res.data, ev.ids), res.provider, res.model
    except (ProviderError, AIValidationError, DataClassViolation) as e:
        ai_status = f"unavailable: {e}"
        brief = _fallback_brief(site, ig, str(e))

    with session() as s:
        c = s.get(Clinic, clinic_id)
        assert c is not None
        version = (s.execute(select(func.max(ResearchProfile.version)).where(ResearchProfile.clinic_id == clinic_id)).scalar() or 0) + 1
        details = {
            "evidence": [{"id": e.id, "kind": e.kind, "url": e.url, "source_id": source_ids.get(e.id), "excerpt": e.text[:300]} for e in ev.items],
            "services": brief["services"], "marketing": brief["marketing_observations"],
            "growth_signals": brief["growth_signals"], "candidates": brief["decision_maker_candidates"],
            "https": site.https if site and site.pages else None, "pages_read": len(site.pages) if site else 0,
            "site_errors": (site.errors if site else [])[:10], "ai_status": ai_status,
        }
        s.add(ResearchProfile(clinic_id=clinic_id, version=version, findings=brief["findings"], hypotheses=brief["hypotheses"],
                              opportunity_summary=brief["opportunity_summary"] or None, provider=provider, model=model,
                              prompt_version=prompt.version, data_classes_sent=["P", "B"] if provider else [], details=details))
        _store_contacts(s, c, site, brief, source_ids, ctx)
        if c.status == "new":
            c.status = "researching"
        s.flush()
        sc = _score(s, c)
        audit(s, actor=f"job:{ctx.job_id}", action="clinic_researched", entity="clinic", entity_id=clinic_id,
              after={"version": version, "score": sc.total, "ai": ai_status[:80]})
    return {"clinic_id": clinic_id, "version": version, "score": sc.total, "band": sc.band, "ai": ai_status,
            "pages": len(site.pages) if site else 0, "findings": len(brief["findings"])}


def _evidence_with(name: str, site: SiteResult | None, ig: dict[str, Any], source_ids: dict[str, int]) -> EvidenceSet:
    ev = EvidenceSet()
    if site:
        for i, p in enumerate(site.pages, start=1):
            parts = [f"Title: {p.title}" if p.title else "", f"Description: {p.description}" if p.description else "", p.text]
            ev.add("website", "\n".join(x for x in parts if x)[:3500], p.url, ident=f"web:{i}")
        if site.socials:
            ev.add("website", "Social links on the website: " + ", ".join(f"{k}: {v}" for k, v in site.socials.items()),
                   site.pages[0].url if site.pages else None, ident="web:links")
            if "web:1" in source_ids:
                source_ids["web:links"] = source_ids["web:1"]
    if ig.get("found"):
        if ig.get("analyzed"):
            er = f"{ig['median_er'] * 100:.2f}%" if ig.get("median_er") is not None else "unknown"
            txt = (f"Instagram @{ig['username']}: {ig.get('followers') or 'unknown'} followers; {ig.get('posts_30d')} posts "
                   f"in the last 30 days; last post {ig.get('last_post_days')} days ago; median engagement rate {er}.")
        else:
            txt = f"Instagram account @{ig['username']} is linked but has not been analysed yet."
        ev.add("instagram", txt, f"https://www.instagram.com/{ig['username']}/", ident="ig:profile")
    return ev


def _store_contacts(s: Session, c: Clinic, site: SiteResult | None, brief: dict[str, Any], source_ids: dict[str, int], ctx: JobContext) -> None:
    src = source_ids.get("web:1")
    if site:
        for ch, values in (("email", site.emails), ("phone", site.phones)):
            for v in values[:3]:
                h = value_hash(ch, v)
                if not s.execute(select(ContactPoint.id).where(ContactPoint.clinic_id == c.id, ContactPoint.channel == ch,
                                                               ContactPoint.value_hash == h)).first():
                    s.add(ContactPoint(clinic_id=c.id, channel=ch, value=v, value_hash=h, is_business_listing=True,
                                       data_class="B", source_id=src))
        ig_url = site.socials.get("instagram")
        handle = instagram_handle(ig_url) if ig_url else None
        if handle and not s.execute(select(Account.id).where(Account.clinic_id == c.id)).first():
            acc = s.execute(select(Account).where(Account.username == handle)).scalar_one_or_none()
            if acc is None:
                s.add(Account(username=handle, clinic_id=c.id, is_seed=False, match_reasons=["found on clinic website"]))
            elif acc.clinic_id is None:
                acc.clinic_id = c.id
    for cand in brief.get("decision_maker_candidates", []):
        exists = s.execute(select(Contact.id).where(Contact.clinic_id == c.id, Contact.full_name == cand["name"])).first()
        if not exists:
            s.add(Contact(clinic_id=c.id, full_name=cand["name"][:200], role=cand["role"][:200], role_verified=False,
                          verification_method=None, data_class="P", source_id=src))


def _score(s: Session, c: Clinic) -> Any:
    sig, _ = build_signals(s, c.id, list(c.specialties))
    sc = score(sig, get_setting("clinic_scoring", {}) or {})
    s.add(LeadScore(clinic_id=c.id, commercial=sc.commercial, marketing_opportunity=sc.marketing_opportunity,
                    scale_growth=sc.scale_growth, decision_maker_access=sc.decision_maker_access, geography=sc.geography,
                    total=sc.total, band=sc.band, rationale={**sc.rationale, "recommendation": [sc.recommendation]}))
    return sc


# ── job handlers ────────────────────────────────────────────────────────────
def run(ctx: JobContext) -> dict[str, Any]:
    ctx.progress(10, "Reading the clinic's website and Instagram data…")
    return research_one(ctx, int(ctx.params["clinic_id"]))


def run_batch(ctx: JobContext) -> dict[str, Any]:
    with session() as s:
        if ctx.params.get("clinic_ids"):
            ids = [int(x) for x in ctx.params["clinic_ids"]]
        else:
            q = select(Clinic.id).where(Clinic.status == str(ctx.params.get("status") or "new")).order_by(Clinic.id)
            ids = list(s.execute(q.limit(int(ctx.params.get("limit") or 50))).scalars())
    done, failed = [], []
    for n, cid in enumerate(ids):
        ctx.progress(int(100 * n / max(1, len(ids))), f"Researching clinic {n + 1} of {len(ids)}…")
        try:
            done.append(research_one(ctx, cid))
        except Exception as e:  # one clinic never stops the batch
            log.exception("research failed", extra={"clinic_id": cid})
            failed.append({"clinic_id": cid, "error": f"{type(e).__name__}: {e}"[:300]})
    return {"researched": len(done), "failed": failed[:50], "ai_unavailable": sum(1 for d in done if d["ai"] != "ok"),
            "results": done[:200]}


def run_rescore(ctx: JobContext) -> dict[str, Any]:
    with session() as s:
        clinics = s.execute(select(Clinic)).scalars().all()
        for n, c in enumerate(clinics):
            _score(s, c)
            if n % 25 == 0:
                ctx.progress(int(100 * n / max(1, len(clinics))), f"Scoring {n + 1}/{len(clinics)}…")
        return {"scored": len(clinics)}
