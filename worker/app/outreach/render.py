"""Template variables. Must match web/src/lib/outreach.ts (ALLOWED_VARS)."""

from __future__ import annotations

import re

ALLOWED_VARS = ("clinic_name", "contact_name", "area", "specialty", "personal_line", "sender_name")
_VAR = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")


def variables(body: str) -> list[str]:
    return list(dict.fromkeys(_VAR.findall(body)))


def render(body: str, values: dict[str, str]) -> str:
    unknown = [v for v in variables(body) if v not in ALLOWED_VARS]
    if unknown:
        raise ValueError(f"unknown template variables: {', '.join(unknown)}")
    out = _VAR.sub(lambda m: (values.get(m.group(1)) or "").strip(), body)
    out = re.sub(r"[ \t]{2,}", " ", out)           # empty variables leave no double spaces
    out = re.sub(r" +([,.!?،])", r"\1", out)        # …or a space before punctuation
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()
