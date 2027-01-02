"""Router health per key and per model across many synthetic keys, shared projects and exhausted capacity."""

import asyncio
import calendar
import logging
import time

import httpx
import pytest

from portal import gemini_router
from portal.ai_provider import provider_key_sources
from portal.gemini_router import (
    CREDENTIAL, DAILY_QUOTA, MODEL_UNAVAILABLE, MODELS, OVERLOAD, RATE_LIMIT,
    Router, failure_kind, fingerprint, seconds_until_quota_reset,
)


def quota(quota_id, retry="30s", project=None):
    details = [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota_id}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry},
    ]
    if project:
        details.append({"@type": "type.googleapis.com/google.rpc.ErrorInfo", "metadata": {"consumer": project}})
    return httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded", "details": details}})


def daily(project=None):
    return quota("GenerateRequestsPerDayPerProjectPerModel-FreeTier", project=project)


def per_minute(project=None):
    return quota("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "20s", project)


def status(code, message="error"):
    return httpx.Response(code, json={"error": {"status": "X", "message": message}})


def ok():
    return httpx.Response(200, json={"candidates": []})


def scripted(outcomes):
    calls = []

    async def post(base, model, key, payload):
        calls.append((model, key))
        await asyncio.sleep(0)
        outcome = outcomes.get((model, key), outcomes.get(key, outcomes.get(model, ok)))
        return outcome()

    return post, calls


def run(router, keys, post):
    return router.run(keys, [("studio", "base")], {}, post, lambda m, b: b)


def twenty_keys():
    env = {f"GEMINI_API_KEY_{i}": f"synthetic-capacity-key-{i:02d}" for i in range(1, 21)}
    env["GEMINI_API_KEY_21"] = env["GEMINI_API_KEY_3"]
    return [key for _, key in provider_key_sources("gemini", env)]


def test_failures_are_classified_by_cause():
    assert failure_kind(per_minute()) == RATE_LIMIT
    assert failure_kind(daily()) == DAILY_QUOTA
    assert failure_kind(status(429, "You exceeded your current quota for requests per day")) == DAILY_QUOTA
    assert failure_kind(status(401)) == CREDENTIAL
    assert failure_kind(status(403)) == CREDENTIAL
    assert failure_kind(status(400, "API key not valid. Please pass a valid API key.")) == CREDENTIAL
    assert failure_kind(status(404, "model not found")) == MODEL_UNAVAILABLE
    for code in (500, 502, 503, 504):
        assert failure_kind(status(code)) == OVERLOAD
    assert failure_kind(status(400, "Invalid JSON payload")) is None


def test_quota_reset_is_midnight_pacific_with_daylight_saving():
    winter = calendar.timegm((2026, 12, 28, 8, 0, 30))
    assert seconds_until_quota_reset(winter) == pytest.approx(86370)
    summer = calendar.timegm((2026, 7, 1, 6, 59, 0))
    assert seconds_until_quota_reset(summer) == pytest.approx(60)


def test_twenty_keys_with_a_duplicate_are_each_tried_once_per_day():
    keys = twenty_keys()
    assert len(keys) == 20
    router = Router()
    exhausted = keys[:3]
    post, calls = scripted({(MODELS[0], k): daily for k in exhausted})
    response, _gw, model, key = asyncio.run(run(router, keys, post))
    assert response.status_code == 200 and model == MODELS[0] and key == keys[3]
    for k in exhausted:
        left = router.key_ready_at(MODELS[0], k) - time.monotonic()
        assert left == pytest.approx(seconds_until_quota_reset(), abs=5)
    calls.clear()
    for _ in range(5):
        asyncio.run(run(router, keys, post))
    # Exhausted projects are not retried before the reset.
    assert not [c for c in calls if c[1] in exhausted and c[0] == MODELS[0]]


def test_key_switches_per_request_are_bounded():
    keys = twenty_keys()
    router = Router()
    post, calls = scripted({(MODELS[0], k): daily for k in keys})
    response, _gw, model, _key = asyncio.run(run(router, keys, post))
    assert response.status_code == 200 and model == MODELS[1]
    first_model_calls = [c for c in calls if c[0] == MODELS[0]]
    assert len(first_model_calls) == gemini_router.MAX_KEY_SWITCHES + 1


def test_invalid_credential_is_paused_for_every_model(caplog):
    caplog.set_level(logging.WARNING)
    router = Router()
    keys = ["synthetic-revoked-key", "synthetic-good-key"]
    post, calls = scripted({"synthetic-revoked-key": lambda: status(401)})
    asyncio.run(run(router, keys, post))
    router.health[MODELS[0]].cooldown_until = time.monotonic() + 60
    calls.clear()
    response, _gw, model, key = asyncio.run(run(router, keys, post))
    assert response.status_code == 200 and model == MODELS[1] and key == "synthetic-good-key"
    assert ("synthetic-revoked-key" not in {k for _, k in calls})
    assert "synthetic-revoked-key" not in caplog.text and fingerprint("synthetic-revoked-key") not in caplog.text and "paused for" in caplog.text
    assert router.capacity(keys)["pausedKeys"] == {CREDENTIAL: 1}


def test_unavailable_and_overloaded_models_fall_back_to_the_next_model():
    router = Router()
    post, calls = scripted({MODELS[0]: lambda: status(404), MODELS[1]: lambda: status(503)})
    response, _gw, model, _key = asyncio.run(run(router, ["synthetic-one"], post))
    assert response.status_code == 200 and model == MODELS[2]
    assert MODELS[0] not in router.allowed
    assert router.health[MODELS[1]].cooldown_until > time.monotonic()


def test_keys_known_to_share_a_project_share_its_daily_pause():
    router = Router()
    keys = ["synthetic-project-a-1", "synthetic-project-a-2", "synthetic-project-b"]
    post, _calls = scripted({(MODELS[0], keys[1]): lambda: per_minute("projects/synthetic-a")})
    asyncio.run(run(router, keys[1:], post))
    post, calls = scripted({(MODELS[0], keys[0]): lambda: daily("projects/synthetic-a")})
    response, _gw, _model, key = asyncio.run(run(router, keys, post))
    assert response.status_code == 200 and key == keys[2]
    # The second key of the exhausted project is paused without being called.
    assert (MODELS[0], keys[1]) not in calls
    assert router.key_ready_at(MODELS[0], keys[1]) - time.monotonic() == pytest.approx(seconds_until_quota_reset(), abs=5)
    assert router.key_ready_at(MODELS[0], keys[2]) <= time.monotonic()


def test_concurrent_requests_hit_each_exhausted_key_at_most_once():
    keys = twenty_keys()
    exhausted = set(keys[::2])
    router = Router()
    post, calls = scripted({(MODELS[0], k): daily for k in exhausted})

    async def wave():
        # The provider rotates the starting key for each request.
        return await asyncio.gather(*(run(router, keys[i:] + keys[:i], post) for i in range(12)))

    results = asyncio.run(wave())
    assert all(r[0].status_code == 200 and r[2] == MODELS[0] for r in results)
    hits = [k for m, k in calls if m == MODELS[0] and k in exhausted]
    assert len(hits) == len(set(hits))
    calls.clear()
    asyncio.run(wave())
    assert not [k for m, k in calls if k in exhausted]


def test_shared_provider_call_reports_exhausted_capacity_without_more_calls(monkeypatch):
    """Reports, presentations and the assistant share _call_llm_json and its router."""
    from portal import ai_provider as ai

    for i in range(1, 21):
        monkeypatch.setenv(f"GEMINI_API_KEY_{i}", f"synthetic-shared-key-{i:02d}")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    router = Router()
    router.allowed = {MODELS[0]}
    monkeypatch.setattr(ai, "router", router)
    calls = []

    async def post(client, base, model, key, body):
        calls.append(key)
        return daily()

    monkeypatch.setattr(ai, "_post_gemini_generate", post)
    for _ in range(5):
        with pytest.raises(ai.AIProviderError) as exc:
            asyncio.run(ai._call_llm_json("system", "request"))
    assert exc.value.code == "AI_RATE_LIMIT"
    assert "daily quota" in exc.value.message and "synthetic-shared-key" not in exc.value.message
    # Each of the 20 projects is asked once; later requests make no call.
    assert sorted(calls) == sorted(f"synthetic-shared-key-{i:02d}" for i in range(1, 21))
    status = ai.get_ai_provider_status()
    assert status["geminiKeyCount"] == 20
    assert status["geminiCapacity"]["readyKeys"] == 0 and status["geminiCapacity"]["pausedKeys"] == {DAILY_QUOTA: 20}


def test_all_capacity_exhausted_reports_the_reset_and_recovers(monkeypatch):
    keys = ["synthetic-a", "synthetic-b", "synthetic-c"]
    router = Router()
    router.allowed = set(MODELS[:2])
    post, calls = scripted({k: daily for k in keys})
    response, *_ = asyncio.run(run(router, keys, post))
    assert response.status_code == 429
    assert router.daily_exhausted(keys)
    wait = router.wait_seconds(keys)
    assert wait == pytest.approx(seconds_until_quota_reset(), abs=5)
    message = router.availability_message(keys)
    assert "daily quota" in message and "midnight Pacific" in message
    assert router.capacity(keys) == {"readyKeys": 0, "pausedKeys": {DAILY_QUOTA: 3}, "models": 2, "coolingModels": 2}

    calls.clear()
    response, *_ = asyncio.run(run(router, keys, post))
    # No live call is made while every project is exhausted.
    assert calls == []

    later = time.monotonic() + wait + 1
    monkeypatch.setattr(gemini_router.time, "monotonic", lambda: later)
    post, calls = scripted({})
    response, _gw, model, _key = asyncio.run(run(router, keys, post))
    assert response.status_code == 200 and model in MODELS[:2]
    assert not router.daily_exhausted(keys)
