"""Capability-aware routing, per-job call metrics and failure classes, all on a fake transport."""

import asyncio
import contextvars
import json
import os
import time

import httpx
import pytest

from portal import ai_provider as ai, capabilities as caps, gemini_router as gr, job_metrics, model_tiers, providers
from portal.gemini_router import MODELS, Router
from portal.pdf_engine import research, research_expansion as rx
from tests import test_v15_research_expansion as fixture

KEYS = [f"synthetic-quota-{i}" for i in range(6)]
BARE = "You exceeded your current quota, please check your plan and billing details."
SEARCH = {"tools": [{"google_search": {}}], "contents": []}
GATEWAYS = [("studio", "https://example.invalid")]
CAPABLE = [m for m in MODELS if not model_tiers.is_light(m)]


def err(code, message="error", details=None, headers=None):
    body = {"status": "X", "message": message}
    if details:
        body["details"] = details
    return httpx.Response(code, json={"error": body}, headers=headers)


def quota(quota_id, retry="20s", **extra):
    return err(429, "Quota exceeded", [{"violations": [dict(quotaId=quota_id, **extra)]}, {"retryDelay": retry}])


def found():
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Notes."}]},
        "groundingMetadata": {"groundingChunks": [{"web": {"uri": "https://example.org/a", "title": "A source"}}]}}]})


def generated():
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"ok": 1}'}]}}]})


def live_like(model, key):
    if model == "gemini-2.5-flash":
        return err(404, "This model models/gemini-2.5-flash is no longer available to new users.")
    return err(429, BARE)


class Transport:
    def __init__(self, search=lambda m, k: found(), generate=lambda m, k: generated()):
        self.search, self.generate = search, generate
        self.calls, self.active, self.peak = [], 0, 0

    async def __call__(self, request):
        body = json.loads(request.content)
        model = request.url.path.rsplit("/", 1)[1].split(":")[0]
        key = request.headers["x-goog-api-key"]
        search = bool(body.get("tools"))
        self.calls.append((search, model, key))
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await asyncio.sleep(0.005)
            return (self.search if search else self.generate)(model, key)
        finally:
            self.active -= 1

    def count(self, search=True):
        return sum(1 for s, _, _ in self.calls if s == search)


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    for name in list(os.environ):
        if providers.is_known_key_variable(name) or name in (
                "AI_PROVIDER", "AI_FALLBACK_PROVIDERS", "SRIT_GROUNDED_SEARCH", "SRIT_GEMINI_KEY_PROJECTS",
                "SRIT_REQUIRE_CAPABLE_MODELS", "SRIT_MAX_PROVIDER_CALLS", "SRIT_MODEL_TIERS", "GEMINI_BASE_URL"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "0")
    monkeypatch.setattr(ai, "router", Router())
    monkeypatch.setattr(ai, "grounding_router", caps.SearchRouter(ai.router))
    monkeypatch.setattr(ai, "_key_rr_counter", 0)
    ai._grounded_source_cache.clear()
    job_metrics.stop()
    yield
    job_metrics.stop()


@pytest.fixture
def wire(monkeypatch):
    real = httpx.AsyncClient

    def install(transport, keys=KEYS):
        monkeypatch.setenv("GEMINI_API_KEYS", ",".join(keys))
        monkeypatch.setattr(httpx, "AsyncClient",
                            lambda **kw: real(transport=httpx.MockTransport(transport), **kw))
        return transport
    return install


def later(monkeypatch, seconds):
    now = time.monotonic() + seconds
    monkeypatch.setattr(time, "monotonic", lambda: now)


def search(topic="Beam deflection"):
    return asyncio.run(ai.call_llm_grounded_sources(topic))


def direct(router, keys, outcome):
    calls = []

    async def post(base, model, key, body):
        calls.append((model, key))
        result = outcome(model, key)
        if isinstance(result, Exception):
            raise result
        return result
    return asyncio.run(router.run(list(keys), GATEWAYS, SEARCH, post, lambda m, b: b)), calls


# ---------------------------------------------------------------- search routing

def test_before_and_after_refused_search_calls(wire):
    # Before: the general router walked every model and up to five keys each.
    _, before = direct(Router(), KEYS, live_like)
    assert len(before) == 31
    assert sum(m != "gemini-2.5-flash" for m, _ in before) == 30

    transport = wire(Transport(search=live_like))
    assert search() == ([], "")
    assert transport.count() == 3
    for i in range(10):
        assert search(f"Topic {i}") == ([], "")
    assert transport.count() == 3


def test_concurrent_searches_share_one_refused_probe(wire):
    transport = wire(Transport(search=live_like))

    async def wave():
        return await asyncio.gather(*(ai.call_llm_grounded_sources(f"Topic {i}") for i in range(8)))
    assert all(r == ([], "") for r in asyncio.run(wave()))
    assert transport.count() == 3 and transport.peak == 1


def test_working_search_fans_out_after_one_probe(wire):
    transport = wire(Transport())
    assert search()[0] and transport.count() == 1
    transport.peak = 0

    async def wave():
        return await asyncio.gather(*(ai.call_llm_grounded_sources(f"Topic {i}") for i in range(4)))
    assert all(r[0] for r in asyncio.run(wave()))
    assert transport.count() == 5 and transport.peak > 1


def test_a_working_key_behind_refused_keys_is_found(wire):
    transport = wire(Transport(search=lambda m, k: found() if k == KEYS[2] else err(429, BARE)))
    assert search()[0]
    assert search("Another topic")[0]
    assert [k for _, _, k in transport.calls] == [KEYS[0], KEYS[1], KEYS[2], KEYS[2]]


def test_later_rounds_reach_unprobed_keys_and_blocks_expire(monkeypatch):
    router = caps.SearchRouter(Router())
    outcome = lambda m, k: found() if k == KEYS[4] else err(429, BARE)
    result, calls = direct(router, KEYS, outcome)
    assert result[0].status_code == 429 and len(calls) == 3
    assert direct(router, KEYS, outcome)[1] == []
    later(monkeypatch, 61)
    result, calls = direct(router, KEYS, outcome)
    assert result[0].status_code == 200 and [k for _, k in calls] == KEYS[3:5]

    single = caps.SearchRouter(Router())
    direct(single, KEYS[:1], lambda m, k: err(429, BARE))
    assert single.status(KEYS[:1])[0] == caps.EXHAUSTED
    later(monkeypatch, caps.REFUSAL_STEPS[0] + 1)
    assert direct(single, KEYS[:1], lambda m, k: found())[0][0].status_code == 200


def test_refusal_backoff_is_capped():
    router = caps.SearchRouter(Router())
    router.refusals[router.project(KEYS[0])] = 50
    direct(router, KEYS[:1], lambda m, k: err(429, BARE))
    # Adding and subtracting a clock reading can leave a rounding error.
    assert router.status(KEYS[:1])[1] <= caps.REFUSAL_STEPS[-1] + 1e-6


def test_proven_key_gets_only_a_short_model_pause():
    router = caps.SearchRouter(Router())
    direct(router, KEYS[:1], lambda m, k: found())
    result, calls = direct(router, KEYS[:1], lambda m, k: err(429, BARE) if m == MODELS[0] else found())
    assert result[2] == MODELS[1] and len(calls) == 2
    state, left = router.cache.lookup("gemini", caps.SEARCH, MODELS[0], router.project(KEYS[0]))
    assert state == caps.RATE_LIMITED and left <= 60


def test_scopes_follow_the_refusal():
    def blocked(response):
        router = caps.SearchRouter(Router())
        direct(router, KEYS[:1], lambda m, k: response if m == MODELS[0] else found())
        mine, other = router.project(KEYS[0]), router.project(KEYS[1])
        look = lambda m, p, cap=caps.SEARCH: (router.cache.lookup("gemini", cap, m, p) or (None,))[0]
        return look(MODELS[0], mine), look(MODELS[1], mine), look(MODELS[0], other), look(MODELS[0], mine, "generation")

    assert blocked(quota("GenerateRequestsPerMinutePerProjectPerModel")) == (caps.RATE_LIMITED, None, None, None)
    assert blocked(quota("GenerateRequestsPerDayPerProjectPerModel")) == (caps.EXHAUSTED, None, None, None)
    assert blocked(quota("SearchGroundingRequestsPerDayPerProject")) == (caps.EXHAUSTED, caps.EXHAUSTED, None, None)
    assert blocked(err(429, "Quota exceeded for metric: x/search_requests, limit: 0")) == (
        caps.UNSUPPORTED, caps.UNSUPPORTED, None, None)
    assert blocked(err(400, "Search grounding is not supported for this model.")) == (
        caps.UNSUPPORTED, None, caps.UNSUPPORTED, None)
    assert blocked(live_like("gemini-2.5-flash", "")) == (caps.UNSUPPORTED, None, caps.UNSUPPORTED, caps.UNSUPPORTED)


def test_keys_in_one_declared_project_are_probed_once(wire, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", KEYS[0])
    monkeypatch.setenv("GEMINI_API_KEY_2", KEYS[1])
    monkeypatch.setenv("SRIT_GEMINI_KEY_PROJECTS", "GEMINI_API_KEY=one,GEMINI_API_KEY_2=one")
    transport = wire(Transport(search=live_like), keys=[])
    search()
    assert transport.count() == 1


def test_search_refusal_leaves_generation_alone_and_generation_limits_reach_search(wire):
    transport = wire(Transport(search=live_like), keys=KEYS[:1])
    search()
    report = ai.preflight_capabilities()
    assert report["capabilities"]["generation"]["usable"] and not report["capabilities"]["search"]["usable"]
    assert report["capabilities"]["search"]["fallback"] == "academic-discovery"
    assert asyncio.run(ai._call_llm_json("s", "u")) == {"ok": 1} and transport.count(False) == 1

    gen = Router()
    gen.pause_key(MODELS[0], KEYS[0], quota("GenerateRequestsPerDayPerProjectPerModel"))
    gen.retire(MODELS[1])
    assert direct(caps.SearchRouter(gen), KEYS[:1], lambda m, k: found())[1] == [(MODELS[2], KEYS[0])]


def test_retired_model_seen_in_search_is_skipped_by_generation():
    gen = Router()
    direct(caps.SearchRouter(gen), KEYS[:1],
           lambda m, k: live_like("gemini-2.5-flash", k) if m == MODELS[0] else found())
    assert MODELS[0] not in gen.allowed
    gen = Router()
    direct(caps.SearchRouter(gen), KEYS[:1], lambda m, k: err(404) if m == MODELS[0] else found())
    assert MODELS[0] in gen.allowed


def test_transient_search_failures_are_bounded_and_open_the_breaker():
    router = caps.SearchRouter(Router())
    assert len(direct(router, KEYS, lambda m, k: err(503))[1]) == caps.MAX_TRANSIENT
    assert direct(router, KEYS, lambda m, k: found())[1] == []


def test_cancelled_probe_hands_over():
    router = caps.SearchRouter(Router())

    async def go():
        gate, n = asyncio.Event(), []

        async def post(base, model, key, body):
            n.append(1)
            if len(n) == 1:
                await gate.wait()
            return found()
        first = asyncio.create_task(router.run(KEYS, GATEWAYS, SEARCH, post, lambda m, b: b))
        second = asyncio.create_task(router.run(KEYS, GATEWAYS, SEARCH, post, lambda m, b: b))
        await asyncio.sleep(0.01)
        first.cancel()
        return await asyncio.wait_for(second, 2)
    assert asyncio.run(go())[0].status_code == 200


def test_preflight_makes_no_calls_and_adds_no_paid_fallback(wire, monkeypatch):
    assert ai.preflight_capabilities()["capabilities"]["generation"]["state"] == "unconfigured"
    transport = wire(Transport())
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-paid")
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-free")
    assert ai.preflight_capabilities()["capabilities"]["search"]["state"] == "unknown"
    assert ai._search_providers(ai.get_ai_provider_status()) == ["gemini"]
    monkeypatch.setenv("SRIT_GROUNDED_SEARCH", "0")
    assert ai.preflight_capabilities(("search",))["capabilities"]["search"]["state"] == "disabled"
    assert search() == ([], "") and transport.calls == []


# ---------------------------------------------------------------- generation

def generate(router, outcome, keys=KEYS[:1]):
    calls = []

    async def post(base, model, key, body):
        calls.append(model)
        result = outcome(model)
        if isinstance(result, Exception):
            raise result
        return result
    with model_tiers.scope("INDEPENDENT ACADEMIC REVIEW"):
        return asyncio.run(router.run(list(keys), GATEWAYS, {}, post, lambda m, b: b)), calls


def test_repeated_timeouts_defer_a_model_only_within_its_class(monkeypatch):
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")
    router = Router()
    generate(router, lambda m: generated())
    router.health[CAPABLE[1]] = gr.Health(last_success_at=time.monotonic())
    router.served.add(CAPABLE[1])
    router.timeouts[CAPABLE[0]] = [time.monotonic()]
    assert generate(router, lambda m: generated())[0][2] == CAPABLE[0]
    router.timeouts[CAPABLE[0]] = [time.monotonic()] * 2
    assert generate(router, lambda m: generated())[0][2] == CAPABLE[1]
    # With no same-class alternative the strained model still serves.
    router.allowed = {CAPABLE[0], "gemini-3.5-flash-lite"}
    router.health["gemini-3.5-flash-lite"] = gr.Health(last_success_at=time.monotonic())
    assert generate(router, lambda m: generated())[1] == [CAPABLE[0]]


def test_timeouts_are_remembered_and_long_retry_hints_parse():
    router = Router()
    generate(router, lambda m: httpx.ReadTimeout("slow") if m == CAPABLE[0] else generated())
    assert len(router.timeouts[CAPABLE[0]]) == 1
    assert gr.rate_limit_delay(err(429, "Please retry in 4h43m41.5s.")) == pytest.approx(17022.0)


def test_discovery_does_not_readmit_a_retired_model(monkeypatch):
    async def listing(self, *a, **k):
        return httpx.Response(200, json={"models": [
            {"name": m, "supportedGenerationMethods": ["generateContent"]} for m in MODELS]})
    monkeypatch.setattr(httpx.AsyncClient, "get", listing)
    router = Router()
    router.retire(MODELS[-1])
    asyncio.run(router.discover("https://example.invalid", "k"))
    assert router.allowed == set(MODELS[:-1])


# ---------------------------------------------------------------- academic fallback

def test_fallback_adds_reference_lookup_and_keeps_verification(wire, monkeypatch):
    good = "Beam deflection under distributed load depends on the flexural rigidity of the beam section. " * 2
    asked = []

    async def query(client, service, q):
        asked.append(service)
        if service != "crossref-reference":
            return []
        return [("Beam deflection handbook", "10.1234/book", good),
                ("Retracted: beam deflection", "10.1234/bad", good),
                ("Beam deflection notes", "not-a-doi", good),
                ("Medieval poetry", "10.1234/off", "A study of verse forms in courtly manuscripts. " * 4)]
    monkeypatch.setattr(research, "_query", query)
    wire(Transport(search=live_like), keys=KEYS[:1])
    assert asyncio.run(research.scholarly_sources("beam deflection")) == []
    assert "crossref-reference" not in asked
    search()
    rows = asyncio.run(research.scholarly_sources("beam deflection"))
    assert [r[1] for r in rows] == ["https://doi.org/10.1234/book"]


def test_expansion_fallback_keeps_screen_and_hierarchy(monkeypatch):
    filters = []

    def handler(request):
        filters.append(request.url.params.get("filter", ""))
        return fixture.handler(request)
    baseline = fixture.expand(transport=handler)
    assert not any("type:standard" in f for f in filters)
    monkeypatch.setattr(rx, "grounding_blocked", lambda: True)
    out = fixture.expand(transport=handler)
    assert any("type:standard" in f for f in filters)
    assert [e["url"] for e in out["entries"]] == [e["url"] for e in baseline["entries"]]
    assert all(e["metadataStatus"] == "verified" for e in out["entries"])


# ---------------------------------------------------------------- metrics

def test_metrics_are_noops_without_a_job():
    def run():
        with job_metrics.stage("review") as active:
            assert active is None
            assert job_metrics.record_call(200) is None
        assert job_metrics.current() is None
    contextvars.copy_context().run(run)


def test_metrics_count_physical_calls_by_stage_kind_and_status(wire):
    replies = iter([err(503), generated()])
    transport = wire(Transport(search=live_like, generate=lambda m, k: next(replies)))

    async def job():
        metrics = job_metrics.start()
        await ai.call_llm_grounded_sources("Secret topic title")
        await ai.call_llm_grounded_sources("Secret topic title")
        with job_metrics.stage("review"):
            with model_tiers.scope("INDEPENDENT ACADEMIC REVIEW private prompt"):
                await ai._call_llm_json("private prompt", "u")
        return metrics.snapshot()
    snap = asyncio.run(job())
    assert snap["calls"]["total"] == len(transport.calls) == 5
    assert snap["calls"]["byKind"] == {"search": 3, "generation": 2}
    assert snap["calls"]["byStatus"] == {"ok": 1, "rate_limited": 3, "server_error": 1}
    assert snap["stages"]["review"]["calls"]["total"] == 2 and snap["stages"]["review"]["runs"] == 2
    assert snap["stages"]["grounded-search"]["calls"]["total"] == 3
    assert snap["events"]["search_skipped"] == 1
    text = json.dumps(snap)
    assert not any(s in text for s in ("private", "Secret", *KEYS, gr.fingerprint(KEYS[0])))


def test_metrics_reach_child_tasks_adapters_and_timeouts(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-free")

    def handler(request):
        raise httpx.ReadTimeout("slow")

    async def job():
        metrics = job_metrics.start()
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with job_metrics.stage("writing"):
                await asyncio.create_task(providers.ADAPTERS["groq"].complete_json(client, "s", "u", retry_rounds=1))
        return metrics.snapshot()
    snap = asyncio.run(job())
    assert snap["stages"]["writing"]["calls"]["byStatus"] == {"timeout": 1}
    assert snap["calls"]["byProvider"] == {"groq": 1}


def test_stage_wall_time_merges_overlap_and_labels_are_sanitized():
    now = [0.0]
    metrics = job_metrics.JobMetrics(clock=lambda: now[0])
    metrics._enter("review")
    now[0] = 2
    metrics._enter("review")
    now[0] = 5
    metrics._leave("review")
    now[0] = 6
    metrics._leave("review")
    assert metrics.snapshot()["stages"]["review"]["wallSeconds"] == 6

    def run():
        m = job_metrics.start()
        for name in ("A Report Title", "AIzaSyExample", "deadbeef01", "sk-live"):
            with job_metrics.stage(name):
                job_metrics.record_call("free text", provider="someone")
        return m.snapshot()
    snap = contextvars.copy_context().run(run)
    assert list(snap["stages"]) == ["other"] and snap["calls"]["byStatus"] == {"error": 4}


# ---------------------------------------------------------------- failure classes

def chained(outer, inner, explicit=True):
    if explicit:
        outer.__cause__ = inner
    else:
        outer.__context__ = inner
    return outer


def wrapped(code):
    error = ValueError("failed")
    error.provider_failure, error.provider_code = True, code
    return chained(error, ai.AIProviderError("x", code), explicit=False)


@pytest.mark.parametrize("exc, expected", [
    (ai.AIProviderError("x", "AI_BUDGET_EXCEEDED", 429), "budget"),
    (ai.AIProviderError("x", "AI_RATE_LIMIT", 429), "quota"),
    (ai.AIProviderError("x", "AI_TIMEOUT", 504), "transport"),
    (ai.AIProviderError("x", "AI_INVALID_SCHEMA"), "invalid_response"),
    (ai.AIProviderError("x", "AI_KEY_MISSING", 503), "other"),
    (wrapped("AI_RATE_LIMIT"), "quota"),
    (chained(ValueError("review"), ai.AIProviderError("x", "AI_UNAVAILABLE")), "transport"),
    (chained(RuntimeError("outer"), chained(ValueError("mid"), httpx.ConnectError("down"), False)), "transport"),
    (asyncio.TimeoutError(), "transport"),
    (json.JSONDecodeError("bad", "", 0), "invalid_response"),
    (ValueError("unsupported claim"), "invalid_response"),
    (RuntimeError("bug"), "other"),
    (KeyError("k"), "other"),
    (None, "other"),
])
def test_failure_class(exc, expected):
    assert ai.failure_class(exc) == expected


def test_failure_class_sees_through_route_wrapper_and_cycles():
    from portal.reliability import FailureKind, ReliabilityError

    outer = ReliabilityError(FailureKind.RETRYABLE, "PROVIDER_UNAVAILABLE", "m", "a", 503)
    assert ai.failure_class(outer) == "transport"
    assert ai.failure_class(chained(outer, wrapped("AI_BUDGET_EXCEEDED"))) == "budget"
    a, b = RuntimeError(), RuntimeError()
    a.__context__, b.__context__ = b, a
    assert ai.failure_class(a) == "other"
