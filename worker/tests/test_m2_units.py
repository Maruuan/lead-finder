"""M2 units: scoring, citations, prompts, website reader safety, providers, AI runner."""

from __future__ import annotations

import json
import socket
from typing import Any

import httpx
import pytest

from app.ai.guard import DataClassViolation
from app.ai.providers import AIResult, GeminiProvider, OllamaProvider, ProviderError
from app.prompts import Prompt
from app.research.brief import BRIEF_SCHEMA, EvidenceSet, enforce_citations
from app.research.scoring import Signals, score
from app.research.website import SiteReader, UnsafeURL, assert_public


def _sig(**kw: Any) -> Signals:
    base = dict(specialties=["Dental"], branches=1, cities=["Cairo"], areas=["Zamalek"], website_quality="basic",
                has_https=True, ig_found=True, ig_analyzed=True, ig_followers=12_000, ig_last_post_days=45,
                ig_posts_30d=1, ig_median_er=0.004, growth_signals=0, verified_contact=False, named_candidate=True,
                business_email=True, business_phone=True)
    base.update(kw)
    return Signals(**base)  # type: ignore[arg-type]


class TestScoring:
    def test_weak_marketing_big_audience_dental_cairo(self) -> None:
        s = score(_sig())
        assert (s.commercial, s.marketing_opportunity, s.scale_growth, s.decision_maker_access, s.geography) == (24, 24, 8, 8, 15)
        assert s.total == 79 and s.band == "60-79"
        assert any("last post 45 days ago" in r for r in s.rationale["marketing_opportunity"])

    def test_caps_and_bands(self) -> None:
        s = score(_sig(specialties=["Aesthetic"], branches=3, verified_contact=True, website_quality="none", has_https=False))
        assert s.commercial == 25 and s.marketing_opportunity == 25 and s.decision_maker_access == 15  # capped
        assert s.total == 25 + 25 + 16 + 15 + 15 and s.band == "80+" and "Priority" in s.recommendation

    def test_unknowns_score_low_but_explained(self) -> None:
        s = score(_sig(specialties=[], branches=0, cities=[], areas=[], website_quality="unknown", has_https=None, ig_found=False,
                       ig_analyzed=False, ig_followers=None, named_candidate=False, business_email=False, business_phone=False))
        assert s.geography == 0 and s.decision_maker_access == 0 and s.commercial == 12
        assert s.marketing_opportunity == 3 + 7 and s.band == "<40"
        assert s.rationale["geography"] == ["location unknown → 0"]

    def test_arabic_specialty_and_custom_targets(self) -> None:
        s = score(_sig(specialties=["جلدية"], cities=["Alexandria"], areas=["Smouha"]),
                  {"targets": [{"city": "Alexandria", "areas": ["Smouha"]}], "specialty_value": {"جلدية": 25}})
        assert s.commercial == 25 and s.geography == 15
        assert score(_sig(cities=["Aswan"], areas=[])).geography == 3


def test_enforce_citations_demotes_uncited_findings() -> None:
    brief = {"findings": [{"claim": "real", "evidence": ["web:1", "web:99"]}, {"claim": "made up", "evidence": ["web:99"]}],
             "hypotheses": [{"statement": "h", "basis": "b"}],
             "decision_maker_candidates": [{"name": "Dr. A", "role": "Owner", "evidence": ["web:7"]}],
             "growth_signals": [{"signal": "new branch", "evidence": ["web:1"]}]}
    out = enforce_citations(brief, {"web:1", "ig:profile"})
    assert out["findings"] == [{"claim": "real", "evidence": ["web:1"]}]
    assert out["hypotheses"][-1] == {"statement": "made up", "basis": "uncited — the AI gave no valid evidence id"}
    assert out["decision_maker_candidates"] == [] and len(out["growth_signals"]) == 1


def test_evidence_render_and_prompt_render() -> None:
    ev = EvidenceSet()
    ev.add("website", "Hello", "https://x.eg", ident="web:1")
    assert "[web:1] (website https://x.eg)\nHello" in ev.render()
    p = Prompt("t", "1.0.0", "A {{a}} B {{ b }}")
    assert p.render(a=1, b="x") == "A 1 B x"
    with pytest.raises(KeyError, match="missing variables"):
        p.render(a=1)


def _resolver(mapping: dict[str, str]) -> Any:
    def r(host: str, port: int) -> list[Any]:
        if host not in mapping:
            raise socket.gaierror("nope")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (mapping[host], port))]
    return r


def test_assert_public_blocks_private_targets() -> None:
    r = _resolver({"clinic.eg": "93.184.216.34", "db": "172.18.0.2", "localhost": "127.0.0.1", "meta": "169.254.169.254"})
    assert_public("https://clinic.eg/", r)
    for bad in ("http://db:5432/", "http://localhost:8000/jobs", "http://meta/latest", "ftp://clinic.eg", "https://unknown.eg"):
        with pytest.raises(UnsafeURL):
            assert_public(bad, r)


def test_site_reader_pages_socials_contacts_robots_and_redirect_guard() -> None:
    pages = {
        "https://clinic.eg/": (200, '<html><title>Smile</title><meta name="description" content="Dental care">'
                                    '<a href="/about-us">About</a><a href="https://www.instagram.com/smile.eg/?hl=en">IG</a>'
                                    '<a href="mailto:info@clinic.eg">mail</a><a href="tel:+20 2 1234 5678">call</a>'
                                    '<script>secret()</script><p>We treat teeth</p></html>'),
        "https://clinic.eg/about-us": (200, "<p>Dr. Mona Adel founded the clinic.</p><a href='/private'>x</a>"),
        "https://clinic.eg/robots.txt": (200, "User-agent: *\nDisallow: /private"),
        "https://evil.eg/": (302, ""),
    }

    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url == "https://evil.eg/":
            return httpx.Response(302, headers={"location": "http://internal/"})
        st, body = pages.get(url, (404, ""))
        return httpx.Response(st, text=body, headers={"content-type": "text/html"})

    reader = SiteReader(http=httpx.Client(transport=httpx.MockTransport(handler)),
                        resolver=_resolver({"clinic.eg": "93.184.216.34", "evil.eg": "93.184.216.35", "internal": "10.0.0.5"}))
    res = reader.read("clinic.eg")
    assert [p.url for p in res.pages] == ["https://clinic.eg/", "https://clinic.eg/about-us"]
    assert res.pages[0].title == "Smile" and "secret" not in res.pages[0].text and "We treat teeth" in res.pages[0].text
    assert res.socials == {"instagram": "https://www.instagram.com/smile.eg/"}
    assert res.emails == ["info@clinic.eg"] and res.phones == ["+20212345678"] and res.https
    bad = SiteReader(http=httpx.Client(transport=httpx.MockTransport(handler)),
                     resolver=_resolver({"evil.eg": "93.184.216.35", "internal": "10.0.0.5"})).read("https://evil.eg/")
    assert bad.pages == [] and any("non-public" in e for e in bad.errors)


def test_provider_request_shapes() -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"], seen["key"] = str(req.url), json.loads(req.content), req.headers.get("x-goog-api-key")
        if "ollama" in str(req.url):
            return httpx.Response(200, json={"message": {"content": "{}"}, "prompt_eval_count": 11, "eval_count": 3})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}],
                                         "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 2, "thoughtsTokenCount": 5}})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    r: AIResult = OllamaProvider("http://ollama:11434", "gpt-oss:20b", http).generate_json("hi", {"type": "object"})
    assert seen["url"] == "http://ollama:11434/api/chat" and seen["body"]["format"] == {"type": "object"}
    assert seen["body"]["stream"] is False and (r.tokens_in, r.tokens_out) == (11, 3)
    g = GeminiProvider("k", "gemini-3.8-flash", "https://gemini.test", http).generate_json("hi", {"type": "object"})
    assert seen["url"] == "https://gemini.test/v1beta/models/gemini-3.8-flash:generateContent" and seen["key"] == "k"
    assert seen["body"]["generationConfig"] == {"responseMimeType": "application/json", "responseJsonSchema": {"type": "object"}, "temperature": 0.2}
    assert (g.tokens_in, g.tokens_out) == (7, 7)  # thoughts count as output
    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        GeminiProvider("", "m")

    def down(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")
    with pytest.raises(ProviderError, match="not reachable"):
        OllamaProvider("http://ollama:11434", "m", httpx.Client(transport=httpx.MockTransport(down))).generate_json("x", {})


class FakeProvider:
    is_local = True

    def __init__(self, outputs: list[str], name: str = "ollama") -> None:
        self.outputs, self.name, self.model, self.prompts = outputs, name, "fake", []  # type: ignore[var-annotated]

    def generate_json(self, prompt: str, schema: dict[str, Any], images: Any = None) -> AIResult:
        self.prompts.append(prompt)
        return AIResult(self.outputs.pop(0), 10, 5)


def _valid_brief() -> str:
    return json.dumps({"services": [], "findings": [], "hypotheses": [], "decision_maker_candidates": [],
                       "marketing_observations": {"website_quality": "none", "social_activity": "unknown", "notes": ""},
                       "growth_signals": [], "opportunity_summary": ""})


@pytest.mark.usefixtures("no_db_flag")
def test_runner_retries_once_with_error_then_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ai import runner

    monkeypatch.setattr(runner, "log_usage", lambda **kw: None)
    p = FakeProvider(["{bad", _valid_brief()])
    res = runner.run_json(stage="t", prompt="P", schema=BRIEF_SCHEMA, data_classes=["P"], job_id=None, provider=p)  # type: ignore[arg-type]
    assert res.attempts == 2 and "previous answer was rejected" in p.prompts[1]
    p2 = FakeProvider(['{"services": 1}', '{"services": 2}'])
    with pytest.raises(runner.AIValidationError, match="still invalid"):
        runner.run_json(stage="t", prompt="P", schema=BRIEF_SCHEMA, data_classes=["B"], job_id=None, provider=p2)  # type: ignore[arg-type]
    cloud = FakeProvider([_valid_brief()], name="gemini")
    cloud.is_local = False
    with pytest.raises(DataClassViolation):
        runner.run_json(stage="t", prompt="P", schema=BRIEF_SCHEMA, data_classes=["P", "B"], job_id=None, provider=cloud)  # type: ignore[arg-type]
    assert cloud.prompts == []  # nothing was sent


@pytest.fixture
def no_db_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ai import runner

    monkeypatch.setattr(runner, "_cloud_flag", lambda: True)
