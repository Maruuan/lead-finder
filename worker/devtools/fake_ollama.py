"""Fake Ollama (/api/chat) for tests and offline demos. NOT used in production.

Returns a research brief that cites the evidence ids present in the prompt, plus ONE claim citing a
non-existent id ("web:99") so the citation check is exercised. Prompts containing "Dr. " yield a
decision-maker candidate. A prompt containing "BROKEN_JSON" gets invalid JSON on the first call.

Run:  uvicorn devtools.fake_ollama:app --port 11435
"""

from __future__ import annotations

import json
import re
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI(title="fake ollama", docs_url=None, redoc_url=None)
STATE: dict[str, Any] = {"calls": [], "broken_once": set()}


@app.post("/api/chat")
async def chat(req: Request) -> JSONResponse:
    body = await req.json()
    prompt: str = body["messages"][-1]["content"]
    STATE["calls"].append({"model": body.get("model"), "has_schema": isinstance(body.get("format"), dict),
                           "stream": body.get("stream"), "chars": len(prompt)})
    key = prompt[:200]
    if "BROKEN_JSON" in prompt and key not in STATE["broken_once"]:
        STATE["broken_once"].add(key)
        return JSONResponse({"message": {"role": "assistant", "content": "{not json"}, "prompt_eval_count": 50, "eval_count": 5})
    if "Classify a reply" in prompt:
        reply = prompt.split("Their reply:", 1)[-1].lower()
        label = ("unsubscribe" if any(w in reply for w in ("stop", "remove", "لا ترسل")) else
                 "interested" if any(w in reply for w in ("yes", "interested", "call me")) else
                 "info_request" if "?" in reply else "not_interested")
        return JSONResponse({"message": {"content": json.dumps({"label": label, "note": "fake classification"})}, "prompt_eval_count": 50, "eval_count": 10})
    if "Write ONE short sentence" in prompt:
        return JSONResponse({"message": {"content": json.dumps({"sentence": "We noticed your clinic is active on Instagram."})}, "prompt_eval_count": 50, "eval_count": 10})
    if "in-person visit" in prompt:
        name = re.search(r"^Clinic: (.+)$", prompt, re.M)
        talk = {"introduction": f"Hello, we are Menes Lab. Could we speak with whoever handles marketing for {name.group(1) if name else 'the clinic'}?",
                "questions": ["Who handles marketing?", "Do you work with an agency?", "May we follow up by WhatsApp?"],
                "watch_outs": ["Fake brief for tests."]}
        return JSONResponse({"message": {"role": "assistant", "content": json.dumps(talk)}, "prompt_eval_count": len(prompt) // 4, "eval_count": 80})
    ids = list(dict.fromkeys(re.findall(r"^\[((?:web|ig):[a-z0-9]+)\]", prompt, re.M)))
    web = [i for i in ids if i.startswith("web:")]
    doctor = re.search(r"(Dr\. [A-Z][a-z]+ [A-Z][a-z]+)", prompt)
    brief = {
        "services": ["General dentistry", "Teeth whitening"] if "dent" in prompt.lower() else [],
        "findings": ([{"claim": "The clinic website describes its services.", "evidence": [web[0]]}] if web else [])
        + ([{"claim": "The clinic has a linked Instagram account.", "evidence": ["ig:profile"]}] if "ig:profile" in ids else [])
        + [{"claim": "The clinic won a national award.", "evidence": ["web:99"]}],
        "hypotheses": [{"statement": "Video content could improve reach.", "basis": "Few posts on Instagram."}],
        "decision_maker_candidates": [{"name": doctor.group(1), "role": "Medical director", "evidence": [web[0]]}] if doctor and web else [],
        "marketing_observations": {"website_quality": "basic" if web else "none", "social_activity": "low", "notes": "fake"},
        "growth_signals": [{"signal": "Opened a new branch.", "evidence": [web[0]]}] if web and "new branch" in prompt.lower() else [],
        "opportunity_summary": "Fake summary for tests.",
    }
    return JSONResponse({"model": body.get("model"), "message": {"role": "assistant", "content": json.dumps(brief)},
                         "done": True, "prompt_eval_count": len(prompt) // 4, "eval_count": 200})


@app.get("/_state")
async def state() -> dict[str, Any]:
    return {"calls": STATE["calls"]}
