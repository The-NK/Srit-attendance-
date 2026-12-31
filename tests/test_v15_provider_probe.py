import asyncio
import time

import httpx

from portal.gemini_router import Health, Router


def test_concurrent_request_waits_for_recovery_probe():
    async def scenario():
        router = Router()
        model = "gemini-3.1-flash-lite"
        router.allowed = {model}
        router.health[model] = Health(healthy=False, probing=True, cooldown_until=time.monotonic() - 1)
        calls = []

        async def post(base, selected, key, payload):
            calls.append(selected)
            return httpx.Response(200, json={"ok": True})

        async def recover():
            await asyncio.sleep(0.05)
            router.health[model] = Health(last_success_at=time.monotonic())

        task = asyncio.create_task(recover())
        result = await router.run(
            ["test-key"], [("studio", "https://example.invalid")], {}, post, lambda m, b: b,
        )
        await task
        assert result[0].status_code == 200
        assert calls == [model]

    asyncio.run(scenario())


def test_failed_recovery_probe_does_not_trigger_another_request():
    async def scenario():
        router = Router()
        model = "gemini-3.1-flash-lite"
        router.allowed = {model}
        router.health[model] = Health(healthy=False, probing=True)
        calls = []

        async def post(base, selected, key, payload):
            calls.append(selected)
            return httpx.Response(200, json={"ok": True})

        async def fail():
            await asyncio.sleep(0.05)
            router.health[model] = Health(healthy=False, cooldown_until=time.monotonic() + 60)

        task = asyncio.create_task(fail())
        result = await router.run(
            ["test-key"], [("studio", "https://example.invalid")], {}, post, lambda m, b: b,
        )
        await task
        assert result[0] is None
        assert calls == []

    asyncio.run(scenario())
