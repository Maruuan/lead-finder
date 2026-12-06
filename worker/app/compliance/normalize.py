"""Normalization + hashing of contact values, so suppression matches however a value was typed.
Must match web/src/lib/contact-values.ts."""

import hashlib
import re

_DIGITS = re.compile(r"\D+")


def normalize_value(channel: str, value: str) -> str:
    v = value.strip()
    if channel == "email":
        return v.lower()
    if channel in ("phone", "whatsapp"):
        plus = v.startswith("+") or v.startswith("00")
        digits = _DIGITS.sub("", v)
        if v.startswith("00"):
            digits = digits[2:]
        return ("+" if plus else "") + digits
    if channel in ("instagram_dm", "linkedin"):
        return v.lower().lstrip("@").rstrip("/")
    return v.lower()


def value_hash(channel: str, value: str) -> str:
    kind = "phone" if channel in ("phone", "whatsapp") else channel  # a number suppressed for calls is suppressed for WhatsApp too
    return hashlib.sha256(f"{kind}:{normalize_value(channel, value)}".encode()).hexdigest()
