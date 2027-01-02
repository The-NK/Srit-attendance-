"""Deadline boundaries on a virtual monotonic clock, through the real Gemini transport path."""
import asyncio
import time

import pytest

from portal import ai_provider as ai, gemini_router as gr, model_health as mh, model_tiers, reliability, stage_budget
from tests import provider_wire as w

FIRST, SECOND = gr.MODELS[:2]
ROUTES = sorted({(s, t) for s, t, _ in model_tiers._STAGES} | {(s, model_tiers.CAPABLE) for s in stage_budget.BUDGET}
                | {("other", model_tiers.CAPABLE), ("other", model_tiers.LIGHT)})
EDGE = 0.01


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    w.reset(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")


def peers(light, count=2):
    pool = [m for m in gr.MODELS if model_tiers.is_light(m) == light][:count]
    ai.router.allowed = set(pool)
    return pool


def timed(monkeypatch, delays):
    async def reply(c):
        await asyncio.sleep(delays.get(c["model"], 0))
        return w.gemini('{"model": "%s"}' % c["model"])
    return w.Wire(monkeypatch, reply)


async def routed(stage, tier, timeout=1000.0):
    token = model_tiers.current.set((stage, tier))
    try:
        return await ai._call_llm_json("prompt", "{}", timeout=timeout)
    finally:
        model_tiers.current.reset(token)


def test_screening_policy_matches_the_recorded_contract():
    assert stage_budget.deadlines("source-screen") == (20.0, 70.0, 10.0)
    assert (stage_budget.SCREEN_REQUEST, stage_budget.SCREEN_TOTAL) == (100, 120)


@pytest.mark.parametrize("stage,tier", ROUTES)
@pytest.mark.parametrize("offset", [-EDGE, EDGE])
def test_attempt_edge_for_every_stage(monkeypatch, stage, tier, offset):
    light = tier == model_tiers.LIGHT
    first, second = peers(light)
    limit = stage_budget.deadlines(stage, light)[0]
    timed(monkeypatch, {first: limit + offset, second: 1})
    result, took = w.virtual(monkeypatch, lambda: routed(stage, tier))
    assert result == {"model": first if offset < 0 else second}
    assert took == pytest.approx(limit + offset if offset < 0 else limit + 1)


@pytest.mark.parametrize("stage,tier", [("source-screen", "capable"), ("classification", "light"),
                                        ("other", "capable"), ("planning", "capable")])
@pytest.mark.parametrize("offset", [-EDGE, EDGE])
def test_sole_model_uses_only_the_remainder(monkeypatch, stage, tier, offset):
    light = tier == model_tiers.LIGHT
    (only,) = peers(light, 1)
    call = stage_budget.deadlines(stage, light)[1]
    wire = timed(monkeypatch, {only: call + offset})
    result, took = w.virtual(monkeypatch, lambda: routed(stage, tier))
    assert len(wire.calls) == 1
    if offset < 0:
        assert result == {"model": only} and took == pytest.approx(call + offset)
    else:
        assert result.code == "AI_TIMEOUT" and took == pytest.approx(call)


@pytest.mark.parametrize("stage,tier", ROUTES)
def test_split_boundary(stage, tier):
    light = tier == model_tiers.LIGHT
    limit, _, reserve = stage_budget.deadlines(stage, light)
    assert mh.attempt(stage, 2 * reserve - EDGE, True, light) is None
    assert mh.attempt(stage, 2 * reserve, True, light) == reserve
    assert mh.attempt(stage, 2 * reserve + EDGE, True, light) == pytest.approx(reserve + EDGE)
    assert mh.attempt(stage, limit + reserve + EDGE, True, light) == limit


@pytest.mark.parametrize("left,sends", [(EDGE, True), (0.0, False), (-EDGE, False)])
def test_window_edge(monkeypatch, left, sends):
    wire = timed(monkeypatch, {})

    async def go():
        with mh.Window(left).running():
            return await routed("source-screen", "capable")
    result, _ = w.virtual(monkeypatch, go)
    assert bool(wire.calls) is sends and (sends or result.code == "AI_TIMEOUT")


@pytest.mark.parametrize("delay,allowed", [(5 - EDGE, True), (5.0, True), (5 + EDGE, False)])
def test_retry_edge(monkeypatch, delay, allowed):
    async def go():
        with mh.Window(15).running():
            return mh.may_retry(delay)
    assert w.virtual(monkeypatch, go)[0] is allowed


def test_time_in_the_queue_is_charged(monkeypatch):
    peers(False, 1)
    timed(monkeypatch, {FIRST: 500})

    async def go():
        sem = ai._get_ai_semaphore()
        held = sem._value
        for _ in range(held):
            await sem.acquire()
        asyncio.get_running_loop().call_later(30, sem.release)
        return await routed("source-screen", "capable")
    result, took = w.virtual(monkeypatch, go)
    assert result.code == "AI_TIMEOUT" and took == pytest.approx(70)


def test_healthy_model_cannot_bypass_and_all_peers_down(monkeypatch):
    peers(False)
    delays = {}
    wire = timed(monkeypatch, delays)

    async def go():
        await routed("source-screen", "capable")
        delays.update({FIRST: 500, SECOND: 500})
        return await routed("source-screen", "capable")
    result, took = w.virtual(monkeypatch, go)
    assert result.code == "AI_TIMEOUT" and took == pytest.approx(70)
    assert [c["model"] for c in wire.calls] == [FIRST, FIRST, SECOND]
    assert reliability.provider_gate("gemini").active == 0


def test_work_left_behind_cannot_send(monkeypatch):
    wire = timed(monkeypatch, {})

    async def go():
        gate = asyncio.Event()

        async def late():
            await gate.wait()
            async with ai.httpx.AsyncClient() as client:
                return await ai._post_gemini_generate(client, ai.GEMINI_STUDIO_BASE, FIRST, "k", {})
        with mh.request(time.monotonic() + 60):
            task = asyncio.create_task(late())
        gate.set()
        return await task
    result, _ = w.virtual(monkeypatch, go)
    assert isinstance(result, TimeoutError) and not wire.calls


@pytest.mark.parametrize("cancel_first", [True, False])
def test_completion_concurrent_with_cancellation(monkeypatch, cancel_first):
    async def go():
        release = asyncio.Event()

        async def reply(c):
            await release.wait()
            return w.gemini()
        wire = w.Wire(monkeypatch, reply)
        task = asyncio.create_task(routed("review", "capable"))
        while not wire.calls:
            await asyncio.sleep(0)
        for step in ((task.cancel, release.set) if cancel_first else (release.set, task.cancel)):
            step()
        (result,) = await asyncio.gather(task, return_exceptions=True)
        return result, len(wire.calls), reliability.provider_gate("gemini").active, ai._get_ai_semaphore().locked()
    (result, sent, active, locked), _ = w.virtual(monkeypatch, go)
    assert isinstance(result, asyncio.CancelledError) and (sent, active, locked) == (1, 0, False)


# Recorded source-screen latencies from live9c, live9d and live9e.
@pytest.mark.parametrize("seconds", [26.79, 31.28])
def test_recorded_slow_successes(monkeypatch, seconds):
    peers(False)
    timed(monkeypatch, {FIRST: seconds, SECOND: 2.46})
    assert w.virtual(monkeypatch, lambda: routed("source-screen", "capable")) == (
        {"model": SECOND}, pytest.approx(22.46))


@pytest.mark.parametrize("seconds", [26.79, 31.28])
def test_recorded_slow_success_survives_without_a_peer(monkeypatch, seconds):
    peers(False, 1)
    timed(monkeypatch, {FIRST: seconds})
    assert w.virtual(monkeypatch, lambda: routed("source-screen", "capable"))[0] == {"model": FIRST}


def test_recorded_stall(monkeypatch):
    third = peers(False, 3)[2]
    timed(monkeypatch, {FIRST: 75.1, SECOND: 75.1, third: 2.46})
    assert w.virtual(monkeypatch, lambda: routed("source-screen", "capable")) == (
        {"model": third}, pytest.approx(20 + 14 + 2.46))
