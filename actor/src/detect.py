"""Region / language / contact detection from public profile signals.

Every signal that contributed is returned as a human-readable reason so the app can show
*why* an account matched (spec: record which signals matched in matchReasons).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import urlparse

import phonenumbers
import py3langid

from src.models import Profile

EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}(?![\w-])")
_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
# ccTLDs widely used as generic brand domains -> not a location signal.
_GENERIC_CCTLDS = {"co", "io", "ai", "tv", "me", "fm", "ly", "gg", "to", "cc", "ws", "so", "app"}
_TLD_SPECIAL = {"uk": "GB"}


@dataclass
class Contacts:
    email: str | None = None
    phone: str | None = None  # E.164
    sources: list[str] = field(default_factory=list)


def find_emails(text: str) -> list[str]:
    out: list[str] = []
    for m in EMAIL_RE.findall(text or ""):
        e = m.strip(".").lower()
        if not e.endswith(_IMAGE_EXT) and e not in out:
            out.append(e)
    return out


def find_phones(text: str, region_hint: str | None = None) -> list[str]:
    """Only numbers phonenumbers considers valid. Without a region hint, '+' prefix is required."""
    out: list[str] = []
    for m in phonenumbers.PhoneNumberMatcher(text or "", region_hint):
        if phonenumbers.is_valid_number(m.number):
            e164 = phonenumbers.format_number(m.number, phonenumbers.PhoneNumberFormat.E164)
            if e164 not in out:
                out.append(e164)
    return out


def contacts_from_profile(p: Profile) -> Contacts:
    c = Contacts()
    emails = find_emails(p.bio or "")
    if emails:
        c.email, c.sources = emails[0], c.sources + ["email:bio"]
    phones = find_phones(p.bio or "")
    if phones:
        c.phone, c.sources = phones[0], c.sources + ["phone:bio"]
    return c


def flag_countries(text: str) -> list[str]:
    """🇦🇪 -> 'AE' (pairs of regional indicator symbols)."""
    codes = []
    chars = [ord(ch) for ch in text or ""]
    i = 0
    while i < len(chars) - 1:
        a, b = chars[i], chars[i + 1]
        if 0x1F1E6 <= a <= 0x1F1FF and 0x1F1E6 <= b <= 0x1F1FF:
            codes.append(chr(a - 0x1F1E6 + 65) + chr(b - 0x1F1E6 + 65))
            i += 2
        else:
            i += 1
    return codes


def tld_country(url: str) -> str | None:
    host = (urlparse(url if "://" in url else f"https://{url}").hostname or "").lower()
    tld = host.rsplit(".", 1)[-1] if "." in host else ""
    if len(tld) != 2 or tld in _GENERIC_CCTLDS:
        return None
    return _TLD_SPECIAL.get(tld, tld.upper())


@dataclass
class RegionResult:
    region: str | None
    reasons: list[str]
    keyword_hits: list[str]


def detect_region(p: Profile, region_keywords: list[str], phones: list[str] | None = None) -> RegionResult:
    votes: Counter[str] = Counter()
    reasons: list[str] = []
    for e164 in phones if phones is not None else find_phones(p.bio or ""):
        rc = phonenumbers.region_code_for_number(phonenumbers.parse(e164))
        if rc and rc != "ZZ":
            votes[rc] += 2
            reasons.append(f"region:phone_code:{e164[:4]}→{rc}")
    for url in p.external_urls:
        cc = tld_country(url)
        if cc:
            votes[cc] += 2
            reasons.append(f"region:url_tld:.{cc.lower()}")
    for cc in flag_countries(f"{p.bio or ''} {p.full_name or ''}"):
        votes[cc] += 1
        reasons.append(f"region:flag_emoji:{cc}")
    if p.business_address:
        cc = (p.business_address.get("country_code") or p.business_address.get("countryCode") or "").upper()
        if len(cc) == 2:
            votes[cc] += 3
            reasons.append(f"region:business_address:{cc}")

    # Free-text keywords (cities/countries) against every textual location signal.
    fields = {
        "bio": p.bio or "",
        "name": p.full_name or "",
        "address": " ".join((p.business_address or {}).values()),
        "post_location": " ".join(x.location_name or "" for x in (p.latest_posts or [])),
    }
    hits: list[str] = []
    for kw in region_keywords:
        k = kw.strip()
        if not k:
            continue
        if len(k) == 2 and k.isalpha() and k.upper() in votes:
            hits.append(k)
            reasons.append(f"region:code_match:{k.upper()}")
            continue
        pat = re.compile(rf"(?<!\w){re.escape(k)}(?!\w)", re.I)
        for name, text in fields.items():
            if pat.search(text):
                hits.append(k)
                reasons.append(f"region:keyword:'{k}' in {name}")
                break
    region = votes.most_common(1)[0][0] if votes else None
    return RegionResult(region=region, reasons=reasons, keyword_hits=hits)


def detect_language(p: Profile, min_chars: int = 25) -> tuple[str | None, list[str]]:
    caps = " ".join((x.caption or "")[:300] for x in (p.latest_posts or [])[:9])
    text = re.sub(r"[#@]\w+|https?://\S+", " ", f"{p.bio or ''} {caps}")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < min_chars:
        return None, []
    lang, _score = py3langid.classify(text)
    return str(lang), [f"language:{lang} (bio+captions)"]
