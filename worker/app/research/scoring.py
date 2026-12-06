"""Lead score out of 100 — deterministic and explainable (no AI decides the number).

Weights (owner-approved): commercial 25, marketing opportunity 25, scale & growth 20,
decision-maker access 15, geography 15. Every point comes with a written reason.
Settings `clinic_scoring` can change specialty values and target cities/areas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

DEFAULT_SPECIALTY_VALUE: dict[str, int] = {
    # keyword (English or Arabic, lowercase) -> commercial value 0..25
    "dental": 24, "dentist": 24, "orthodont": 23, "أسنان": 24, "اسنان": 24,
    "derma": 24, "skin": 22, "جلد": 24, "aesthetic": 25, "cosmetic": 25, "تجميل": 25, "plastic": 25,
    "laser": 22, "ليزر": 22, "fertility": 23, "ivf": 23, "حقن مجهري": 23, "gyn": 20, "نساء": 20,
    "ophthal": 20, "eye": 20, "عيون": 20, "ortho": 18, "عظام": 18, "pediatric": 16, "أطفال": 16,
    "physio": 12, "علاج طبيعي": 12, "nutrition": 18, "تغذية": 18, "hair": 22, "شعر": 22,
}
DEFAULT_SPECIALTY = 12
BANDS = [(80, "80+", "Priority field visit or founder review"), (60, "60-79", "Research further; consider a field visit"),
         (40, "40-59", "Keep in the research queue"), (0, "<40", "Deprioritize")]


@dataclass
class Signals:
    specialties: list[str]
    branches: int
    cities: list[str]
    areas: list[str]
    website_quality: str  # none|basic|good|strong|unknown
    has_https: bool | None
    ig_found: bool
    ig_analyzed: bool
    ig_followers: int | None
    ig_last_post_days: int | None
    ig_posts_30d: int | None
    ig_median_er: float | None  # (likes+comments)/followers
    growth_signals: int
    verified_contact: bool
    named_candidate: bool
    business_email: bool
    business_phone: bool


@dataclass
class Score:
    commercial: int
    marketing_opportunity: int
    scale_growth: int
    decision_maker_access: int
    geography: int
    rationale: dict[str, list[str]] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return self.commercial + self.marketing_opportunity + self.scale_growth + self.decision_maker_access + self.geography

    @property
    def band(self) -> str:
        return next(b for lo, b, _ in BANDS if self.total >= lo)

    @property
    def recommendation(self) -> str:
        return next(r for lo, _, r in BANDS if self.total >= lo)


def _cap(v: int, hi: int) -> int:
    return max(0, min(hi, v))


def score(sig: Signals, config: dict[str, Any] | None = None) -> Score:
    cfg = config or {}
    values = {**DEFAULT_SPECIALTY_VALUE, **{k.lower(): int(v) for k, v in (cfg.get("specialty_value") or {}).items()}}
    why: dict[str, list[str]] = {k: [] for k in ("commercial", "marketing_opportunity", "scale_growth",
                                                 "decision_maker_access", "geography")}

    # Commercial potential (25): value of the specialty, small bonus for several branches.
    best, matched = DEFAULT_SPECIALTY, None
    for sp in sig.specialties:
        for kw, v in values.items():
            if kw in sp.lower() and v > best:
                best, matched = v, sp
    why["commercial"].append(f"specialty '{matched}' → {best}" if matched else f"specialty not in the value list → {best}")
    commercial = best
    if sig.branches > 1:
        commercial += 2
        why["commercial"].append(f"{sig.branches} branches → +2")

    # Marketing opportunity (25): a real audience with weak/irregular marketing scores highest.
    mo = 0
    wq = {"none": 8, "basic": 6, "good": 3, "strong": 0}.get(sig.website_quality)
    if wq is None:
        mo += 3
        why["marketing_opportunity"].append("website not assessed → +3")
    else:
        mo += wq
        why["marketing_opportunity"].append(f"website quality '{sig.website_quality}' → +{wq}")
    if sig.has_https is False:
        mo += 1
        why["marketing_opportunity"].append("website without HTTPS → +1")
    if not sig.ig_found:
        mo += 7
        why["marketing_opportunity"].append("no Instagram account found → +7")
    elif not sig.ig_analyzed:
        mo += 3
        why["marketing_opportunity"].append("Instagram linked but not analysed yet → +3")
    else:
        if sig.ig_last_post_days is not None and sig.ig_last_post_days > 30:
            mo += 6
            why["marketing_opportunity"].append(f"last post {sig.ig_last_post_days} days ago → +6")
        if sig.ig_posts_30d is not None and sig.ig_posts_30d < 4:
            mo += 4
            why["marketing_opportunity"].append(f"only {sig.ig_posts_30d} posts in 30 days → +4")
        if sig.ig_median_er is not None and sig.ig_median_er < 0.01:
            mo += 4
            why["marketing_opportunity"].append(f"median engagement {sig.ig_median_er:.2%} (< 1%) → +4")
        if sig.ig_followers is not None and sig.ig_followers >= 2000:
            mo += 4
            why["marketing_opportunity"].append(f"real audience ({sig.ig_followers:,} followers) → +4")

    # Scale & growth (20).
    sg = {0: 0, 1: 4, 2: 8}.get(sig.branches, 12)
    why["scale_growth"].append(f"{sig.branches} branch(es) → +{sg}")
    if sig.ig_followers is not None:
        f = 6 if sig.ig_followers >= 50_000 else 4 if sig.ig_followers >= 10_000 else 2 if sig.ig_followers >= 2_000 else 0
        if f:
            sg += f
            why["scale_growth"].append(f"{sig.ig_followers:,} followers → +{f}")
    if sig.growth_signals:
        g = min(4, 2 * sig.growth_signals)
        sg += g
        why["scale_growth"].append(f"{sig.growth_signals} evidenced growth signal(s) → +{g}")

    # Decision-maker access (15): the best route we have.
    if sig.verified_contact:
        dm, r = 15, "verified decision-maker on record"
    elif sig.named_candidate:
        dm, r = 8, "named decision-maker candidate (unverified)"
    elif sig.business_email:
        dm, r = 5, "business email listed"
    elif sig.business_phone:
        dm, r = 3, "business phone only"
    else:
        dm, r = 0, "no contact route yet"
    why["decision_maker_access"].append(f"{r} → {dm}")

    # Geography (15): target areas from settings.
    targets = cfg.get("targets") or [{"city": "Cairo", "areas": []}, {"city": "Giza", "areas": []}]
    geo, r = 0, "location unknown"
    cities = {c.strip().lower() for c in sig.cities if c}
    areas = {a.strip().lower() for a in sig.areas if a}
    if cities or areas:
        geo, r = 3, "outside target cities"
        for t in targets:
            if str(t.get("city", "")).lower() in cities:
                t_areas = {a.lower() for a in t.get("areas") or []}
                if t_areas and areas & t_areas:
                    geo, r = 15, f"target area in {t['city']}"
                    break
                geo, r = max(geo, 15 if not t_areas else 10), f"target city {t['city']}"
    why["geography"].append(f"{r} → {geo}")

    return Score(_cap(commercial, 25), _cap(mo, 25), _cap(sg, 20), _cap(dm, 15), _cap(geo, 15), why)


def days_since(ts: datetime | None, now: datetime) -> int | None:
    return None if ts is None else max(0, (now - ts).days)
