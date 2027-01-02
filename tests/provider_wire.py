"""Scripted offline transports and a virtual clock for provider tests. Nothing here reaches a network."""
import asyncio
import json
import os
import selectors
import time

import httpx

from portal import ai_provider as ai, capabilities, model_tiers, openrouter_free as free, providers, reliability

REAL_CLIENT = httpx.AsyncClient
REVIEW = "TECHNICAL CORRECTNESS CHECK"
GOOD = {"ok": 1}


def reset(monkeypatch, paid="0"):
    for name in list(os.environ):
        if providers.is_known_key_variable(name) or name.startswith(("OPENROUTER_", "SRIT_MAX_", "SRIT_ATTEMPT")) \
                or name.endswith("_BASE_URL") or name in (
                "AI_PROVIDER", "AI_FALLBACK_PROVIDERS", "SRIT_MODEL_TIERS", "SRIT_GEMINI_KEY_PROJECTS",
                "SRIT_GROUNDED_SEARCH"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", paid)
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")
    monkeypatch.setattr(ai, "router", ai.Router())
    monkeypatch.setattr(ai, "grounding_router", capabilities.SearchRouter(ai.router))
    monkeypatch.setattr(free, "ROUTER", free.FreeRouter())
    monkeypatch.setattr(ai, "_key_rr_counter", 0)
    monkeypatch.setattr(ai, "_key_cooldown_until", {})
    monkeypatch.setattr(ai, "_grounded_source_cache", {})
    monkeypatch.setattr(reliability, "_gates", {})
    for name, adapter in providers.ADAPTERS.items():
        monkeypatch.setitem(providers.ADAPTERS, name, type(adapter)(adapter.spec))


def gemini(text='{"ok": 1}', finish="STOP"):
    return httpx.Response(200, json={"candidates": [{"finishReason": finish,
                                                     "content": {"parts": [{"text": text}]}}]})


def chat(text='{"ok": 1}', finish="stop"):
    return httpx.Response(200, json={"choices": [{"finish_reason": finish, "message": {"content": text}}]})


def claude(text='{"ok": 1}', finish="end_turn"):
    return httpx.Response(200, json={"stop_reason": finish, "content": [{"type": "text", "text": text}]})


def err(code, message="synthetic failure", headers=None, details=None):
    body = {"code": code, "status": "SYNTHETIC", "message": message}
    if details:
        body["details"] = details
    return httpx.Response(code, json={"error": body}, headers=headers)


class Wire:
    """Answers each inference request with the next scripted reply; the last one repeats."""

    def __init__(self, monkeypatch, *replies, upstream=None):
        self.replies, self.upstream, self.calls = list(replies), upstream, []
        monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: REAL_CLIENT(
            transport=httpx.MockTransport(self), **kw))

    async def __call__(self, request):
        if self.upstream is not None and request.url.host == "openrouter.ai" and request.method == "GET":
            return await self.upstream(request)
        body = json.loads(request.content or b"{}")
        model = body.get("model") or request.url.path.rsplit("/", 1)[-1].split(":")[0]
        key = request.headers.get("x-goog-api-key") or request.headers.get("x-api-key") \
            or request.headers.get("authorization", "").removeprefix("Bearer ")
        self.calls.append(dict(host=request.url.host, model=model, key=key, body=body, at=time.monotonic()))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, BaseException):
            raise reply
        if callable(reply):
            reply = reply(self.calls[-1])
            if asyncio.iscoroutine(reply):
                reply = await reply
        return reply


async def scoped(prompt=REVIEW, timeout=60.0):
    with model_tiers.scope(prompt):
        return await ai._call_llm_json(prompt, "{}", timeout=timeout)


def call(prompt=REVIEW, timeout=60.0):
    return asyncio.run(scoped(prompt, timeout))


def outcome(prompt=REVIEW, timeout=60.0):
    try:
        return call(prompt, timeout)
    except ai.AIProviderError as exc:
        return exc.code


class _Selector(selectors.SelectSelector):
    def __init__(self, loop):
        super().__init__()
        self.loop = loop

    def select(self, timeout=None):
        ready = super().select(0)
        if not ready and timeout:
            self.loop.now += timeout
        return ready


class VirtualLoop(asyncio.SelectorEventLoop):
    """An event loop whose clock jumps to the next timer whenever it would otherwise wait."""

    def __init__(self):
        self.now = 1000.0
        super().__init__(_Selector(self))
        self._clock_resolution = 1e-9

    def time(self):
        return self.now


def virtual(monkeypatch, make):
    """Run a coroutine on virtual time. Returns (result or exception, elapsed virtual seconds)."""
    loop = VirtualLoop()
    asyncio.set_event_loop(loop)
    monkeypatch.setattr(time, "monotonic", loop.time)
    try:
        try:
            result = loop.run_until_complete(make())
        except (ai.AIProviderError, TimeoutError, asyncio.CancelledError) as exc:
            result = exc
        return result, loop.now - 1000.0
    finally:
        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        loop.close()
        asyncio.set_event_loop(None)
