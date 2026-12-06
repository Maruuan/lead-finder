"""run_json: the single entry point for AI calls.

1. Picks the provider configured for the stage (settings `models`), default local Ollama.
2. Enforces the data-class guard (personal data never leaves local AI; cloud needs the flag).
3. Validates the answer against a JSON schema; on failure retries ONCE with the error; then fails.
4. Logs every call to api_usage (Ollama costs $0; cloud tokens priced from settings `model_prices`).
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import jsonschema

from app.ai.guard import assert_allowed
from app.ai.providers import GeminiProvider, Image, OllamaProvider, Provider, ProviderError
from app.config import get_settings
from app.costs import log_usage
from app.db import session
from app.models_menes import SystemFlag
from app.settings_store import get_setting

log = logging.getLogger(__name__)


class AIValidationError(Exception):
    pass


@dataclass
class JsonResult:
    data: dict[str, Any]
    provider: str
    model: str
    attempts: int


def provider_for(stage: str) -> Provider:
    cfg = get_settings()
    choice = ((get_setting("models", {}) or {}).get(stage) or {}) if stage else {}
    name = str(choice.get("provider") or "ollama")
    if name == "gemini":
        return GeminiProvider(cfg.gemini_api_key, str(choice.get("model") or "gemini-3.8-flash"), cfg.gemini_base_url)
    if name != "ollama":
        raise ProviderError(f"Unknown AI provider '{name}' for stage '{stage}'")
    return OllamaProvider(cfg.ollama_base_url, str(choice.get("model") or cfg.ollama_model))


def _cloud_flag() -> bool:
    with session() as s:
        f = s.get(SystemFlag, "cloud_ai_for_public_data")
        return bool(f and f.value)


def _price(model: str, tokens_in: int, tokens_out: int) -> float:
    p = (get_setting("model_prices", {}) or {}).get(model) or {}
    return tokens_in / 1e6 * float(p.get("in_per_m", 0)) + tokens_out / 1e6 * float(p.get("out_per_m", 0))


def _parse(text: str) -> Any:
    t = text.strip()
    if t.startswith("```"):  # some models wrap JSON in a fence despite the schema
        t = t.strip("`")
        t = t[t.find("{"):] if "{" in t else t
    return json.loads(t)


def run_json(
    *,
    stage: str,
    prompt: str,
    schema: dict[str, Any],
    data_classes: list[str],
    job_id: uuid.UUID | None,
    images: list[Image] | None = None,
    provider: Provider | None = None,
    extra_check: Callable[[dict[str, Any]], str | None] | None = None,
) -> JsonResult:
    p = provider or provider_for(stage)
    assert_allowed(p.name, data_classes, cloud_ai_for_public_data=_cloud_flag())
    current = prompt
    last_error = ""
    for attempt in (1, 2):
        try:
            res = p.generate_json(current, schema, images)
        except ProviderError as e:
            log_usage(job_id=job_id, provider=p.name, operation=f"ai:{stage}", model=p.model, units={}, status="failed")
            if e.retryable and attempt == 1:
                continue
            raise
        cost = 0.0 if p.is_local else _price(p.model, res.tokens_in, res.tokens_out)
        try:
            data = _parse(res.text)
            jsonschema.validate(data, schema)
            problem = extra_check(data) if extra_check else None
            if problem:
                raise AIValidationError(problem)
            ok = True
        except (ValueError, jsonschema.ValidationError, AIValidationError) as e:
            ok, last_error = False, str(e).split("\n")[0][:400]
        log_usage(job_id=job_id, provider=p.name, operation=f"ai:{stage}", model=p.model,
                  units={"tokens_in": res.tokens_in, "tokens_out": res.tokens_out, "attempt": attempt},
                  estimated_usd=cost, actual_usd=cost, latency_ms=res.latency_ms, status="ok" if ok else "invalid")
        if ok:
            return JsonResult(data=data, provider=p.name, model=p.model, attempts=attempt)
        log.warning("AI output invalid, retrying with the error", extra={"stage": stage, "error": last_error})
        current = (f"{prompt}\n\nYour previous answer was rejected: {last_error}\n"
                   "Return ONLY JSON that matches the schema exactly.")
    raise AIValidationError(f"AI output still invalid after a retry: {last_error}")
