"""Collect the facts a score needs from the database (no network, no AI)."""

from __future__ import annotations

import statistics
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Account, Post
from app.models_menes import Branch, Contact, ContactPoint, ResearchProfile
from app.research.scoring import Signals, days_since


def instagram_stats(s: Session, clinic_id: int, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    accs = s.execute(select(Account).where(Account.clinic_id == clinic_id)).scalars().all()
    if not accs:
        return {"found": False, "analyzed": False}
    acc = max(accs, key=lambda a: a.followers or 0)
    posts = s.execute(select(Post).where(Post.account_id == acc.id)).scalars().all()
    analyzed = bool(acc.last_scraped_at or acc.last_enriched_at or posts)
    stamps = [p.posted_at for p in posts if p.posted_at]
    ers = [(p.likes + p.comments) / acc.followers for p in posts
           if acc.followers and p.likes is not None and p.comments is not None]
    return {
        "found": True, "analyzed": analyzed, "username": acc.username, "followers": acc.followers,
        "posts_saved": len(posts),
        "last_post_days": days_since(max(stamps), now) if stamps else None,
        "posts_30d": sum(1 for t in stamps if t >= now - timedelta(days=30)) if stamps else (0 if analyzed else None),
        "median_er": statistics.median(ers) if ers else None,
    }


def latest_research(s: Session, clinic_id: int) -> ResearchProfile | None:
    return s.execute(select(ResearchProfile).where(ResearchProfile.clinic_id == clinic_id)
                     .order_by(ResearchProfile.version.desc()).limit(1)).scalar_one_or_none()


def build_signals(s: Session, clinic_id: int, specialties: list[str], now: datetime | None = None) -> tuple[Signals, dict[str, Any]]:
    branches = s.execute(select(Branch).where(Branch.clinic_id == clinic_id)).scalars().all()
    ig = instagram_stats(s, clinic_id, now)
    rp = latest_research(s, clinic_id)
    det = (rp.details if rp else {}) or {}
    mk = det.get("marketing") or {}
    has_contacts = s.execute(select(func.count()).select_from(Contact).where(Contact.clinic_id == clinic_id)).scalar_one()
    verified = s.execute(select(func.count()).select_from(Contact).where(
        Contact.clinic_id == clinic_id, Contact.role_verified.is_(True))).scalar_one()
    pts = s.execute(select(ContactPoint).where(ContactPoint.clinic_id == clinic_id,
                                               ContactPoint.is_business_listing.is_(True))).scalars().all()
    sig = Signals(
        specialties=list(specialties) + list(det.get("services") or [])[:5],
        branches=len(branches),
        cities=[b.city or "" for b in branches],
        areas=[b.area or "" for b in branches],
        website_quality=str(mk.get("website_quality") or det.get("website_quality") or ("unknown" if not rp else "none")),
        has_https=det.get("https"),
        ig_found=bool(ig["found"]),
        ig_analyzed=bool(ig.get("analyzed")),
        ig_followers=ig.get("followers"),
        ig_last_post_days=ig.get("last_post_days"),
        ig_posts_30d=ig.get("posts_30d"),
        ig_median_er=ig.get("median_er"),
        growth_signals=len(det.get("growth_signals") or []),
        verified_contact=verified > 0,
        named_candidate=has_contacts > verified,
        business_email=any(p.channel == "email" for p in pts),
        business_phone=any(p.channel in ("phone", "whatsapp") for p in pts),
    )
    return sig, ig
