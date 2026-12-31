"""Unit tests for the extensible 8-provider adapter registry, budget guards, and paid-provider gating."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import patch

import httpx
import pytest

from portal import ai_provider, model_tiers, providers
from portal.reliability import unsafe_detail


def test_all_eight_providers_registered_and_discover_numbered_keys():
    assert set(providers.PROVIDERS) == {
        "gemini", "openai", "claude", "grok", "groq", "deepseek", "mistral", "openrouter"
    }
    env = {
        "GEMINI_API_KEY": "AIzaSyntheticGem00001",
        "GEMINI_API_KEY_10": "AIzaSyntheticGem00010",
        "GEMINI_API_KEY_2": "AIzaSyntheticGem00002",
        "GEMINI_API_KEY_3": "AIzaSyntheticGem00002",  # duplicate skipped
        "ANTHROPIC_API_KEY": "sk-ant-SyntheticClaude001",
        "CLAUDE_API_KEY_2": "sk-ant-SyntheticClaude002",
        "XAI_API_KEY": "xai-SyntheticGrok000001",
        "GROK_API_KEYS": "xai-SyntheticGrok000002, xai-SyntheticGrok000001",
        "GROQ_API_KEY": "gsk_SyntheticGroq0000001",
        "DEEPSEEK_API_KEY": "sk-SyntheticDeepSeek0001",
        "MISTRAL_API_KEY": "SyntheticMistralKey00001",
        "OPENROUTER_API_KEY": "sk-or-v1-SyntheticOR0001",
    }
    gem = providers.discover_keys("gemini", environ=env)
    assert [label for label, _ in gem] == ["GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_10"]
    assert len(providers.discover_keys("claude", environ=env)) == 2
    assert len(providers.discover_keys("grok", environ=env)) == 2
    assert len(providers.discover_keys("groq", environ=env)) == 1
    assert len(providers.discover_keys("deepseek", environ=env)) == 1
    assert len(providers.discover_keys("mistral", environ=env)) == 1
    assert len(providers.discover_keys("openrouter", environ=env)) == 1
    for var in env:
        assert ai_provider.is_provider_key_variable(var)


def test_unsafe_detail_redacts_all_new_provider_key_prefixes():
    for sample in (
        "leaked sk-ant-api03-abcdefghijklmno",
        "leaked xai-1234567890abcdef",
        "leaked gsk_1234567890abcdef",
        "leaked sk-or-v1-1234567890abcdef",
        "leaked AIzaSySynthetic123456789",
    ):
        assert unsafe_detail(sample), f"failed to detect secret in {sample}"


def test_paid_provider_gating_blocks_silent_charges(monkeypatch):
    env = {
        "GEMINI_API_KEY": "AIzaSyntheticGem00001",
        "GROQ_API_KEY": "gsk_SyntheticGroq0000001",
        "ANTHROPIC_API_KEY": "sk-ant-SyntheticClaude001",
        "XAI_API_KEY": "xai-SyntheticGrok000001",
        "DEEPSEEK_API_KEY": "sk-SyntheticDeepSeek0001",
        "MISTRAL_API_KEY": "SyntheticMistralKey00001",
        "OPENROUTER_API_KEY": "sk-or-v1-SyntheticOR0001",
    }
    # Without SRIT_ALLOW_PAID_PROVIDERS=1, only free-tier providers enter automatic chain.
    assert providers.configured_chain(environ=env) == ["gemini", "groq"]

    # Free OpenRouter model (:free) is authorized without paid opt-in.
    env_free_or = {**env, "OPENROUTER_MODEL": "meta-llama/llama-3.3-70b-instruct:free"}
    assert providers.configured_chain(environ=env_free_or) == ["gemini", "groq", "openrouter"]

    # Opting into paid providers authorizes all configured adapters.
    env_paid = {**env, "SRIT_ALLOW_PAID_PROVIDERS": "1"}
    assert providers.configured_chain(environ=env_paid) == [
        "gemini", "groq", "claude", "grok", "deepseek", "mistral", "openrouter"
    ]

    # Explicit SRIT_ALLOW_PAID_PROVIDERS=0 blocks legacy OpenAI auto-fallback too.
    env_no_paid = {
        "GEMINI_API_KEY": "AIzaSyntheticGem00001",
        "OPENAI_API_KEY": "sk-SyntheticOpenAI0001",
        "SRIT_ALLOW_PAID_PROVIDERS": "0",
    }
    assert providers.configured_chain(environ=env_no_paid) == ["gemini"]


def test_owner_readiness_summary_never_exposes_key_values():
    env = {"CLAUDE_API_KEY": "sk-ant-SuperSecretValue999999", "GROQ_API_KEY_1": "gsk_SuperSecretGroq999999"}
    public = providers.provider_readiness_summary(include_var_names=False, environ=env)
    owner = providers.provider_readiness_summary(include_var_names=True, environ=env)
    dumped = json.dumps({"public": public, "owner": owner})
    assert "SuperSecret" not in dumped
    assert "keyVarNames" not in public["claude"]
    assert owner["claude"]["keyVarNames"] == ["CLAUDE_API_KEY"]
    assert owner["groq"]["keyVarNames"] == ["GROQ_API_KEY_1"]


def test_anthropic_and_openai_compatible_adapters_end_to_end(monkeypatch):
    providers.BUDGET.reset()
    seen_requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append((str(request.url), dict(request.headers), json.loads(request.content.decode())))
        if "anthropic.com" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "stop_reason": "end_turn",
                    "content": [{"type": "text", "text": '{"adapter":"claude","ok":true}'}],
                    "usage": {"input_tokens": 12, "output_tokens": 8},
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": '{"adapter":"oai","ok":true}'}}],
                "usage": {"total_tokens": 15},
            },
        )

    async def _run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-MockClaude00001")
            claude = providers.ADAPTERS["claude"]
            resp, model, _ = await claude.complete_json(client, "sys", "usr")
            assert resp is not None and resp.status_code == 200
            assert json.loads(claude.extract_text(resp.json())) == {"adapter": "claude", "ok": True}
            assert model == "claude-sonnet-4-5"

            for name, env_var, val in (
                ("grok", "XAI_API_KEY", "xai-MockGrok00001"),
                ("groq", "GROQ_API_KEY", "gsk_MockGroq00001"),
                ("deepseek", "DEEPSEEK_API_KEY", "sk-MockDeepSeek0001"),
                ("mistral", "MISTRAL_API_KEY", "MockMistral00001"),
                ("openrouter", "OPENROUTER_API_KEY", "sk-or-v1-MockOR0001"),
            ):
                monkeypatch.setenv(env_var, val)
                adapter = providers.ADAPTERS[name]
                resp, _m, _k = await adapter.complete_json(client, "sys", "usr")
                assert resp is not None and resp.status_code == 200
                assert json.loads(adapter.extract_text(resp.json())) == {"adapter": "oai", "ok": True}

    asyncio.run(_run())
    assert len(seen_requests) == 6
    assert seen_requests[0][1]["anthropic-version"] == "2023-06-01"
    assert seen_requests[0][1]["x-api-key"] == "sk-ant-MockClaude00001"
    assert providers.BUDGET.calls == 6
    assert providers.BUDGET.tokens == 20 + 5 * 15


def test_budget_cap_blocks_upstream_call(monkeypatch):
    providers.BUDGET.reset()
    monkeypatch.setenv("SRIT_MAX_PROVIDER_CALLS", "1")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_MockGroqBudget01")
    providers.BUDGET.record(10)

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200))) as client:
            with pytest.raises(ai_provider.AIProviderError) as exc:
                await providers.ADAPTERS["groq"].complete_json(client, "sys", "usr")
            assert exc.value.code == "AI_BUDGET_EXCEEDED"

    asyncio.run(_run())
    providers.BUDGET.reset()


def test_model_tier_selection_respects_strict_capable_mode(monkeypatch):
    spec = providers.PROVIDERS["claude"]
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "0")
    assert providers.select_model(spec, want_tier=model_tiers.LIGHT) == "claude-haiku-4-5"
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")
    assert providers.select_model(spec, want_tier=model_tiers.LIGHT) == "claude-sonnet-4-5"


def test_key_rotation_on_429_succeeds_with_second_key(monkeypatch):
    providers.BUDGET.reset()
    monkeypatch.setenv("GROQ_API_KEY_1", "gsk_MockRateLimited1")
    monkeypatch.setenv("GROQ_API_KEY_2", "gsk_MockHealthyKey02")
    adapter = providers.ADAPTERS["groq"]
    adapter.clear_cooldowns()
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers["Authorization"]
        calls.append(auth)
        if "RateLimited" in auth:
            return httpx.Response(429, headers={"Retry-After": "120"}, json={"error": {"message": "rate limit"}})
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": '{"ok":true}'}}]})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            resp, _m, used_key = await adapter.complete_json(client, "sys", "usr", retry_rounds=1)
            assert resp is not None and resp.status_code == 200
            assert "HealthyKey02" in used_key

    asyncio.run(_run())
    assert len(calls) == 2
    adapter.clear_cooldowns()
