import asyncio, logging, time

import httpx
import pytest

from portal.gemini_router import MODELS, Router, fingerprint


def quota(seconds):
    return httpx.Response(
        429,
        json={"error": {
            "status": "RESOURCE_EXHAUSTED",
            "message": "quota exceeded",
            "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": f"{seconds}s"}],
        }},
    )


def forbidden():
    return httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED", "message": "denied"}})


def ok():
    return httpx.Response(200, json={"candidates": []})


def scripted(outcomes):
    calls = []

    async def post(base, model, key, payload):
        calls.append((model, key))
        outcome = outcomes.get((model, key), outcomes.get(key, ok))
        return outcome()

    return post, calls


def run(router, keys, post):
    return asyncio.run(router.run(keys, [("studio", "base")], {}, post, lambda m, b: b))


def test_daily_quota_on_one_key_fails_over_without_cooling_the_model():
    router = Router()
    keys = ["key-exhausted", "key-spare"]
    post, calls = scripted({"key-exhausted": lambda: quota(8000)})
    response, _gw, model, key = run(router, keys, post)
    assert response.status_code == 200 and model == MODELS[0] and key == "key-spare"
    assert calls == [(MODELS[0], "key-exhausted"), (MODELS[0], "key-spare")]
    assert router.health[MODELS[0]].healthy and router.health[MODELS[0]].cooldown_until == 0
    left = router.key_cooldown[(MODELS[0], fingerprint("key-exhausted"))] - time.monotonic()
    assert left == pytest.approx(8000, abs=2)

    calls.clear()
    run(router, keys, post)
    # The exhausted key is skipped instead of being retried on every request.
    assert calls == [(MODELS[0], "key-spare")]


def test_model_cools_only_when_every_key_is_exhausted():
    router = Router()
    keys = ["key-a", "key-b"]
    post, calls = scripted({
        (MODELS[0], "key-a"): lambda: quota(300),
        (MODELS[0], "key-b"): lambda: quota(120),
    })
    response, _gw, model, _key = run(router, keys, post)
    assert response.status_code == 200 and model == MODELS[1]
    assert calls[:2] == [(MODELS[0], "key-a"), (MODELS[0], "key-b")]
    h = router.health[MODELS[0]]
    assert not h.healthy and h.rate_limited
    # The model returns when the first of its keys recovers.
    assert h.cooldown_until - time.monotonic() == pytest.approx(120.5, abs=2)


def test_exhausted_key_is_skipped_only_for_that_model():
    router = Router()
    keys = ["key-a", "key-b"]
    post, calls = scripted({(MODELS[0], "key-a"): lambda: quota(5000)})
    run(router, keys, post)
    router.health[MODELS[0]].cooldown_until = time.monotonic() + 60
    calls.clear()
    response, _gw, model, key = run(router, ["key-a"], post)
    assert response.status_code == 200 and model == MODELS[1] and key == "key-a"


def test_unusable_key_is_skipped_and_logs_hold_only_fingerprints(caplog):
    caplog.set_level(logging.WARNING)
    router = Router()
    keys = ["key-disabled-project", "key-working"]
    post, calls = scripted({"key-disabled-project": forbidden})
    response, _gw, model, key = run(router, keys, post)
    assert response.status_code == 200 and key == "key-working" and model == MODELS[0]
    left = router.key_cooldown[(MODELS[0], fingerprint("key-disabled-project"))] - time.monotonic()
    assert left == pytest.approx(3600, abs=2)
    # Logs name keys by a process-local alias; raw fingerprints are no longer allowed there.
    assert fingerprint("key-disabled-project") not in caplog.text and "paused for" in caplog.text
    assert "key-disabled-project" not in caplog.text and "key-working" not in caplog.text


def test_single_key_keeps_model_cooldown():
    router = Router()
    post, calls = scripted({(MODELS[0], "only"): lambda: quota(87)})
    response, _gw, model, _key = run(router, ["only"], post)
    assert model == MODELS[1] and calls[0] == (MODELS[0], "only")
    assert router.health[MODELS[0]].cooldown_until - time.monotonic() == pytest.approx(87.5, abs=1)
