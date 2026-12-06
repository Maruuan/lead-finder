"""Same rules as the actor and the web: lowercase, no '@', [a-z0-9._]{1,30}, not a reserved path."""

import re

_USERNAME_RE = re.compile(r"^[a-z0-9._]{1,30}$")
_URL_USER_RE = re.compile(r"instagram\.com/([A-Za-z0-9._]{1,30})/?(?:[?#].*)?$", re.I)
_RESERVED = {"p", "reel", "reels", "explore", "stories", "tv", "accounts", "about", "legal", "direct", "developer"}


def normalize_username(raw: str) -> str | None:
    s = raw.strip()
    m = _URL_USER_RE.search(s)
    if m:
        s = m.group(1)
    s = s.lstrip("@").lower()
    return None if s in _RESERVED or not _USERNAME_RE.match(s) else s
