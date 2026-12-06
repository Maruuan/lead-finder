"""Evidence collection + the research brief schema + citation checks.

Facts vs hypotheses is enforced in code: a finding whose evidence ids don't exist in what we actually
collected is NOT kept as a fact — it is moved to hypotheses and marked as uncited.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

BRIEF_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["services", "findings", "hypotheses", "decision_maker_candidates", "marketing_observations",
                 "growth_signals", "opportunity_summary"],
    "properties": {
        "services": {"type": "array", "items": {"type": "string"}, "maxItems": 30},
        "findings": {"type": "array", "maxItems": 20, "items": {
            "type": "object", "additionalProperties": False, "required": ["claim", "evidence"],
            "properties": {"claim": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}}}}},
        "hypotheses": {"type": "array", "maxItems": 10, "items": {
            "type": "object", "additionalProperties": False, "required": ["statement", "basis"],
            "properties": {"statement": {"type": "string"}, "basis": {"type": "string"}}}},
        "decision_maker_candidates": {"type": "array", "maxItems": 10, "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "role", "evidence"],
            "properties": {"name": {"type": "string"}, "role": {"type": "string"},
                           "evidence": {"type": "array", "items": {"type": "string"}}}}},
        "marketing_observations": {
            "type": "object", "additionalProperties": False, "required": ["website_quality", "social_activity", "notes"],
            "properties": {
                "website_quality": {"type": "string", "enum": ["none", "basic", "good", "strong"]},
                "social_activity": {"type": "string", "enum": ["none", "low", "moderate", "high", "unknown"]},
                "notes": {"type": "string"}}},
        "growth_signals": {"type": "array", "maxItems": 10, "items": {
            "type": "object", "additionalProperties": False, "required": ["signal", "evidence"],
            "properties": {"signal": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}}}}},
        "opportunity_summary": {"type": "string"},
    },
}


@dataclass
class Evidence:
    id: str
    kind: str  # website | instagram | import
    text: str
    url: str | None = None


@dataclass
class EvidenceSet:
    items: list[Evidence] = field(default_factory=list)

    def add(self, kind: str, text: str, url: str | None = None, ident: str | None = None) -> str:
        eid = ident or f"{kind[:3]}:{sum(1 for e in self.items if e.kind == kind) + 1}"
        self.items.append(Evidence(eid, kind, text.strip(), url))
        return eid

    @property
    def ids(self) -> set[str]:
        return {e.id for e in self.items}

    def render(self, max_chars: int = 14000) -> str:
        out, used = [], 0
        for e in self.items:
            line = f"[{e.id}] ({e.kind}{' ' + e.url if e.url else ''})\n{e.text}\n"
            if used + len(line) > max_chars:
                line = line[: max(0, max_chars - used)] + "…\n"
            out.append(line)
            used += len(line)
            if used >= max_chars:
                break
        return "\n".join(out) or "(no evidence collected)"


def enforce_citations(brief: dict[str, Any], valid: set[str]) -> dict[str, Any]:
    """Keep only findings/signals/candidates with real evidence; demote the rest to hypotheses."""
    out = dict(brief)
    kept, demoted = [], []
    for f in brief.get("findings", []):
        ev = [e for e in f.get("evidence", []) if e in valid]
        if ev:
            kept.append({"claim": f["claim"], "evidence": ev})
        else:
            demoted.append({"statement": f["claim"], "basis": "uncited — the AI gave no valid evidence id"})
    out["findings"] = kept
    out["hypotheses"] = list(brief.get("hypotheses", [])) + demoted
    out["growth_signals"] = [
        {"signal": g["signal"], "evidence": [e for e in g.get("evidence", []) if e in valid]}
        for g in brief.get("growth_signals", []) if any(e in valid for e in g.get("evidence", []))
    ]
    out["decision_maker_candidates"] = [
        {"name": c["name"], "role": c["role"], "evidence": [e for e in c.get("evidence", []) if e in valid]}
        for c in brief.get("decision_maker_candidates", []) if any(e in valid for e in c.get("evidence", []))
    ]
    return out
