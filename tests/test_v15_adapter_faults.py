"""Failure and recovery pairs for every adapter, through the real request, parsing and retry code."""
import asyncio
import json

import httpx
import pytest

from portal import ai_provider as ai, gemini_router as gr, model_tiers, providers, reliability
from portal.pdf_engine import academic_plan, planner
from tests import provider_wire as w
from tests.test_v15_openrouter_free import Upstream

ADAPTERS = {"gemini": (w.gemini, "MAX_TOKENS"), "openrouter": (w.chat, "length"), "groq": (w.chat, "length"),
            "openai": (w.chat, "length"), "claude": (w.claude, "max_tokens"), "grok": (w.chat, "length"),
            "deepseek": (w.chat, "length"), "mistral": (w.chat, "length")}
# Adapters that try another model or key inside one logical request.
RETRIES_TRANSPORT = set(ADAPTERS) - {"openrouter"}
RETRIES_CONTENT = {"gemini", "openrouter"}
CONTENT = {
    "malformed": lambda make, cut: make("this is not json"),
    "truncated": lambda make, cut: make('{"ok": 1}', cut),
    "cut-json": lambda make, cut: make('{"ok": {"a": 1}'),
    "wrong-type": lambda make, cut: make("[1, 2]"),
    "empty": lambda make, cut: make(""),
    "empty-object": lambda make, cut: make("{}"),
    "bad-envelope": lambda make, cut: httpx.Response(200, json=["unexpected"]),
    "html": lambda make, cut: httpx.Response(200, text="<html>gateway</html>"),
}
TRANSPORT = {
    "server": lambda: w.err(500),
    "overloaded": lambda: w.err(503),
    "dropped": lambda: httpx.ConnectError("dropped"),
    "timeout": lambda: httpx.ReadTimeout("no first byte"),
    "interrupted": lambda: httpx.RemoteProtocolError("peer closed mid-response"),
}
QUOTA = {"429": lambda: w.err(429), "429-retry": lambda: w.err(429, headers={"Retry-After": "30"})}


def setup(monkeypatch, name):
    w.reset(monkeypatch, "0" if name in ("gemini", "openrouter", "groq") else "1")
    monkeypatch.setenv(providers.PROVIDERS[name].single_envs[0], "synthetic-key")
    monkeypatch.setenv("AI_PROVIDER", name)

    async def instant(_):
        return None
    monkeypatch.setattr(ai, "_backoff_sleep", instant)


def run(monkeypatch, name, *replies):
    setup(monkeypatch, name)
    wire = w.Wire(monkeypatch, *replies, upstream=Upstream())
    return w.outcome(), len(wire.calls)


@pytest.mark.parametrize("name", ADAPTERS)
def test_control(monkeypatch, name):
    assert run(monkeypatch, name, ADAPTERS[name][0]()) == (w.GOOD, 1)


@pytest.mark.parametrize("fault", CONTENT)
@pytest.mark.parametrize("name", ADAPTERS)
def test_content_fault(monkeypatch, name, fault):
    make, cut = ADAPTERS[name]
    bad = CONTENT[fault](make, cut)
    result, sent = run(monkeypatch, name, bad)
    assert result == "AI_INVALID_SCHEMA" and 1 <= sent <= 3
    result, sent = run(monkeypatch, name, bad, make())
    assert (result, sent) == ((w.GOOD, 2) if name in RETRIES_CONTENT else ("AI_INVALID_SCHEMA", 1))
    assert w.outcome() == w.GOOD  # The next request recovers.


@pytest.mark.parametrize("fault", TRANSPORT)
@pytest.mark.parametrize("name", ADAPTERS)
def test_transport_fault(monkeypatch, name, fault):
    make, _ = ADAPTERS[name]
    result, sent = run(monkeypatch, name, TRANSPORT[fault]())
    assert isinstance(result, str) and ai.failure_class(ai.AIProviderError("", result)) == "transport"
    assert 1 <= sent <= 5
    result, sent = run(monkeypatch, name, TRANSPORT[fault](), make())
    if name in RETRIES_TRANSPORT or fault != "dropped" and fault != "interrupted":
        assert (result, sent) == (w.GOOD, 2)
    else:  # OpenRouter pauses the whole route briefly after a network failure.
        assert (result, sent) == ("AI_NETWORK", 1)


@pytest.mark.parametrize("fault", QUOTA)
@pytest.mark.parametrize("name", ADAPTERS)
def test_quota_fault(monkeypatch, name, fault):
    result, sent = run(monkeypatch, name, QUOTA[fault]())
    assert result == "AI_RATE_LIMIT" and 1 <= sent <= 5
    if name != "openai":
        result, sent = run(monkeypatch, name, QUOTA[fault](), ADAPTERS[name][0]())
        assert (result, sent) == ((w.GOOD, 2) if name in RETRIES_CONTENT else ("AI_RATE_LIMIT", 1))


@pytest.mark.parametrize("name", ADAPTERS)
def test_unavailable_model(monkeypatch, name):
    result, sent = run(monkeypatch, name, w.err(404))
    assert result in ("AI_UNAVAILABLE", "AI_UPSTREAM_ERROR") and 1 <= sent <= 5
    if name in RETRIES_CONTENT:
        assert run(monkeypatch, name, w.err(404), ADAPTERS[name][0]()) == (w.GOOD, 2)


def test_out_of_order_completion_keeps_each_answer(monkeypatch):
    setup(monkeypatch, "gemini")
    order = []

    async def reply(c):
        n = json.loads(c["body"]["contents"][0]["parts"][0]["text"])["n"]
        await asyncio.sleep(3 - n)
        order.append(n)
        return w.gemini(json.dumps({"n": n}))
    w.Wire(monkeypatch, reply)

    async def go():
        with model_tiers.scope(w.REVIEW):
            return await asyncio.gather(*(ai._call_llm_json(w.REVIEW, json.dumps({"n": n})) for n in range(3)))
    assert w.virtual(monkeypatch, go)[0] == [{"n": n} for n in range(3)] and order == [2, 1, 0]


# ---------------------------------------------------------------- semantic faults through the real consumer

SOURCES = [dict(citation=1, title="One"), dict(citation=2, title="Two")]
YES = {"citation": 1, "credible": True}
NO = {"citation": 2, "credible": False, "reason": "Not scholarship."}
SEMANTIC = {
    "missing-id": [YES],
    "no-id": [YES, {"credible": True}],
    "wrong-type": [YES, {"citation": 2, "credible": "yes"}],
    "not-a-list": "fine",
    "unhashable-id": [YES, {"citation": [2], "credible": True}],
    "contradictory": [YES, NO, {"citation": 2, "credible": True}],
}


def screen(monkeypatch, name, *answers):
    setup(monkeypatch, name)
    make = ADAPTERS[name][0]
    wire = w.Wire(monkeypatch, *(make(json.dumps({"results": a})) for a in answers), upstream=Upstream())
    try:
        return asyncio.run(academic_plan.credibility_check(SOURCES, "Topic", planner.provider_call)), len(wire.calls)
    except academic_plan.RecoverableAcademicError:
        return None, len(wire.calls)


@pytest.mark.parametrize("fault", SEMANTIC)
@pytest.mark.parametrize("name", ["gemini", "openrouter", "groq"])
def test_semantic_fault(monkeypatch, name, fault):
    result, sent = screen(monkeypatch, name, SEMANTIC[fault], [YES, NO])
    assert result["rejected"] == [2] and sent == 2
    assert screen(monkeypatch, name, SEMANTIC[fault]) == (None, 2)


def test_delayed_success_and_cleanup(monkeypatch):
    setup(monkeypatch, "gemini")
    live = []

    async def reply(c):
        live.append(c["model"])
        try:
            await asyncio.sleep(500 if c["model"] == gr.MODELS[0] else 10)
            return w.gemini()
        finally:
            live.remove(c["model"])
    w.Wire(monkeypatch, reply)

    async def go():
        answer = await w.scoped()
        return answer, list(live), reliability.provider_gate("gemini").active
    assert w.virtual(monkeypatch, go) == ((w.GOOD, [], 0), pytest.approx(29))
