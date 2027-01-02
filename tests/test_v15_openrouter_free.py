"""Offline checks for strictly free OpenRouter fallback. All traffic goes to a mock transport."""

import asyncio
import json
import logging
import os
import time

import httpx
import pytest

from portal import ai_provider as ai, capabilities, model_tiers, openrouter_free as free, providers
from portal.pdf_engine import planner

KEY = "sk-or-v1-SyntheticSecret0001"
A, B, LIGHT = "z-ai/glm-5.3:free", "moonshotai/kimi-k3:free", "google/gemma-4-31b-it:free"
REVIEW = "TECHNICAL CORRECTNESS CHECK"
REAL_CLIENT = httpx.AsyncClient


def entry(model, score=None, **extra):
    row = {"id": model, "description": "General model.", "context_length": 262144,
           "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
           "pricing": {"prompt": "0", "completion": "0"},
           "top_provider": {"context_length": 262144, "max_completion_tokens": 65536},
           "supported_parameters": ["max_tokens", "temperature", "response_format", "structured_outputs", "reasoning"],
           "reasoning": {"mandatory": True, "supported_efforts": ["high", "low"]}}
    if score is not None:
        row["benchmarks"] = {"artificial_analysis": {"engineering_index": score, "legal_index": score}}
    row.update(extra)
    return row


def ok(content='{"ok": true}', finish="stop", cost=0):
    return httpx.Response(200, json={"choices": [{"finish_reason": finish, "message": {"content": content}}],
                                     "usage": {"total_tokens": 10, "cost": cost}})


def err(code, message="nope", **kw):
    return httpx.Response(code, json={"error": {"code": code, "message": message, **kw.pop("extra", {})}}, **kw)


class Upstream:
    def __init__(self):
        self.catalog = [entry(A, 40), entry(B, 38), entry(LIGHT)]
        self.endpoints = {}
        self.replies = {}
        self.calls, self.gets = [], []
        self.daily = 50
        self.catalog_status = 200
        self.delay = 0

    async def __call__(self, request):
        assert request.url.host == "openrouter.ai"
        path = request.url.path.removeprefix("/api/v1")
        if request.method == "GET":
            self.gets.append(path)
            if path == "/key":
                return httpx.Response(200, json={"data": {"label": KEY, "free_model_daily_requests": {
                    "used": 0, "limit": 50, "remaining": self.daily}}})
            assert "authorization" not in request.headers
            if path == "/models":
                return httpx.Response(self.catalog_status, json={"data": self.catalog})
            model = path.removeprefix("/models/").removesuffix("/endpoints")
            default = [{"model_id": model, "context_length": 262144, "max_completion_tokens": 65536, "status": 0,
                        "uptime_last_30m": 100, "pricing": {"prompt": "0", "completion": "0", "discount": 0},
                        "supported_parameters": entry(A)["supported_parameters"]}]
            return httpx.Response(200, json={"data": {"id": model, "endpoints": self.endpoints.get(model, default)}})
        body = json.loads(request.content)
        self.calls.append(body)
        assert body["model"].endswith(":free") and "models" not in body and "plugins" not in body
        assert set(body["provider"]["max_price"].values()) == {0}
        if self.delay:
            await asyncio.sleep(self.delay)
        reply = self.replies.get(body["model"], self.replies.get("*"))
        if callable(reply):
            reply = reply(request, body)
            if asyncio.iscoroutine(reply):
                reply = await reply
        return reply or ok()

    @property
    def used(self):
        return [c["model"] for c in self.calls]


@pytest.fixture
def up(monkeypatch):
    for name in list(os.environ):
        if providers.is_known_key_variable(name) or name.startswith(("OPENROUTER_", "SRIT_MAX_PROVIDER")) or name in (
                "AI_PROVIDER", "AI_FALLBACK_PROVIDERS", "SRIT_MODEL_TIERS", "GEMINI_BASE_URL"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "0")
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    monkeypatch.setattr(free, "ROUTER", free.FreeRouter())
    monkeypatch.setattr(ai, "router", ai.Router())
    providers.BUDGET.reset()
    upstream = Upstream()
    monkeypatch.setattr(ai.httpx, "AsyncClient", lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(upstream)))
    yield upstream
    providers.BUDGET.reset()


def call(instruction=REVIEW, timeout=30.0):
    async def run():
        with model_tiers.scope(instruction):
            return await ai._call_llm_json(instruction, "{}", timeout=timeout)
    return asyncio.run(run())


def fails(instruction=REVIEW, timeout=30.0):
    with pytest.raises(ai.AIProviderError) as caught:
        call(instruction, timeout)
    assert KEY not in caught.value.message
    return caught.value.code


def gemini(monkeypatch, result):
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gemini")
    seen = []

    async def fake(client, body, total_budget=48.0):
        seen.append(total_budget)
        if isinstance(result, BaseException):
            raise result
        return result, "studio", "gemini-helium", "synthetic-gemini"
    monkeypatch.setattr(ai, "_call_gemini_resilient", fake)
    return seen


def test_credentials_are_discovered_without_exposure(up, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEYS", "synthetic-two,synthetic-three")
    monkeypatch.setenv("OPENROUTER_API_KEY_1", "synthetic-four")
    monkeypatch.setenv("OPENROUTER_API_KEY_2", KEY)
    status = ai.get_ai_provider_status()
    assert status["providers"]["openrouter"]["keyCount"] == 4
    assert KEY not in json.dumps(status) and "synthetic-four" not in json.dumps(status)


def test_healthy_gemini_is_untouched(up, monkeypatch):
    gemini(monkeypatch, httpx.Response(200, json={"candidates": [
        {"finishReason": "STOP", "content": {"parts": [{"text": '{"from":"gemini"}'}]}}]}))
    assert call() == {"from": "gemini"}
    assert not up.calls and not up.gets


@pytest.mark.parametrize("result", [err(429), err(503), None, asyncio.TimeoutError(), httpx.ConnectError("x")])
def test_fallback_after_gemini_failure(up, monkeypatch, result):
    seen = gemini(monkeypatch, result)
    assert providers.configured_chain() == ["gemini", "openrouter"]
    assert call() == {"ok": True}
    assert seen == [pytest.approx(18.0)] and up.used == [A]


def test_exhausted_gemini_is_skipped(up, monkeypatch):
    seen = gemini(monkeypatch, None)
    monkeypatch.setattr(ai.router, "daily_exhausted", lambda keys: True)
    monkeypatch.setattr(ai.router, "wait_seconds", lambda keys=None: 5000.0)
    assert ai.preflight_capabilities(["generation"])["capabilities"]["generation"]["provider"] == "openrouter"
    assert call() == {"ok": True} and not seen
    up.replies["*"] = err(429, "Rate limit exceeded: free-models-per-day")
    assert fails() == "AI_RATE_LIMIT"
    assert fails() == "AI_RATE_LIMIT"
    assert len(up.calls) == 2 and not seen
    row = ai.preflight_capabilities(["generation"])["capabilities"]["generation"]
    assert row["state"] == capabilities.EXHAUSTED and not row["usable"]
    with pytest.raises(ValueError) as caught:
        asyncio.run(planner.provider_call(REVIEW, {}))
    assert caught.value.provider_code == "AI_RATE_LIMIT"


def test_missing_credentials(up, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert fails() == "AI_KEY_MISSING"
    assert asyncio.run(free.ROUTER.generate(None, "s", "u")).reason == "no-credentials"
    assert not up.gets


@pytest.mark.parametrize("stage", ["ACADEMIC PREWRITING PLAN", '"pages":[{"pageId"', REVIEW,
                                   "CITATION ENTAILMENT CHECK", "TARGETED ACADEMIC REPAIR", "unknown work"])
def test_substantive_stages_never_use_light_models(up, monkeypatch, stage):
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "0")
    up.replies.update({A: err(503), B: err(503)})
    assert fails(stage) == "AI_HIGH_DEMAND"
    assert up.used == [A, B]
    assert fails(stage) == "AI_HIGH_DEMAND" and len(up.calls) == 2
    assert call("classify the academic subject") == {"ok": True} and up.used[-1] == LIGHT


def test_only_light_models_means_unavailable(up):
    up.catalog = [entry(LIGHT)]
    assert fails() == "AI_UNAVAILABLE" and not up.calls


@pytest.mark.parametrize("change,reason", [
    ({"pricing": {"prompt": "0", "completion": "0.000001"}}, "paid"),
    ({"pricing": {"prompt": "0", "completion": "0", "request": "0.01"}}, "paid"),
    ({"pricing": {"prompt": "0"}}, "unverified-pricing"),
    ({"pricing": None}, "unverified-pricing"),
    ({"pricing": {"prompt": "-1", "completion": "0"}}, "unverified-pricing"),
    ({"pricing": {"prompt": "NaN", "completion": "0"}}, "unverified-pricing"),
    ({"pricing": {"prompt": "0", "completion": "0", "overrides": [{"prompt": "1"}]}}, "unverified-pricing"),
    ({"id": "z-ai/glm-5.3"}, "not-a-fixed-free-variant"),
    ({"id": "openrouter/free"}, "not-a-fixed-free-variant"),
    ({"supported_parameters": ["tools"]}, "no-json-mode"),
    ({"expiration_date": "2020-01-01"}, "expiring"),
    ({"top_provider": {"context_length": 8000, "max_completion_tokens": 2000}}, "insufficient-capacity"),
])
def test_catalog_rejections(change, reason):
    assert free.assess({**entry(A, 40), **change}) == (None, reason)


def test_capability_needs_evidence():
    assert free.assess(entry("new/model-x:free"))[0] is None
    assert free.assess(entry("new/model-x:free", 45))[1] == "capable"
    assert free.assess(entry("new/model-8b:free", 45))[1] == "light"
    assert free.assess(entry(A, 10))[1] == "light"


def test_unavailable_models(up):
    up.endpoints[A] = []
    up.replies[B] = err(404)
    assert fails() == "AI_UNAVAILABLE" and up.used == [B]
    assert fails() == "AI_UNAVAILABLE" and up.used == [B]


def test_paid_endpoint_and_stale_catalog_fail_closed(up):
    up.endpoints[A] = [{"pricing": {"prompt": "0.1", "completion": "0"}}]
    call()
    assert up.used == [B]
    free.ROUTER.catalog_until = 0
    up.catalog_status = 500
    assert fails() == "AI_UNAVAILABLE" and fails() == "AI_UNAVAILABLE"
    assert up.used == [B] and up.gets.count("/models") == 2


@pytest.mark.parametrize("reply", [ok("not json"), ok('{"a": {"b": 1}'), ok("[]"), ok("{}"), ok(None),
                                   ok('{"a":1,"a":2}'), ok('{"a":1}', "length"), httpx.Response(200, text="<html>")])
def test_malformed_output(up, reply):
    up.replies["*"] = reply
    assert fails() == "AI_INVALID_SCHEMA" and up.used == [A, B]


def test_malformed_then_good_and_embedded_error(up):
    up.replies[A] = ok("garbage")
    up.replies[B] = ok('```json\n{"ok": 1}\n```')
    assert call() == {"ok": 1}
    free.ROUTER.cool.clear()
    up.replies[A] = httpx.Response(200, json={"error": {"code": 502, "message": "x"}})
    assert call() == {"ok": 1}


def test_quota(up, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY_2", "synthetic-second")
    up.replies["*"] = err(429, "Rate limit exceeded: free-models-per-day. Add 10 credits")
    assert fails() == "AI_RATE_LIMIT"
    assert fails() == "AI_RATE_LIMIT"
    assert len(up.calls) == 1


def test_known_daily_and_minute_limits_send_nothing(up):
    up.daily = 0
    assert fails() == "AI_RATE_LIMIT" and not up.calls
    free.ROUTER.daily_left = 50
    free.ROUTER.window.extend([time.monotonic()] * free.PER_MINUTE)
    assert fails() == "AI_RATE_LIMIT" and not up.calls


def test_model_rate_limit_cools_only_that_model(up):
    up.replies[A] = err(429, "Provider returned error", headers={"Retry-After": "90"})
    assert call() == call() == {"ok": True}
    assert up.used == [A, B, B]
    assert free.ROUTER.diagnostics()["coolingModels"][A]["seconds"] > 80


def test_rejected_key_moves_to_next(up, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY_2", "synthetic-second")
    up.replies["*"] = lambda r, b: err(401) if KEY in r.headers["authorization"] else ok()
    assert call() == call() == {"ok": True}
    assert len(up.calls) == 3


def test_timeout_is_bounded(up, monkeypatch):
    monkeypatch.setattr(model_tiers, "budget", lambda: (0.2, 10.0))
    up.delay = 5
    began = time.monotonic()
    assert fails() == "AI_TIMEOUT"
    assert time.monotonic() - began < 3 and up.used == [A, B]
    assert not any(free.ROUTER.flying.values())


def test_concurrent_requests_share_discovery_and_quota(up):
    up.delay, up.daily = 0.02, 6

    async def run():
        with model_tiers.scope(REVIEW):
            return await asyncio.gather(*(ai._call_llm_json(REVIEW, "{}", 20.0) for _ in range(10)),
                                        return_exceptions=True)
    results = asyncio.run(run())
    assert results.count({"ok": True}) == 6 and len(up.calls) == 6
    assert {r.code for r in results if isinstance(r, Exception)} == {"AI_RATE_LIMIT"}
    assert up.gets.count("/models") == 1 and up.gets.count("/key") == 1
    assert set(up.used) == {A, B}


@pytest.mark.parametrize("name", ["openai", "claude", "grok", "deepseek", "mistral"])
@pytest.mark.parametrize("flag", ["0", "false", "off"])
def test_explicit_paid_provider_rejected(up, monkeypatch, name, flag):
    spec = providers.PROVIDERS[name]
    monkeypatch.setenv(spec.single_envs[0], "synthetic-paid")
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", flag)
    monkeypatch.setenv("AI_PROVIDER", name)
    monkeypatch.setenv("AI_FALLBACK_PROVIDERS", name)
    assert providers.configured_chain() == []
    assert not providers.is_authorized(spec, explicit=True)
    assert fails() == "AI_PERMISSION"
    with pytest.raises(ai.AIProviderError):
        asyncio.run(providers.ADAPTERS[name].complete_json(None, "s", "u"))
    assert not providers.supports("openai", "search") and not up.calls


@pytest.mark.parametrize("model", ["openai/gpt-5", "openrouter/auto", "openrouter/free", A + ":online"])
def test_explicit_paid_model_rejected(up, monkeypatch, model):
    monkeypatch.setenv("AI_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_MODEL", model)
    assert fails() == "AI_PERMISSION" and not up.calls


def test_pinned_models_still_verified(up, monkeypatch):
    monkeypatch.setenv("OPENROUTER_MODEL", f"{B},openai/gpt-5")
    monkeypatch.setenv("OPENROUTER_LIGHT_MODEL", "openai/gpt-5")
    call()
    call("RESEARCH SEARCH PLAN")
    assert up.used == [B, B]
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://example.com/v1/chat/completions")
    assert providers.configured_chain() == []


def test_unexpected_charge_disables_route(up):
    up.replies["*"] = ok(cost=0.01)
    assert fails() == "AI_UNAVAILABLE" and fails() == "AI_UNAVAILABLE"
    assert len(up.calls) == 1


def test_budget_and_adapter(up, monkeypatch):
    async def run():
        async with ai.httpx.AsyncClient() as client:
            return await providers.ADAPTERS["openrouter"].complete_json(client, "s", "u")
    resp, model, key = asyncio.run(run())
    assert resp.status_code == 200 and model == A and key == ""
    monkeypatch.setenv("SRIT_MAX_PROVIDER_CALLS", "1")
    assert fails() == "AI_BUDGET_EXCEEDED"


def test_diagnostics_are_sanitized(up, caplog):
    caplog.set_level(logging.DEBUG)
    up.replies["*"] = err(500, f"bad key {KEY} for user@example.com")
    fails()
    dumped = json.dumps(ai.get_ai_provider_status()) + caplog.text
    assert "overloaded" in dumped and KEY not in dumped and "example.com" not in dumped
