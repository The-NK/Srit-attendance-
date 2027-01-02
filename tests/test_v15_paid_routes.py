"""Offline adversarial checks that no paid inference route escapes SRIT_ALLOW_PAID_PROVIDERS=0."""

import asyncio
import os

import httpx
import pytest

from portal import ai_provider as ai, capabilities, openrouter_free as free, providers
from tests.test_v15_openrouter_free import A, Upstream

REAL_CLIENT = httpx.AsyncClient
STUDIO, VERTEX = ai.GEMINI_STUDIO_BASE, ai.GEMINI_VERTEX_EXPRESS_BASE
GATEWAYS = [("studio", STUDIO), ("vertex", VERTEX)]
BODY = {"contents": [{"role": "user", "parts": [{"text": "hi"}]}]}
SEARCH = {**BODY, "tools": [{"google_search": {}}]}
PAID = [n for n, s in providers.PROVIDERS.items() if s.paid]


def gemini_ok():
    return httpx.Response(200, json={"candidates": [
        {"finishReason": "STOP", "content": {"parts": [{"text": '{"ok": true}'}]}}]})


def chat_ok():
    return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": '{"ok": true}'}}],
                                     "stop_reason": "end_turn", "content": [{"type": "text", "text": '{"ok": true}'}]})


class Net:
    def __init__(self):
        self.hosts = []
        self.reply = lambda r: gemini_ok() if "googleapis" in r.url.host else chat_ok()
        self.redirects = False

    async def __call__(self, request):
        self.hosts.append(request.url.host)
        out = self.reply(request)
        return await out if asyncio.iscoroutine(out) else out

    def client(self, **kw):
        return REAL_CLIENT(transport=httpx.MockTransport(self), follow_redirects=self.redirects)


@pytest.fixture
def net(monkeypatch):
    for name in list(os.environ):
        if providers.is_known_key_variable(name) or name.endswith("_BASE_URL") or name.startswith(
                ("OPENROUTER_", "SRIT_MAX_PROVIDER")) or name in ("AI_PROVIDER", "AI_FALLBACK_PROVIDERS", "SRIT_GROUNDED_SEARCH"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gemini")
    monkeypatch.setattr(ai, "router", ai.Router())
    monkeypatch.setattr(ai, "grounding_router", capabilities.SearchRouter(ai.router))
    monkeypatch.setattr(ai, "_grounded_source_cache", {})
    monkeypatch.setattr(free, "ROUTER", free.FreeRouter())
    providers.BUDGET.reset()
    n = Net()
    monkeypatch.setattr(httpx, "AsyncClient", n.client)
    yield n
    providers.BUDGET.reset()


def run(fn):
    async def go():
        async with httpx.AsyncClient() as client:
            return await fn(client)
    return asyncio.run(go())


def refused(fn):
    with pytest.raises(ai.AIProviderError) as caught:
        run(fn)
    assert caught.value.code == "AI_PERMISSION"


@pytest.mark.parametrize("flag", ["", "0", "false", "off", " 0 ", "maybe"])
@pytest.mark.parametrize("body", [BODY, SEARCH])
@pytest.mark.parametrize("status,message", [(401, "no"), (403, "no"), (400, "API key not valid.")])
def test_rejected_studio_key_never_reaches_vertex(net, monkeypatch, flag, body, status, message):
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", flag)
    net.reply = lambda r: httpx.Response(status, json={"error": {"message": message}})
    run(lambda c: ai._call_gemini_resilient(c, body, total_budget=5))
    assert net.hosts and set(net.hosts) == {"generativelanguage.googleapis.com"}


@pytest.mark.parametrize("body", [BODY, SEARCH])
def test_cached_vertex_gateway_is_ignored(net, body):
    ai.router.gateway = ai.grounding_router.gateway = GATEWAYS[1]
    assert run(lambda c: ai._call_gemini_resilient(c, body, total_budget=5))[1] == "studio"
    assert net.hosts == ["generativelanguage.googleapis.com"]


@pytest.mark.parametrize("make", [ai.Router, capabilities.SearchRouter])
def test_routers_filter_gateways_themselves(net, make):
    seen = []

    async def post(base, model, key, body):
        seen.append(base)
        return gemini_ok()
    router = make()
    router.gateway = GATEWAYS[1]
    asyncio.run(router.run(["k"], [GATEWAYS[1], GATEWAYS[0]], BODY, post, lambda m, b: b))
    assert seen == [STUDIO]
    for only in (GATEWAYS[1], ("vertex", "https://proxy.invalid"), ("studio", VERTEX)):
        with pytest.raises(ai.AIProviderError):
            asyncio.run(make().run(["k"], [only], BODY, post, lambda m, b: b))
    assert seen == [STUDIO]


HOSTILE = [
    VERTEX,
    "https://us-central1-aiplatform.googleapis.com/v1",
    "https://aiplatform.us.rep.googleapis.com/v1",
    "https://aiplatform.mtls.googleapis.com/v1",
    "https://123.us-central1-456.prediction.vertexai.goog/v1",
    "HTTPS://AIPLATFORM.GoogleAPIs.COM./v1",
    "https://aiplatform.googleapis.com:443/v1",
    "https://generativelanguage.googleapis.com@aiplatform.googleapis.com/v1",
    "https://aiplatform%2egoogleapis.com/v1",
    "https://aiplatform\u3002googleapis.com/v1",
    "https:\\\\aiplatform.googleapis.com/v1",
    "//api.openai.com/v1",
    "https://proxy.invalid/v1/projects/p/locations/global/publishers/google",
    "https://proxy.invalid/v1/%70ublishers/google",
    "https://api.openai.com/v1/chat/completions",
    "https://eu.api.openai.com/v1",
    "https://x.openai.azure.com/openai",
    "https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1",
    *(s.default_url for s in providers.PROVIDERS.values() if s.paid),
]


@pytest.mark.parametrize("url", HOSTILE)
def test_custom_base_urls_to_paid_hosts(net, monkeypatch, url):
    refused(lambda c: ai._post_gemini_generate(c, url, "gemini-helium", "k", BODY))
    asyncio.run(ai.router.discover(url, "k"))
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-groq")
    monkeypatch.setenv("GEMINI_BASE_URL", url)
    monkeypatch.setenv("GROQ_BASE_URL", url)
    assert providers.configured_chain() == []
    assert not providers.supports("gemini", "search")
    assert not providers.provider_readiness_summary()["gemini"]["authorized"]
    refused(lambda c: ai._call_llm_json("s", "u"))
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("AI_FALLBACK_PROVIDERS", "groq")
    assert providers.configured_chain() == []
    refused(lambda c: ai._call_gemini_resilient(c, BODY))
    refused(lambda c: providers.ADAPTERS["groq"].complete_json(c, "s", "u"))
    assert net.hosts == []


def test_model_name_cannot_smuggle_vertex_path(net):
    refused(lambda c: ai._post_gemini_generate(c, STUDIO, "../../v1/publishers/google/models/x", "k", BODY))
    assert net.hosts == []


def test_unlisted_custom_gateway_still_works(net, monkeypatch):
    monkeypatch.setenv("GEMINI_BASE_URL", "https://gateway.example.invalid/v1beta")
    net.reply = lambda r: gemini_ok()
    assert asyncio.run(ai._call_llm_json("s", "u")) == {"ok": True}
    assert net.hosts == ["gateway.example.invalid"]


def test_redirect_is_not_followed(net, monkeypatch):
    net.redirects = True
    net.reply = lambda r: httpx.Response(307, headers={"Location": VERTEX + "/models/x:generateContent"})
    assert run(lambda c: ai._post_gemini_generate(c, STUDIO, "m", "k", BODY)).status_code == 307
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-groq")
    run(lambda c: providers.ADAPTERS["groq"].complete_json(c, "s", "u"))
    assert net.hosts == ["generativelanguage.googleapis.com", "api.groq.com"]


def test_policy_is_rechecked_at_send_time(net, monkeypatch):
    from contextlib import asynccontextmanager
    from portal import reliability

    class Gate:
        @asynccontextmanager
        async def slot(self, timeout=30.0):
            monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "0")
            yield
    monkeypatch.setattr(reliability, "provider_gate", lambda name: Gate())
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "1")
    refused(lambda c: ai._post_gemini_generate(c, VERTEX, "m", "k", BODY))
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-claude")
    refused(lambda c: providers.ADAPTERS["claude"].complete_json(c, "s", "u"))
    assert net.hosts == []


@pytest.mark.parametrize("name", PAID)
def test_paid_providers_blocked_everywhere(net, monkeypatch, name):
    spec = providers.PROVIDERS[name]
    monkeypatch.setenv(spec.single_envs[0], "synthetic-paid")
    monkeypatch.setenv(spec.url_env, "https://harmless.invalid/v1")
    monkeypatch.setenv("AI_PROVIDER", f" {name.upper()} ")
    monkeypatch.setenv("AI_FALLBACK_PROVIDERS", name)
    assert providers.configured_chain() == []
    refused(lambda c: providers.ProviderAdapter.complete_json(providers.ADAPTERS[name], c, "s", "u"))
    refused(lambda c: ai._metered_provider_call(name, lambda: c.post("https://harmless.invalid")))
    # A stale status that still names the paid provider cannot get through.
    stale = {"configured": True, "provider": name, "providerChain": [name]}
    monkeypatch.setattr(ai, "get_ai_provider_status", lambda: stale)
    with pytest.raises(ai.AIProviderError):
        asyncio.run(ai._call_llm_json("s", "u"))
    monkeypatch.setattr(ai, "_search_providers", lambda status: ["openai"])
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-openai")
    assert asyncio.run(ai._grounded("topic", 10)) == ([], "")
    assert net.hosts == []


def test_openai_transports_and_unknown_names(net):
    refused(lambda c: ai._post_openai_chat(c, "https://harmless.invalid", "m", "k", "s", "u"))
    refused(lambda c: ai._call_openai_resilient(c, "s", "u", "m"))
    for name in ("vertex", "unknown", ""):
        refused(lambda c: deny(name))
    assert net.hosts == []


async def deny(name):
    providers.require_authorized(name)


def free_body(**extra):
    return {"model": A, "messages": [], "provider": {
        "max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}}, **extra}


def test_free_openrouter_shape_is_enforced(net):
    url = free.CHAT_URL
    assert providers.route_allowed("openrouter", url, free_body=free_body())
    for bad in (free_body(model="openai/gpt-5"), free_body(models=["openai/gpt-5"]),
                free_body(plugins=[{"id": "web"}]), free_body(provider={}),
                free_body(provider={"max_price": {"prompt": 1, "completion": 0, "request": 0, "image": 0}}),
                free_body(provider={"max_price": {"prompt": 0}})):
        assert not providers.route_allowed("openrouter", url, free_body=bad)
    assert not providers.route_allowed("openrouter", "https://api.openai.com/v1", free_body=free_body())
    assert not providers.route_allowed("groq", url, free_body=free_body())


def test_free_openrouter_serves_after_real_gemini_rejection(net, monkeypatch):
    up = Upstream()
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-or")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-openai")
    net.reply = lambda r: up(r) if r.url.host == "openrouter.ai" else httpx.Response(401, json={"error": {}})
    assert asyncio.run(ai._call_llm_json("TECHNICAL CORRECTNESS CHECK", "{}")) == {"ok": True}
    assert up.used == [A] and set(net.hosts) == {"generativelanguage.googleapis.com", "openrouter.ai"}
    monkeypatch.setenv("GEMINI_BASE_URL", VERTEX)
    net.hosts.clear()
    assert asyncio.run(ai._call_llm_json("TECHNICAL CORRECTNESS CHECK", "{}")) == {"ok": True}
    assert set(net.hosts) == {"openrouter.ai"}


def test_unset_flag_does_not_authorize_vertex(net, monkeypatch):
    monkeypatch.delenv("SRIT_ALLOW_PAID_PROVIDERS")
    ai.router.gateway = GATEWAYS[1]
    assert run(lambda c: ai._call_gemini_resilient(c, BODY, total_budget=5))[1] == "studio"
    refused(lambda c: ai._post_gemini_generate(c, VERTEX, "m", "k", BODY))
    assert net.hosts == ["generativelanguage.googleapis.com"]


@pytest.mark.parametrize("flag", ["1", "true"])
def test_authorized_use_keeps_vertex(net, monkeypatch, flag):
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", flag)
    net.reply = lambda r: gemini_ok() if r.url.host == "aiplatform.googleapis.com" else httpx.Response(
        403, json={"error": {"message": "no"}})
    assert run(lambda c: ai._call_gemini_resilient(c, BODY, total_budget=5))[1] == "vertex"
    assert net.hosts == ["generativelanguage.googleapis.com", "aiplatform.googleapis.com"]


@pytest.mark.parametrize("name", PAID)
def test_opt_in_keeps_paid_adapters(net, monkeypatch, name):
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "1")
    monkeypatch.setenv(providers.PROVIDERS[name].single_envs[0], "synthetic-paid")
    monkeypatch.setenv("AI_PROVIDER", name)
    assert providers.configured_chain() == [name]
    assert asyncio.run(ai._call_llm_json("s", "u")) == {"ok": True}
    assert net.hosts == [httpx.URL(providers.PROVIDERS[name].default_url).host]
