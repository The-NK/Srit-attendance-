import asyncio, io, time
from unittest.mock import AsyncMock
import pytest, httpx
from reportlab.pdfgen.canvas import Canvas
from portal.gemini_router import Router, MODELS
from portal.pdf_engine import checkpoints as cp


def response(code, headers=None):
    return httpx.Response(
        code,
        json={"error": {"status": "TEST_STATUS", "message": "test detail"}},
        headers=headers,
    )


async def run(router, post, body=None):
    return await router.run(
        ["secret"], [("studio", "test")], body or {}, post, lambda m, b: b
    )


@pytest.mark.parametrize(
    "status,seconds", [(403, 3600), (429, 87), (503, 60), (400, 60), (None, 60)]
)
def test_fallback(status, seconds, caplog):
    router = Router()
    post = AsyncMock(
        side_effect=[
            (
                response(status, {"Retry-After": "87"})
                if status
                else httpx.ReadTimeout("timeout")
            ),
            response(200),
        ]
    )
    assert asyncio.run(run(router, post))[2] == MODELS[1]
    assert post.await_count == 2
    assert router.health[MODELS[0]].cooldown_until - time.monotonic() == pytest.approx(
        seconds, abs=1
    )
    if status:
        assert "test detail" in caplog.text and "TEST_STATUS" in caplog.text


def test_sanitize_once():
    body = {
        "generationConfig": {"top_k": 3, "temperature": 9, "top_p": 2},
        "cachedContent": "x",
        "contents": [{"role": "user"}, {"role": "model"}],
    }
    post = AsyncMock(side_effect=[response(400), response(400), response(200)])
    asyncio.run(run(Router(), post, body))
    assert post.await_args_list[1].args[-1] == {
        "generationConfig": {},
        "contents": [{"role": "user"}],
    }
    assert [call.args[1] for call in post.await_args_list] == [
        MODELS[0],
        MODELS[0],
        MODELS[1],
    ]


def test_probe():
    async def check():
        router = Router()
        for delay in (60, 120, 300, 300):
            h = router.health[MODELS[0]]
            h.cooldown_until = 0
            router.recent_failures.clear()
            await run(router, AsyncMock(side_effect=[response(503), response(200)]))
            assert h.cooldown_until - time.monotonic() == pytest.approx(delay, abs=1)
        h.cooldown_until = 0
        router.recent_failures.clear()

        async def ok(*args):
            await asyncio.sleep(0)
            return response(200)

        results = await asyncio.gather(run(router, ok), run(router, ok))
        assert [r[2] for r in results] == list(MODELS[:2])
        assert router.health[MODELS[0]].consecutive_failures == 0

    asyncio.run(check())


def test_cap_and_discovery(monkeypatch):
    post = AsyncMock(return_value=response(503))
    asyncio.run(run(Router(), post))
    # Each supported model is tried at most once during an outage.
    assert post.await_count == len(MODELS)
    get = AsyncMock(
        return_value=httpx.Response(
            200,
            json={
                "models": [
                    {"name": "models/" + m, "supportedGenerationMethods": [method]}
                    for m, method in [
                        (MODELS[0], "embedContent"),
                        (MODELS[2], "generateContent"),
                        ("other-preview", "generateContent"),
                    ]
                ]
            },
        )
    )
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    router = Router()
    for _ in range(2):
        asyncio.run(router.discover("base", "secret"))
    assert router.allowed == {MODELS[2]} and get.await_count == 1


def test_crash_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("PORTAL_DB_PATH", str(tmp_path / "portal.db"))
    llm = AsyncMock(return_value={"paragraphs": ["content"]})
    calls = []

    @cp.diagram
    def figure(canvas):
        calls.append("figure")
        canvas.line(0, 0, 30, 30)

    def render(d, plan, template):
        buf = io.BytesIO()
        c = Canvas(buf)
        figure(c)
        c.save()
        calls.append("pdf")
        if calls.count("pdf") == 1:
            raise RuntimeError("crash")
        return buf.getvalue()

    async def job(topic="a", force=False):
        with cp.scope("job", topic, force):
            await asyncio.gather(cp.stage("plan", llm), cp.stage("plan", llm))
            plan = await cp.stage("sections[0]", llm)
            return cp.render(render, {"style": "modern"}, plan, {})

    with pytest.raises(RuntimeError):
        asyncio.run(job())
    first = asyncio.run(job())
    assert first.startswith(b"%PDF") and asyncio.run(job()) == first
    assert calls == ["figure", "pdf", "pdf"] and llm.await_count == 2
    asyncio.run(job(force=True))
    asyncio.run(job("b"))
    assert llm.await_count == 6


def test_portal_resume_between_styles(client, monkeypatch):
    from tests.test_pdf_contracts import _create_and_fill, _mock_ai_provider
    from portal import routes_assignments as routes
    from portal.pdf_engine import planner

    llm = AsyncMock(side_effect=_mock_ai_provider)
    monkeypatch.setattr(planner, "provider_call", llm)
    did = _create_and_fill(
        client,
        "caseStudy",
        contentSource="ai",
        topicInput="TRIGNOMETRY",
        notes="Assume 50 m horizontal distance, 28.87 m rise and 1.50 m instrument height.",
        totalPages=9,
    )
    url = f"/api/tools/assignments/drafts/{did}/render-pdf"
    payload = {"jobId": "resume-test", "action": "generate", "style": "modern"}
    original = routes.render_pdf_bytes
    calls = []

    def interrupted(data, plan, template):
        calls.append((data["style"], cp.digest(plan)))
        if len(calls) == 2:
            raise RuntimeError("simulated render interruption")
        return original(data, plan, template=template)

    monkeypatch.setattr(routes, "render_pdf_bytes", interrupted)
    failed = client.post(url, json=payload)
    assert failed.status_code >= 400 and len(calls) == 2
    before = llm.await_count
    assert before > 0
    resumed = client.post(url, json=payload)
    assert resumed.status_code == 200, resumed.text[:250]
    assert len(resumed.json()["variants"]) == 3
    # A first-time density polish may run after the three renders finish.
    assert all(
        call not in llm.await_args_list[:before]
        for call in llm.await_args_list[before:]
    )
    assert calls[2] == calls[1]
    assert calls.count(calls[0]) == 1


def test_deadline(monkeypatch):
    from portal import ai_provider

    async def stall(*args):
        await asyncio.sleep(10)

    monkeypatch.setattr(ai_provider, "_generate_json", stall)
    with pytest.raises(ai_provider.AIProviderError) as error:
        asyncio.run(ai_provider._call_llm_json("system", "user", timeout=0.01))
    assert error.value.code == "AI_TIMEOUT"


def test_retired_lite_excluded_and_replacement_used(monkeypatch):
    router = Router()
    assert "gemini-2.5-flash-lite" not in router.allowed
    router.allowed &= {"gemini-helium", "gemini-3.5-flash-lite"}
    post = AsyncMock(side_effect=[response(404), response(200)])
    assert asyncio.run(run(router, post))[2] == "gemini-3.5-flash-lite"
    assert "gemini-helium" not in router.allowed


def test_retry_window_uses_first_eligible_model(monkeypatch):
    router = Router()
    monkeypatch.setattr("portal.gemini_router.time.monotonic", lambda: 100)
    for h in router.health.values():
        h.cooldown_until = 3700
    router.health["gemini-helium"].cooldown_until = 143
    assert "43 seconds" in router.availability_message()
    router.allowed.clear()
    assert "administrator" in router.availability_message()
