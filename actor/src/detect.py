"""Region and language detection from public profile data (spec §5.5).

Signals: bio, captions and location tags matched against `regionKeywords`;
external URL country TLD; phone country code; caption/bio language. Every match
is recorded as a reason string, e.g. "region.tld:ae" or "language:es".
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import urlparse

from src.models import Profile

# Country-code TLDs that are commonly used as generic (.io, .co, .me, .tv …) are
# deliberately absent so they don't produce false region signals.
_CC_TLDS = {
    "ae",
    "sa",
    "qa",
    "kw",
    "bh",
    "om",
    "eg",
    "jo",
    "lb",
    "ma",
    "tn",
    "dz",
    "tr",
    "uk",
    "ie",
    "fr",
    "de",
    "es",
    "it",
    "pt",
    "nl",
    "be",
    "ch",
    "at",
    "se",
    "no",
    "dk",
    "fi",
    "pl",
    "cz",
    "gr",
    "ro",
    "hu",
    "ru",
    "ua",
    "us",
    "ca",
    "mx",
    "br",
    "ar",
    "cl",
    "pe",
    "au",
    "nz",
    "in",
    "pk",
    "id",
    "my",
    "sg",
    "ph",
    "th",
    "vn",
    "jp",
    "kr",
    "cn",
    "hk",
    "tw",
    "za",
    "ng",
    "ke",
    "il",
}
_TLD_TO_COUNTRY = {"uk": "GB"}

# International dialing codes → ISO country (longest prefix wins). Covers the
# markets above; extend as needed.
_PHONE_CC = {
    "971": "AE",
    "966": "SA",
    "974": "QA",
    "965": "KW",
    "973": "BH",
    "968": "OM",
    "20": "EG",
    "962": "JO",
    "961": "LB",
    "212": "MA",
    "216": "TN",
    "213": "DZ",
    "90": "TR",
    "44": "GB",
    "353": "IE",
    "33": "FR",
    "49": "DE",
    "34": "ES",
    "39": "IT",
    "351": "PT",
    "31": "NL",
    "32": "BE",
    "41": "CH",
    "43": "AT",
    "46": "SE",
    "47": "NO",
    "45": "DK",
    "358": "FI",
    "48": "PL",
    "420": "CZ",
    "30": "GR",
    "40": "RO",
    "36": "HU",
    "7": "RU",
    "380": "UA",
    "1": "US/CA",
    "52": "MX",
    "55": "BR",
    "54": "AR",
    "56": "CL",
    "51": "PE",
    "61": "AU",
    "64": "NZ",
    "91": "IN",
    "92": "PK",
    "62": "ID",
    "60": "MY",
    "65": "SG",
    "63": "PH",
    "66": "TH",
    "84": "VN",
    "81": "JP",
    "82": "KR",
    "86": "CN",
    "852": "HK",
    "886": "TW",
    "27": "ZA",
    "234": "NG",
    "254": "KE",
    "972": "IL",
}

_SCRIPTS = {
    "ARABIC": "ar",
    "CYRILLIC": "ru",
    "GREEK": "el",
    "HEBREW": "he",
    "THAI": "th",
    "DEVANAGARI": "hi",
    "HANGUL": "ko",
    "HIRAGANA": "ja",
    "KATAKANA": "ja",
    "CJK": "zh",
}

_STOPWORDS: dict[str, set[str]] = {
    "en": {"the", "and", "with", "for", "your", "our", "you", "this", "now", "new", "is", "are"},
    "es": {"el", "la", "los", "las", "y", "con", "para", "tu", "nuestro", "es", "una", "del"},
    "fr": {"le", "la", "les", "et", "avec", "pour", "votre", "notre", "est", "une", "des", "du"},
    "de": {"der", "die", "das", "und", "mit", "für", "ihr", "unser", "ist", "eine", "jetzt"},
    "it": {"il", "lo", "gli", "e", "con", "per", "tuo", "nostro", "è", "una", "della", "di"},
    "pt": {"o", "os", "as", "e", "com", "para", "seu", "nosso", "é", "uma", "do", "da"},
    "nl": {"de", "het", "een", "en", "met", "voor", "jouw", "onze", "is", "nu", "van"},
    "tr": {"ve", "ile", "için", "bir", "bu", "çok", "en", "yeni", "sizin", "bizim"},
    "id": {"dan", "yang", "untuk", "dengan", "ini", "kami", "kamu", "di", "ke", "baru"},
}
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


@dataclass
class Detection:
    region: str | None = None
    language: str | None = None
    reasons: list[str] = field(default_factory=list)
    region_matched: bool = False  # any regionKeywords hit
    language_matched: bool = False  # detected language is in `languages`


def tld_country(url: str | None) -> str | None:
    if not url:
        return None
    host = urlparse(url if "://" in url else f"http://{url}").hostname or ""
    tld = host.rsplit(".", 1)[-1].lower() if "." in host else ""
    if tld in _CC_TLDS:
        return _TLD_TO_COUNTRY.get(tld, tld.upper())
    return None


def phone_country(phone: str | None) -> tuple[str, str] | None:
    """'+971 4 123 4567' → ('971', 'AE'). Only international (+) numbers."""
    if not phone:
        return None
    digits = re.sub(r"[^\d+]", "", phone)
    if not digits.startswith("+"):
        return None
    digits = digits[1:]
    for n in (3, 2, 1):
        code = digits[:n]
        if code in _PHONE_CC:
            return code, _PHONE_CC[code]
    return None


def detect_language(texts: list[str]) -> str | None:
    text = " ".join(t for t in texts if t)
    if not text.strip():
        return None
    scripts: Counter[str] = Counter()
    for ch in text:
        if ch.isalpha():
            name = unicodedata.name(ch, "")
            for key, lang in _SCRIPTS.items():
                if name.startswith(key):
                    scripts[lang] += 1
                    break
            else:
                scripts["latin"] += 1
    if not scripts:
        return None
    top, n = scripts.most_common(1)[0]
    if top != "latin" and n >= 5:
        return top
    words = [w.lower() for w in _WORD.findall(text)]
    scores = {lang: sum(w in sw for w in words) for lang, sw in _STOPWORDS.items()}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] >= 2 else None


def _keyword_hits(text: str | None, keywords: list[str]) -> list[str]:
    if not text:
        return []
    low = text.lower()
    return [k for k in keywords if k.strip() and k.strip().lower() in low]


def detect(
    profile: Profile,
    region_keywords: list[str],
    languages: list[str],
    extra_phones: list[str] | None = None,
) -> Detection:
    d = Detection()
    countries: Counter[str] = Counter()

    for kw in _keyword_hits(profile.bio, region_keywords):
        d.reasons.append(f"region.bio:{kw.lower()}")
    for kw in _keyword_hits(profile.business_address, region_keywords):
        d.reasons.append(f"region.address:{kw.lower()}")
    for post in profile.latest_posts:
        for kw in _keyword_hits(post.location_name, region_keywords):
            d.reasons.append(f"region.location_tag:{kw.lower()}")
        for kw in _keyword_hits(post.caption, region_keywords):
            d.reasons.append(f"region.caption:{kw.lower()}")
    d.reasons = list(dict.fromkeys(d.reasons))
    d.region_matched = bool(d.reasons)

    if c := tld_country(profile.external_url):
        countries[c] += 1
        d.reasons.append(f"region.tld:{c.lower()}")
    for phone in [profile.phone, *(extra_phones or [])]:
        if pc := phone_country(phone):
            countries[pc[1]] += 1
            d.reasons.append(f"region.phone:+{pc[0]}")

    if countries:
        d.region = countries.most_common(1)[0][0]
        # A region keyword that is a country code ("AE", "uk") matches TLD/phone signals.
        codes = {k.strip().upper() for k in region_keywords} | (
            {"GB"} if any(k.strip().lower() == "uk" for k in region_keywords) else set()
        )
        if any(c in codes or set(c.split("/")) & codes for c in countries):
            d.region_matched = True
    elif d.region_matched:
        d.region = d.reasons[0].split(":", 1)[1]

    texts = [profile.bio or ""] + [p.caption or "" for p in profile.latest_posts[:12]]
    d.language = detect_language(texts)
    if d.language:
        d.reasons.append(f"language:{d.language}")
        d.language_matched = d.language in languages
    return d


def phones_in_text(text: str | None) -> list[str]:
    """International numbers written in free text (bio)."""
    if not text:
        return []
    out = []
    for m in re.finditer(r"\+\s?\d[\d\s\-.()]{6,18}\d", text):
        out.append(re.sub(r"[\s\-.()]", "", m.group(0)))
    return out


__all__ = [
    "Detection",
    "detect",
    "detect_language",
    "phone_country",
    "phones_in_text",
    "tld_country",
]
