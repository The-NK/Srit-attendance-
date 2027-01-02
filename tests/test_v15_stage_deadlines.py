"""Per-stage deadlines, health-aware model choice and bounded source screening, on a virtual clock."""

import asyncio
import json
import time

import httpx
import pytest

from portal import ai_provider as ai, gemini_router as gr, job_metrics, model_health as mh, model_tiers
from portal import openrouter_free as free, stage_budget
from portal.pdf_engine import academic_plan, planner, research_expansion as rx, review_speed
from tests import test_v15_research_expansion as research
from tests.provider_wire import VirtualLoop
from tests.test_v15_openrouter_free import REAL_CLIENT, err as or_err, up  # noqa: F401
from tests.test_v15_quota_routing import CAPABLE, GATEWAYS, KEYS, err, generated, isolated  # noqa: F401

SCREEN = "SOURCE RELEVANCE SCREEN"
HELIUM, FLASH, PREVIEW = "gemini-helium", "gemini-3.8-flash", "gemini-3-flash-preview"
STAGES = sorted({(s, t) for s, t, _ in model_tiers._STAGES} | {("other", model_tiers.CAPABLE)})
# Slowest ordinary successful calls seen in live runs, in seconds.
OBSERVED = {"planning": 60, "review": 25.1, "entailment-check": 26.7, "technical-check": 11.4,
            "source-screen": 9.5, "writing": 7.5, "analysis-check": 6.2, "outline": 4.9, "repair": 3.6,
            "coherence-check": 1.8, "substance-review": 1.6, "analysis-repair": 1.6, "research-plan": 0.6}


@pytest.fixture(autouse=True)
def strict(monkeypatch, isolated):  # noqa: F811
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")


@pytest.fixture
def fast(monkeypatch):
    """Run every asyncio.run in the test on one virtual clock, at the production deadlines.

    A shrunken real clock left the third Gemini model about 0.2 s and the free fallback about the
    same, because fixed margins such as the 0.25 s hand-over were never scaled. A short stall of a
    loaded machine then changed the route. Here time moves only while the loop is waiting.
    """
    loop = VirtualLoop()
    asyncio.set_event_loop(loop)
    monkeypatch.setattr(time, "monotonic", loop.time)

    def run(coro, **_):
        try:
            return loop.run_until_complete(coro)
        finally:
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
    monkeypatch.setattr(asyncio, "run", run)
    yield loop
    loop.close()
    asyncio.set_event_loop(None)


async def wait(seconds):
    await asyncio.sleep(mh.scaled(seconds))


def scoped(prompt, make):
    async def go():
        with model_tiers.scope(prompt):
            return await make()
    return asyncio.run(go())


def serve(router, script, prompt=SCREEN):
    """script(model) -> seconds to wait, then a response (or None to hang)."""
    calls = []

    async def post(base, model, key, body):
        calls.append(model)
        seconds, reply = script(model)
        await wait(seconds)
        return reply or generated()
    began = time.monotonic()
    result = scoped(prompt, lambda: router.run(KEYS[:1], GATEWAYS, {}, post, lambda m, b: b))
    return result, calls, (time.monotonic() - began) / mh.SCALE


# ---------------------------------------------------------------- deadlines

@pytest.mark.parametrize("stage,tier", STAGES)
def test_every_stage_leaves_time_for_a_fallback(stage, tier):
    light = tier == model_tiers.LIGHT
    attempt, call, reserve = stage_budget.deadlines(stage, light)
    assert 0 < reserve <= attempt < call <= (60 if light else 120)
    assert call - mh.attempt(stage, call, True, light) >= reserve
    share = mh.primary_share(stage, call, light)
    first = mh.attempt(stage, share, True, light)
    assert first is not None and share - first >= reserve - 1e-9
    assert mh.attempt(stage, call, False, light) is None


@pytest.mark.parametrize("stage,seconds", OBSERVED.items())
def test_ordinary_calls_fit(stage, seconds):
    light = stage == "research-plan"
    call = stage_budget.deadlines(stage, light)[1]
    assert mh.attempt(stage, call, True, light) > seconds
    assert mh.attempt(stage, mh.primary_share(stage, call, light), True, light) > seconds


def test_deadlines_follow_the_stage_budget(monkeypatch):
    before = stage_budget.deadlines("writing")
    monkeypatch.setitem(stage_budget.BUDGET, "writing", (8, 30, True))
    after = stage_budget.deadlines("writing")
    assert after[0] < before[0] and after[1] < before[1]


def test_unscoped_requests_keep_their_limits():
    assert model_tiers.budget() == (25.0, 60.0)


def test_proven_model_is_cut_off(fast):
    router = gr.Router()
    serve(router, lambda m: (1, None))
    assert HELIUM in router.served
    result, calls, took = serve(router, lambda m: (500 if m == HELIUM else 1, None))
    assert result[2] == FLASH and calls == [HELIUM, FLASH] and 18 <= took < 45


def test_only_candidate_may_use_the_rest(fast):
    router = gr.Router()
    router.allowed = {HELIUM, "gemini-3.5-flash-lite"}
    result, calls, _ = serve(router, lambda m: (35, None))
    assert result[2] == HELIUM and calls == [HELIUM]


def test_last_candidate_gets_the_remainder(fast):
    router = gr.Router()
    router.allowed = {HELIUM, FLASH}
    result, _, _ = serve(router, lambda m: (500 if m == HELIUM else 30, None))
    assert result[2] == FLASH


def test_whole_call_is_bounded_and_never_downgrades(fast):
    router = gr.Router()
    router.allowed = {HELIUM, FLASH, "gemini-3.5-flash-lite"}
    calls = []

    def hang(model):
        calls.append(model)
        return 500, None
    began = time.monotonic()
    with pytest.raises(asyncio.TimeoutError):
        serve(router, hang)
    assert (time.monotonic() - began) / mh.SCALE < 90 and calls == [HELIUM, FLASH]


# ---------------------------------------------------------------- health

def test_one_timeout_demotes_and_recovery_is_gradual():
    tracker = mh.Tracker()
    tracker.timeout("a")
    now = time.monotonic()
    peers = ["a", "b"]
    assert tracker.levels(peers, now)["a"] == mh.POOR
    assert tracker.levels(peers, now + mh.HALF_LIFE)["a"] == mh.WARMING
    assert tracker.levels(peers, now + mh.HALF_LIFE * 2.1)["a"] == mh.HEALTHY
    tracker.success("a", "review", 1)
    assert 0 < tracker.penalty("a") < mh.TIMEOUT_COST


def test_failures_demote_and_recovering_models_are_retried():
    tracker = mh.Tracker()
    tracker.failure("a")
    tracker.failure("a")
    assert tracker.levels(["a", "b"])["a"] == mh.POOR
    tracker.success("a", "review", 1)
    seen = [tracker.levels(["a", "b"], advance=True)["a"] for _ in range(mh.PROBE_EVERY)]
    assert seen[0] == mh.WARMING and seen[-1] < mh.HEALTHY


def test_slow_models_yield_to_faster_peers():
    tracker = mh.Tracker()
    for _ in range(3):
        tracker.success("slow", "review", 20)
        tracker.success("mid", "review", 9)
        tracker.success("quick", "review", 5)
    assert tracker.levels(["slow", "mid", "quick"]) == {"slow": mh.WARMING, "mid": mh.SLOWER, "quick": mh.HEALTHY}
    assert tracker.levels(["slow", "quick"], time.monotonic() + mh.MEMORY + 1)["slow"] == mh.HEALTHY
    small = mh.Tracker()
    for _ in range(3):
        small.success("a", "repair", 1.5)
        small.success("b", "repair", 0.5)
    assert set(small.levels(["a", "b"]).values()) == {mh.HEALTHY}


def test_router_prefers_healthy_models_of_the_same_class():
    router = gr.Router()
    router.tracker.timeout(HELIUM)
    assert serve(router, lambda m: (0, None))[1] == [FLASH]
    router.allowed = {HELIUM, "gemini-3.5-flash-lite"}
    assert serve(router, lambda m: (0, None))[1] == [HELIUM]


def test_openrouter_prefers_the_healthier_model(up):  # noqa: F811
    from tests import test_v15_openrouter_free as o
    free.ROUTER.tracker.timeout(o.A)
    assert o.call() == {"ok": True} and up.used == [o.B]


# ---------------------------------------------------------------- live replay

def wire(monkeypatch, script, upstream=None):
    calls = []
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gemini")

    async def handler(request):
        if upstream is not None and request.url.host == "openrouter.ai":
            return await upstream(request)
        model = request.url.path.rsplit("/", 1)[1].split(":")[0]
        calls.append(model)
        seconds, reply = script(model)
        await wait(seconds)
        return reply or generated()
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(handler)))
    return calls


@pytest.mark.parametrize("with_fallback", [True, False])
def test_replay_of_the_stalled_screening(up, fast, monkeypatch, with_fallback):  # noqa: F811
    if not with_fallback:
        monkeypatch.delenv("OPENROUTER_API_KEY")
    up.replies["*"] = or_err(429)
    ai.router.allowed = {HELIUM, FLASH, PREVIEW, "gemini-3.5-flash-lite"}
    stalled = []

    def script(model):
        if not stalled:
            stalled.append(model)
            return 4.7, None
        return (2.5 if model == PREVIEW else 500), None
    calls = wire(monkeypatch, script, up)

    async def job():
        metrics = job_metrics.start()
        assert await planner.provider_call(SCREEN, {}) == {"ok": 1}
        began = time.monotonic()
        assert await planner.provider_call(SCREEN, {"n": 2}) == {"ok": 1}
        took = (time.monotonic() - began) / mh.SCALE
        assert await planner.provider_call(SCREEN, {"n": 3}) == {"ok": 1}
        return took, metrics.snapshot()
    took, snap = asyncio.run(job())
    assert calls == [HELIUM, HELIUM, FLASH, PREVIEW, PREVIEW]
    assert took < 50  # The live call took about 75 s.
    assert snap["stages"]["source-screen"]["calls"]["byStatus"]["timeout"] == 2
    assert ai.router.tracker.snapshot()[HELIUM]["timeouts"] == 1


def test_exhausted_screening_is_an_outage(fast, monkeypatch):
    calls = wire(monkeypatch, lambda m: (500, None))
    began = time.monotonic()
    with pytest.raises(ValueError) as caught:
        asyncio.run(academic_plan.credibility_check([dict(citation=1, title="T")], "Topic", planner.provider_call))
    assert review_speed.outage(caught.value) and caught.value.provider_code == "AI_TIMEOUT"
    assert (time.monotonic() - began) / mh.SCALE < stage_budget.SCREEN_REQUEST + 15
    assert set(calls) <= set(CAPABLE)


def test_retries_stop_at_the_window(fast, monkeypatch):
    wire(monkeypatch, lambda m: (0, err(503)))
    monkeypatch.setattr(stage_budget, "SCREEN_REQUEST", 15)
    with pytest.raises(ValueError) as caught:
        asyncio.run(planner.provider_call(SCREEN, {}))
    assert review_speed.outage(caught.value)


def test_spent_window_sends_nothing(monkeypatch):
    calls = wire(monkeypatch, lambda m: (0, None))

    async def go():
        mh._window.get().ends = time.monotonic() - 1
        await ai._call_llm_json(SCREEN, "{}")
    with pytest.raises(ai.AIProviderError) as caught:
        scoped(SCREEN, go)
    assert caught.value.code == "AI_TIMEOUT" and not calls


# ---------------------------------------------------------------- research expansion

def test_stalled_screen_stops_expansion(fast):
    async def call(prompt, payload):
        if prompt == rx.SCREEN_PROMPT:
            await wait(1500)
        return await research.model(prompt, payload)
    began = time.monotonic()
    with pytest.raises(ValueError) as caught:
        research.expand(call)
    assert review_speed.outage(caught.value) and caught.value.provider_code == "AI_TIMEOUT"
    assert time.monotonic() - began < 500  # Well before the stalled screen would answer.


def test_raw_timeout_is_an_outage():
    async def call(prompt, payload):
        raise asyncio.TimeoutError()
    contract = {"researchLedger": [research.entry("a")]}
    with pytest.raises(ValueError) as caught:
        asyncio.run(rx.adoption_issue({}, contract, research.D, call))
    assert review_speed.outage(caught.value)


def test_screening_rounds_share_one_window(fast, monkeypatch):
    screens = []

    async def gather(client, queries, topic, cited=()):
        key = "e" if screens else "a"
        return [rx._make(f"10.1234/{key}", research.TITLES[key], research.abstract(research.SUBJECTS[key]))]

    async def call(prompt, payload):
        if prompt == rx.PLAN_PROMPT:
            return dict(await research.model(prompt, payload), broaderQueries=["sanitation history"])
        if prompt == rx.SCREEN_PROMPT:
            screens.append(json.dumps(payload))
            await wait(113)
        return await research.model(prompt, payload)
    monkeypatch.setattr(rx, "gather_candidates", gather)
    with pytest.raises(ValueError) as caught:
        research.expand(call)
    assert review_speed.outage(caught.value) and len(screens) == 1
