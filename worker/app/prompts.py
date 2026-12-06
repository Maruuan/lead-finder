"""Prompt templates live in /prompts as Markdown with a small front matter:

---
name: clinic_research
version: 1.0.0
---
...text with {{variables}}...

The version is stored with every result so outputs stay traceable to the exact prompt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.config import get_settings

_FRONT = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.S)
_VAR = re.compile(r"\{\{\s*([a-z0-9_]+)\s*\}\}")


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    template: str

    def render(self, **values: object) -> str:
        missing = sorted({m for m in _VAR.findall(self.template) if m not in values})
        if missing:
            raise KeyError(f"prompt {self.name} is missing variables: {missing}")
        return _VAR.sub(lambda m: str(values[m.group(1)]), self.template)


def prompts_dir() -> Path:
    configured = get_settings().prompts_dir
    if configured:
        return Path(configured)
    for candidate in (Path("/srv/prompts"), Path(__file__).resolve().parents[2] / "prompts"):
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("prompts directory not found (set PROMPTS_DIR)")


@lru_cache
def load_prompt(name: str) -> Prompt:
    text = (prompts_dir() / f"{name}.md").read_text(encoding="utf-8")
    m = _FRONT.match(text)
    if not m:
        raise ValueError(f"prompt {name} has no front matter")
    meta = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
    return Prompt(name=meta.get("name", name).strip(), version=meta.get("version", "0").strip(), template=m.group(2))
