"""Quota holds, free-route evidence, credential redaction and envelope faults found in preflight."""
import asyncio
import logging
import time

import httpx
import pytest

from portal import ai_provider as ai, gemini_router as gr, model_tiers, openrouter_free as free
from portal import providers
from tests import provider_wire as w
from tests.test_v15_openrouter_free import A, Upstream, entry

K1, K2 = "CanaryHead-synthetic-0001-TailMark", "OtherHead-synthetic-0002-TailEnd"
GATEWAYS = [("studio", "https://example.invalid")]
PROJECT = {"metadata": {"consumer": "projects/987654321012"}}


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    w.reset(monkeypatch)


def direct(router, keys, reply, prompt=w.REVIEW):
    calls = []

    async def post(base, model, key, body):
        calls.append((model, key))
        return reply(model, key)

    async def go():
        with model_tiers.scope(prompt):
            return await router.run(list(keys), GATEWAYS, {}, post, lambda m, b: b)
    return asyncio.run(go()), calls


def daily(*extra, quota="GenerateRequestsPerDayPerProjectPerModel-FreeTier"):
    return w.err(429, "Quota exceeded", details=[{"violations": [{"quotaId": quota}]}, *extra])


# ---------------------------------------------------------------- redaction

LEAKY = (f"Permission denied on resource project canary-proj-77. Consumer 'api_key:{K1}' has been suspended. "
         f"projects/987654321012 organization org-AbCdEf123456 user_2xYzAbCdEf123 owner@example.com "
         f"key CanaryHead****TailMark other {K2} gsk_abcdefghijklmnop fp {gr.fingerprint(K1)}")
SECRETS = (K1, K2, "CanaryHead", "TailMark", "canary-proj-77", "987654321012", "org-AbCdEf123456",
           "user_2xYzAbCdEf123", "owner@example.com", "gsk_abcdefghijklmnop", gr.fingerprint(K1))


@pytest.mark.parametrize("code", [400, 403, 429, 503])
def test_gemini_logs_hold_no_credential_or_account_identifiers(monkeypatch, caplog, code):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("GEMINI_API_KEYS", f"{K1},{K2}")
    monkeypatch.setenv("SRIT_GEMINI_KEY_PROJECTS", "GEMINI_API_KEYS[1]=a,GEMINI_API_KEYS[2]=a")
    w.Wire(monkeypatch, w.err(code, LEAKY + " kept detail"))
    assert isinstance(w.outcome(), str)
    assert "kept detail" in caplog.text
    assert [s for s in SECRETS if s in caplog.text] == []


def test_adapter_and_network_logs_are_redacted(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("GROQ_API_KEY", K1)
    monkeypatch.setenv("GEMINI_API_KEY", K2)
    monkeypatch.setenv("AI_PROVIDER", "groq")
    w.Wire(monkeypatch, w.err(400, LEAKY))
    assert w.outcome() == "AI_UPSTREAM_ERROR"
    assert [s for s in SECRETS if s in caplog.text] == []
    caplog.clear()
    monkeypatch.setenv("AI_PROVIDER", "gemini")

    async def broken(*a, **k):
        raise httpx.ConnectError(f"failed https://host.invalid/x?key={K2}")
    monkeypatch.setattr(ai, "_call_gemini_resilient", broken)
    assert w.outcome() == "AI_NETWORK"
    assert asyncio.run(ai.call_llm_grounded_sources("topic")) == ([], "")
    assert K2 not in caplog.text and "TailEnd" not in caplog.text


# ---------------------------------------------------------------- quota

def test_declared_shared_project_is_held_after_one_429(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", K1)
    monkeypatch.setenv("GEMINI_API_KEY_2", K2)
    monkeypatch.setenv("SRIT_GEMINI_KEY_PROJECTS", "GEMINI_API_KEY=one,GEMINI_API_KEY_2=one")
    ai.router.allowed = {gr.MODELS[0]}
    wire = w.Wire(monkeypatch, daily())
    assert w.outcome() == w.outcome() == "AI_RATE_LIMIT"
    assert len(wire.calls) == 1
    assert ai.credential_inventory()["gemini"] == {"credentials": 2, "quotaGroups": 1}


def test_pause_taken_before_the_project_was_known_is_shared():
    router = gr.Router()
    router.pause_key(gr.MODELS[0], K1, daily())
    router.pause_key(gr.MODELS[1], K2, w.err(403, details=[PROJECT]))
    router.pause_key(gr.MODELS[1], K1, w.err(403, details=[PROJECT]))
    assert router.key_ready_at(gr.MODELS[0], K2) > time.monotonic()
    assert router._daily_blocked(gr.MODELS[0], K2, time.monotonic())


def test_project_wide_quota_holds_every_model():
    router = gr.Router()
    _, calls = direct(router, [K1], lambda m, k: daily(quota="GenerateRequestsPerDayPerProject-FreeTier"))
    assert len(calls) == 1 and router.daily_exhausted([K1])
    router = gr.Router()
    _, calls = direct(router, [K1], lambda m, k: daily())
    assert len(calls) == len([m for m in gr.MODELS if not model_tiers.is_light(m)])


def test_zero_quota_is_not_retried_every_minute():
    router = gr.Router()
    reply = w.err(429, "Quota exceeded for metric: x/free_tier_requests, limit: 0, model: gemini-helium")
    assert router.pause_key(gr.MODELS[0], K1, reply) > 300


def test_retry_after_503_respects_a_concurrent_quota_hold(monkeypatch):
    router = gr.Router()
    router.allowed = {gr.MODELS[0]}
    direct(router, [K1], lambda m, k: w.gemini())

    async def hold(_):
        router.pause_key(gr.MODELS[0], K1, daily())
    monkeypatch.setattr(gr.asyncio, "sleep", hold)
    _, calls = direct(router, [K1], lambda m, k: w.err(503))
    assert len(calls) == 1


@pytest.mark.parametrize("keys", [K1, f"{K1},{K2}"], ids=["one", "two"])
def test_adapter_cooldown_is_respected(monkeypatch, keys):
    monkeypatch.setenv("GROQ_API_KEYS", keys)
    wire = w.Wire(monkeypatch, w.err(429, headers={"Retry-After": "90"}))
    count = len(keys.split(","))
    assert w.outcome() == "AI_RATE_LIMIT" and len(wire.calls) == count
    assert w.outcome() == "AI_RATE_LIMIT" and len(wire.calls) == count
    now = time.monotonic() + 91
    monkeypatch.setattr(time, "monotonic", lambda: now)
    wire.replies = [w.chat()]
    assert w.outcome() == w.GOOD and len(wire.calls) == count + 1


def endpoint(model, **change):
    row = {"model_id": model, "context_length": 262144, "max_completion_tokens": 65536, "status": 0,
           "uptime_last_30m": 100, "pricing": {"prompt": "0", "completion": "0"},
           "supported_parameters": entry(A)["supported_parameters"]}
    row.update(change)
    return {k: v for k, v in row.items() if v != "absent"}


@pytest.mark.parametrize("status", ["absent", None, "down", True])
def test_unknown_endpoint_status_fails_closed(status):
    model, _ = free.assess(entry(A, 40))
    assert free.verify_endpoints(model, {"data": {"id": A, "endpoints": [endpoint(A, status=status)]}})
    model, _ = free.assess(entry(A, 40))
    assert free.verify_endpoints(model, {"data": {"id": A, "endpoints": [endpoint(A)]}}) == ""


def test_uncertain_price_and_cooldown_send_nothing(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", K1)
    up = Upstream()
    up.catalog = [entry(A, 40, pricing={"prompt": "0", "completion": "unknown"})]
    wire = w.Wire(monkeypatch, w.chat(), upstream=up)
    assert w.outcome() == "AI_UNAVAILABLE" and not wire.calls
    monkeypatch.setattr(free, "ROUTER", free.FreeRouter())
    up.catalog = [entry(A, 40)]
    wire.replies = [w.err(429, headers={"Retry-After": "60"})]
    assert w.outcome() == w.outcome() == "AI_RATE_LIMIT" and len(wire.calls) == 1


# ---------------------------------------------------------------- envelopes

@pytest.mark.parametrize("text", ['{"verdict": "fail", "verdict": "pass"}', '{"score": NaN}'])
def test_ambiguous_json_is_rejected(monkeypatch, text):
    monkeypatch.setenv("GEMINI_API_KEY", K1)
    wire = w.Wire(monkeypatch, w.gemini(text), w.gemini())
    assert w.outcome() == w.GOOD and len(wire.calls) == 2


@pytest.mark.parametrize("body", [
    {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": {"ok": 1}}]}}]},
    {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": '{"ok": 1}', "thought": True}]}}]},
])
def test_non_answer_parts_are_rejected(body):
    assert not ai._valid_gemini_object(httpx.Response(200, json=body))


def test_adapter_falls_back_after_malformed_json(monkeypatch):
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "1")
    monkeypatch.setenv("GROQ_API_KEY", K1)
    monkeypatch.setenv("ANTHROPIC_API_KEY", K2)
    wire = w.Wire(monkeypatch, w.chat("not json"), w.claude())
    assert w.outcome() == w.GOOD and len(wire.calls) == 2


def test_anthropic_non_text_is_rejected():
    with pytest.raises(ValueError):
        providers.ADAPTERS["claude"].extract_text({"content": [{"type": "text", "text": {"ok": 1}}]})


def test_malformed_grounding_is_not_remembered_as_proven(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", K1)
    w.Wire(monkeypatch, httpx.Response(200, text="<html>"))
    assert asyncio.run(ai.call_llm_grounded_sources("topic")) == ([], "")
    assert not ai.grounding_router.proven


# ---------------------------------------------------------------- deadlines

def test_no_attempt_starts_after_the_enclosing_deadline(monkeypatch):
    router, calls = gr.Router(), []

    async def post(base, model, key, body):
        calls.append(model)
        asyncio.get_running_loop().now += 100  # The loop was busy past the deadline.
        return w.err(503)

    async def go():
        with model_tiers.scope(w.REVIEW):
            return await router.run([K1], GATEWAYS, {}, post, lambda m, b: b)
    result, _ = w.virtual(monkeypatch, go)
    assert len(calls) == 1


def test_request_queued_past_its_deadline_is_not_sent(monkeypatch):
    from portal import model_health, reliability
    monkeypatch.setenv("GEMINI_API_KEY", K1)
    wire = w.Wire(monkeypatch, w.gemini())
    gate = reliability.provider_gate("gemini")

    async def go():
        gate.active = gate.limit
        loop = asyncio.get_running_loop()
        loop.call_later(1, lambda: setattr(gate, "active", 0))
        with model_tiers.scope(w.REVIEW), model_health.request(time.monotonic() + 0.5):
            async with httpx.AsyncClient() as client:
                return await ai._post_gemini_generate(client, ai.GEMINI_STUDIO_BASE, gr.MODELS[0], K1, {})
    result, _ = w.virtual(monkeypatch, go)
    assert isinstance(result, TimeoutError) and not wire.calls
