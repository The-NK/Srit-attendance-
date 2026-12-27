import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest
from portal import ai_provider as ai


def reply(text, reason="STOP"):
    return httpx.Response(
        200,
        json={
            "candidates": [
                {"finishReason": reason, "content": {"parts": [{"text": text}]}}
            ]
        },
    )


def test_missing_commas_at_field_and_object_boundaries():
    prose = "x" * 6665 + ",]"
    raw = '{"text":"' + prose + '" "pages":[{"id":1} {"id":2},]}'
    assert ai._parse_llm_json_lenient(raw) == dict(
        text=prose, pages=[dict(id=1), dict(id=2)]
    )


@pytest.mark.parametrize("raw", ['{"pages":[{"id":1}', '[{"id":1}', '{"a":"unfinished'])
def test_no_partial_object(raw):
    with pytest.raises(json.JSONDecodeError):
        ai._parse_llm_json_lenient(raw)


def setup_provider(monkeypatch, responses):
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(ai, "router", ai.Router())
    post = AsyncMock(side_effect=responses)
    monkeypatch.setattr(ai, "_post_gemini_generate", post)
    return post


def test_invalid_payload_moves_to_next_model(monkeypatch):
    post = setup_provider(
        monkeypatch,
        [
            reply('{"partial":true}', "MAX_TOKENS"),
            reply('{"pages":['),
            reply('{"pages":[1]}'),
        ],
    )
    assert asyncio.run(ai._call_llm_json("system", "request")) == {"pages": [1]}
    assert len({call.args[2] for call in post.await_args_list}) == 3


def test_exhaustion_no_raw_error(monkeypatch):
    post = setup_provider(monkeypatch, [reply('{"pages":[')] * 3)
    with pytest.raises(ai.AIProviderError) as exc:
        asyncio.run(ai._call_llm_json("system", "request"))
    assert exc.value.code == "AI_INVALID_SCHEMA"
    assert "line 1" not in str(exc.value)
    assert post.await_count == 3
