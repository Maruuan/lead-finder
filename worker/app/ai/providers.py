"""AI providers. Each turns (prompt, JSON schema, optional images) into a JSON object.

Request formats verified against the official docs (2026-12):
- Ollama  POST {base}/api/chat   {model, messages[{role, content, images[b64]}], stream:false,
          format:<JSON schema>, think, options}; usage in prompt_eval_count / eval_count.
- Gemini  POST {base}/v1beta/models/{model}:generateContent with header x-goog-api-key;
          generationConfig.responseMimeType=application/json + responseJsonSchema;
          usage in usageMetadata.promptTokenCount / candidatesTokenCount / thoughtsTokenCount.
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx


class ProviderError(Exception):
    def __init__(self, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass
class AIResult:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    raw_usage: dict[str, Any] = field(default_factory=dict)


@dataclass
class Image:
    data: bytes
    mime_type: str = "image/jpeg"


class Provider(Protocol):
    name: str
    model: str
    is_local: bool

    def generate_json(self, prompt: str, schema: dict[str, Any], images: list[Image] | None = None) -> AIResult: ...


class OllamaProvider:
    name = "ollama"
    is_local = True

    def __init__(self, base_url: str, model: str, http: httpx.Client | None = None, timeout_s: float = 600) -> None:
        self.base = base_url.rstrip("/")
        self.model = model
        self.http = http or httpx.Client()
        self.timeout_s = timeout_s  # local models on CPU can be slow

    def generate_json(self, prompt: str, schema: dict[str, Any], images: list[Image] | None = None) -> AIResult:
        msg: dict[str, Any] = {"role": "user", "content": prompt}
        if images:
            msg["images"] = [base64.b64encode(i.data).decode() for i in images]
        body = {"model": self.model, "messages": [msg], "stream": False, "format": schema,
                "options": {"temperature": 0.2}}
        t0 = time.monotonic()
        try:
            r = self.http.post(f"{self.base}/api/chat", json=body, timeout=self.timeout_s)
        except httpx.ConnectError as e:
            raise ProviderError(f"Ollama is not reachable at {self.base} — is it running on this computer?") from e
        except httpx.TimeoutException as e:
            raise ProviderError("Ollama timed out", retryable=True) from e
        if r.status_code == 404 and "model" in r.text.lower():
            raise ProviderError(f"Ollama model '{self.model}' is not installed. Run: ollama pull {self.model}")
        if r.status_code >= 400:
            raise ProviderError(f"Ollama HTTP {r.status_code}: {r.text[:300]}", retryable=r.status_code >= 500)
        d = r.json()
        return AIResult(
            text=str((d.get("message") or {}).get("content") or ""),
            tokens_in=int(d.get("prompt_eval_count") or 0),
            tokens_out=int(d.get("eval_count") or 0),
            latency_ms=int((time.monotonic() - t0) * 1000),
            raw_usage={k: d.get(k) for k in ("total_duration", "prompt_eval_count", "eval_count")},
        )


class GeminiProvider:
    name = "gemini"
    is_local = False

    def __init__(self, api_key: str, model: str, base_url: str = "https://generativelanguage.googleapis.com",
                 http: httpx.Client | None = None, timeout_s: float = 120) -> None:
        if not api_key:
            raise ProviderError("GEMINI_API_KEY is not set.")
        self.key, self.model, self.base = api_key, model, base_url.rstrip("/")
        self.http = http or httpx.Client()
        self.timeout_s = timeout_s

    def generate_json(self, prompt: str, schema: dict[str, Any], images: list[Image] | None = None) -> AIResult:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for i in images or []:
            parts.append({"inlineData": {"mimeType": i.mime_type, "data": base64.b64encode(i.data).decode()}})
        body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema, "temperature": 0.2},
        }
        t0 = time.monotonic()
        try:
            r = self.http.post(f"{self.base}/v1beta/models/{self.model}:generateContent", json=body,
                               headers={"x-goog-api-key": self.key}, timeout=self.timeout_s)
        except httpx.TimeoutException as e:
            raise ProviderError("Gemini timed out", retryable=True) from e
        if r.status_code >= 400:
            raise ProviderError(f"Gemini HTTP {r.status_code}: {r.text[:300]}", retryable=r.status_code in (429, 500, 503))
        d = r.json()
        try:
            text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError) as e:
            raise ProviderError(f"Gemini returned no content: {json.dumps(d)[:300]}") from e
        u = d.get("usageMetadata") or {}
        return AIResult(
            text=text,
            tokens_in=int(u.get("promptTokenCount") or 0),
            tokens_out=int(u.get("candidatesTokenCount") or 0) + int(u.get("thoughtsTokenCount") or 0),
            latency_ms=int((time.monotonic() - t0) * 1000),
            raw_usage=u,
        )
