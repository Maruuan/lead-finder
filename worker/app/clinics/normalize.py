"""Clinic name / domain / handle normalization for dedupe (Arabic + English)."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

_AR_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_AR_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي", "ـ": ""})
# Generic words that don't distinguish one clinic from another.
_STOP = {
    "clinic", "clinics", "center", "centre", "medical", "the", "co", "and", "for",
    "عياده", "عيادات", "مركز", "طبي", "الطبي", "لل", "و",
}
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalize_name(name: str) -> str:
    s = unicodedata.normalize("NFKC", name).lower()
    s = _AR_DIACRITICS.sub("", s).translate(_AR_MAP)
    s = _PUNCT.sub(" ", s)
    words = [w for w in s.split() if w not in _STOP]
    if not words:  # a name made only of generic words: keep it rather than collide everything
        words = s.split()
    return " ".join(words)


def website_domain(url: str | None) -> str | None:
    if not url or not url.strip():
        return None
    u = url.strip()
    host = (urlparse(u if "://" in u else f"https://{u}").hostname or "").lower()
    host = host.removeprefix("www.")
    if not host or "." not in host:
        return None
    if host.endswith(("facebook.com", "instagram.com", "linktr.ee", "wa.me", "google.com", "goo.gl")):
        return None  # not the clinic's own site
    return host


_IG = re.compile(r"(?:instagram\.com/)?@?([A-Za-z0-9._]{1,30})/?(?:[?#].*)?$", re.I)


def instagram_handle(value: str | None) -> str | None:
    if not value or not value.strip():
        return None
    m = _IG.search(value.strip())
    h = m.group(1).lower() if m else None
    return None if h in {None, "p", "reel", "explore", "stories"} else h
