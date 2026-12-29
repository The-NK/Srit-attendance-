import asyncio
import json

import httpx
import pytest

from portal import ai_provider as ai, llm_providers as llm, reliability
from portal.pdf_engine import planner


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setattr(llm, "_cache_file", lambda: tmp_path / "found.json")
    for name in ("OPENAI_BASE_URL", "GEMINI_BASE_URL", "AI_CUSTOM_PROVIDERS"):
        monkeypatch.delenv(name, raising=False)
    llm.reset()
    reliability._gates.clear()
    ai._grounded_source_cache.clear()
    yield
    llm.reset()
    reliability._gates.clear()


@pytest.fixture
def upstream(monkeypatch):
    """Route every provider request to a handler and record what was sent."""
    state = {"seen": [], "handler": lambda req, body: answer(req)}
    real = httpx.AsyncClient

    def handle(req):
        body = json.loads(req.content) if req.content else {}
        state["seen"].append((req, body))
        return state["handler"](req, body)

    monkeypatch.setattr(ai.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handle), **kw))
    return state


def answer(req, text='{"ok": true}', finish="stop"):
    if req.method == "GET":
        return httpx.Response(404)
    if req.url.path.endswith("/messages"):
        return httpx.Response(200, json={"stop_reason": "end_turn", "content": [{"type": "text", "text": text}]})
    return httpx.Response(200, json={"choices": [{"finish_reason": finish, "message": {"content": text}}]})


def call():
    return asyncio.run(ai._call_llm_json("system", "question", timeout=10))


def posts(upstream):
    return [(r, b) for r, b in upstream["seen"] if r.method == "POST"]


@pytest.mark.parametrize("spec", llm.SPECS, ids=lambda s: s.name)
def test_each_builtin_provider(spec, monkeypatch, upstream):
    monkeypatch.setenv(f"{spec.env[-1]}_API_KEY", "synthetic-secret-value")
    status = ai.get_ai_provider_status()
    assert status["configured"] and status["provider"] == spec.name
    assert status["providerKeyCounts"] == {spec.name: 1}
    assert "synthetic-secret-value" not in json.dumps(status)
    assert call() == {"ok": True}
    req, body = posts(upstream)[0]
    assert str(req.url).startswith(spec.base + "/") and body["model"] == spec.fallback
    if spec.name == "anthropic":
        assert req.headers["x-api-key"] == "synthetic-secret-value" and body["system"].startswith("system")
    else:
        assert req.headers["authorization"] == "Bearer synthetic-secret-value"


def test_multiple_keys_and_selection(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "one")
    monkeypatch.setenv("GROQ_API_KEYS", "two,one")
    monkeypatch.setenv("GROQ_API_KEY_3", "three")
    monkeypatch.setenv("CLAUDE_API_KEY", "four")
    monkeypatch.setenv("GEMINI_API_KEY", "five")
    assert ai.get_ai_provider_status()["providers"] == ["gemini", "anthropic", "groq"]
    assert ai.get_ai_provider_status()["providerKeyCounts"]["groq"] == 3
    monkeypatch.setenv("AI_PROVIDER", "groq,claude,gemini")
    assert ai.get_ai_provider_status()["providers"] == ["groq", "anthropic", "gemini"]
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    assert ai.get_ai_provider_status()["providers"] == ["gemini"]
    assert ai.is_provider_key_variable("groq_api_key_3")


def test_generic_and_misfiled_keys(monkeypatch):
    monkeypatch.setenv("AI_API_KEYS", "gsk_synthetic1,sk-or-synthetic2,AIzaSynthetic3,sk-proj-synthetic4,sk-ambiguous")
    monkeypatch.setenv("GEMINI_API_KEY", "xai-synthetic5")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-ant-synthetic6")
    assert ai._get_gemini_api_keys() == ["AIzaSynthetic3"]
    assert ai._get_openai_api_keys() == ["sk-proj-synthetic4"]
    assert {p.name for p in llm.discover()} == {"groq", "openrouter", "xai", "anthropic"}
    assert [k for _, k in llm.pending()] == ["sk-ambiguous"]


def test_custom_providers(monkeypatch, upstream):
    env = {"GENAI_KEY": "k1", "GENAI_BASE_URL": "https://ai.example.org/v1/",
           "MY_LLM_API_KEY": "k2", "MY_LLM_BASE_URL": "http://localhost:11434/v1",
           "ACME_KEY": "k3", "ACME_BASE_URL": "https://acme.example.org/v1",
           "STRIPE_KEY": "k4", "STRIPE_BASE_URL": "https://pay.example.org/openai/v1",
           "CUSTOM_AI_API_KEY": "k5", "CUSTOM_AI_BASE_URL": "http://insecure.example.org/v1"}
    assert [p.name for p in llm.discover(env)] == ["acme", "genai", "my_llm"]
    other = {"ACME_KEY": "k", "ACME_BASE_URL": "https://acme.example.org/api"}
    assert not llm.discover(other)
    assert [p.name for p in llm.discover({**other, "AI_CUSTOM_PROVIDERS": "acme"})] == ["acme"]
    assert [p.name for p in llm.discover({"AI_API_KEY": "k", "AI_BASE_URL": "https://x.example.org/v1"})] == ["ai"]
    monkeypatch.setenv("AP_KEY", "k1")
    monkeypatch.setenv("AP_BASE_URL", "https://ai.example.org/v1/chat/completions")
    assert ai.is_provider_key_variable("AP_KEY")
    upstream["handler"] = lambda req, body: (httpx.Response(200, json={"data": [{"id": "text-embedding-3"}, {"id": "house-1"}]})
                                             if req.method == "GET" else answer(req))
    assert call() == {"ok": True}
    req, body = posts(upstream)[0]
    assert str(req.url) == "https://ai.example.org/v1/chat/completions" and body["model"] == "house-1"


def test_ap_key_stays_with_its_own_service():
    env = {"AP_KEY": "sk-synthetic-private"}
    assert not llm.pending(env)
    assert [p.base for p in llm.discover(env)] == ["https://inference-dashboard.ailivinglabs.ap.gov.in/v1"]
    ids = ["Qwen/Qwen3-ASR-1.7B", "Qwen3-VL-Embedding-2B", "Qwen4-35B-A3B", "google/gemma-4-31B-it", "sarvam-30b"]
    assert llm.choose(llm.BY_NAME["ap"], ids) == ["Qwen4-35B-A3B", "google/gemma-4-31B-it", "sarvam-30b"]


def test_model_choice_prefers_newest_full_model():
    ids = ["grok-2-1212", "grok-3-mini", "grok-4.5", "grok-4", "grok-imagine-image"]
    assert llm.choose(llm.BY_NAME["xai"], ids) == ["grok-4.5", "grok-4", "grok-2-1212"]
    ids = ["nvidia/nemotron-3.5-bolt-e4b", "z-ai/glm-5.3", "moonshotai/kimi-k3.1-pro"]
    assert llm.choose(llm.BY_NAME["nvidia"], ids) == ["moonshotai/kimi-k3.1-pro", "z-ai/glm-5.3"]


def test_openrouter_without_credit(monkeypatch, upstream):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-synthetic")
    upstream["handler"] = lambda req, body: httpx.Response(402) if body["model"] == "openrouter/auto" else answer(req)
    assert call() == {"ok": True}
    assert posts(upstream)[-1][1]["model"] == "openrouter/free"


def test_failover_across_providers(monkeypatch, upstream):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticFailover")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-synthetic")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-ds")

    async def slow(*a, **k):
        raise asyncio.TimeoutError()

    monkeypatch.setattr(ai, "_call_gemini_resilient", slow)
    upstream["handler"] = lambda req, body: httpx.Response(401) if req.url.host == "api.openai.com" else answer(req)
    assert call() == {"ok": True}
    assert [r.url.host for r, _ in posts(upstream)] == ["api.openai.com", "api.deepseek.com"]


def test_rejected_options_and_bad_keys(monkeypatch, upstream):
    monkeypatch.setenv("MISTRAL_API_KEYS", "bad,good")
    monkeypatch.setenv("MISTRAL_MODEL", "m")
    llm._turn = 0

    def handler(req, body):
        if req.headers["authorization"] == "Bearer bad":
            return httpx.Response(401)
        if "response_format" in body:
            return httpx.Response(400, json={"error": "response_format unsupported"})
        return answer(req, '<think>hm</think>```json\n{"ok": 1}\n```')

    upstream["handler"] = handler
    assert call() == {"ok": 1}
    assert "temperature" in posts(upstream)[-1][1]


def test_truncated_output_is_rejected(monkeypatch, upstream):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    upstream["handler"] = lambda req, body: answer(req, finish="length")
    with pytest.raises(ai.AIProviderError) as err:
        call()
    assert err.value.code == "AI_INVALID_SCHEMA" and len(posts(upstream)) == 2


def test_web_search_never_leaks_foreign_keys(monkeypatch, upstream):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_synthetic")
    assert asyncio.run(ai.call_llm_grounded_sources("topic one")) == ([], "")
    monkeypatch.setenv("OPENAI_API_KEY", "third-party")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://other.example.org/v1/chat/completions")
    assert asyncio.run(ai.call_llm_grounded_sources("topic two")) == ([], "")
    assert upstream["seen"] == []


def test_planner_retries_backup_when_gemini_is_out(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticPlanner")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_synthetic")
    monkeypatch.setattr(ai.router, "wait_seconds", lambda keys=None: 9999.0)
    results = [ai.AIProviderError("busy", "AI_HIGH_DEMAND", 503), {"ok": True}]

    async def fake(*a, **k):
        r = results.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    async def no_sleep(_):
        pass

    monkeypatch.setattr(planner, "_call_llm_json", fake)
    monkeypatch.setattr(planner.asyncio, "sleep", no_sleep)
    assert asyncio.run(planner._provider_call("x", {})) == {"ok": True}


def test_unknown_keys_are_detected(monkeypatch, upstream, tmp_path):
    deepseek, mistral = "sk-" + "a" * 32, "M" * 32
    monkeypatch.setenv("AI_API_KEYS", f"{deepseek}\n{mistral} {'Z' * 30}")
    assert ai.get_ai_provider_status()["providers"] == [llm.PENDING]
    owners = {"api.deepseek.com": deepseek, "api.mistral.ai": mistral}

    def handler(req, body):
        if req.headers.get("authorization") != f"Bearer {owners.get(req.url.host)}":
            return httpx.Response(401)
        return httpx.Response(200, json={"data": []}) if req.method == "GET" else answer(req)

    upstream["handler"] = handler
    assert call() == {"ok": True}
    assert ai.get_ai_provider_status()["providers"] == ["deepseek", "mistral"]
    saved = (tmp_path / "found.json").read_text()
    assert deepseek not in saved and "deepseek" in saved
    llm.reset()
    assert [p.name for p in llm.discover()] == ["deepseek", "mistral"]


def test_inline_entries_and_other_names():
    stray = "gsk_" + "s" * 30
    env = {"API_KEYS": "deepseek:k1,k2|https://gw.example.org/v1|house,k3@https://gw.example.org/v1,sk_live_abc",
           "MY_KEY": stray, "MAPS_API_KEY": "AIza" + "m" * 30, "CHAT_API_KEY": "cohere:k4"}
    found = {p.name: p for p in llm.discover(env)}
    assert set(found) == {"deepseek", "groq", "cohere", "custom_gw_example_org"}
    custom = found["custom_gw_example_org"]
    assert [k for _, k in custom.keys] == ["k2", "k3"] and custom.models == ("house",)
    assert not llm.pending(env)


def test_detection_can_be_skipped(monkeypatch):
    assert [p.name for p in llm.discover({"AI_API_KEY": "k", "AI_PROVIDER": "mistral"})] == ["mistral"]
    assert not llm.pending({"AI_API_KEY": "k", "AI_AUTO_DETECT": "0"})
    monkeypatch.setenv("GEMINI_API_KEY", "sk-" + "b" * 32)
    assert ai._get_gemini_api_keys() == [] and len(llm.pending()) == 1


def test_unrecognised_key(monkeypatch, upstream):
    monkeypatch.setenv("AI_API_KEY", "sk-" + "c" * 32)
    upstream["handler"] = lambda req, body: httpx.Response(401)
    with pytest.raises(ai.AIProviderError) as err:
        call()
    assert err.value.code == "AI_KEY_MISSING"