"""Named coverage for error codes that no earlier test mentioned. Every transport is stubbed."""

import asyncio
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from portal import account_security, ai_provider, incidents, reliability, report_docx, routes_assignments as routes
from portal.pdf_engine import provenance, recovery_engine as engine
from portal.reliability import ReliabilityError
from tests.test_v15_incidents import stored
from tests.test_v15_preflight_lifecycle import flow  # noqa: F401
from tests.test_v15_recovery_budget import ai_draft, failing_planner
from tests.test_v15_recovery_engine import outage


def produced(provider, monkeypatch):
    monkeypatch.setattr(ai_provider, "get_ai_provider_status",
                        lambda: {"configured": True, "provider": provider, "providerChain": [provider]})
    monkeypatch.setattr(ai_provider._providers.BUDGET, "check_before_call", lambda: None)
    with pytest.raises(ai_provider.AIProviderError) as caught:
        asyncio.run(ai_provider._generate_json("system", "user"))
    return caught.value


def public(error):
    failure = routes._service_error(outage(error.code)).failure
    return failure.code, failure.status


def test_ai_bad_request(monkeypatch):
    monkeypatch.setattr(ai_provider, "_call_gemini_resilient",
                        AsyncMock(return_value=(httpx.Response(400, json={}), "g", "m", "k")))
    error = produced("gemini", monkeypatch)
    assert error.code == "AI_BAD_REQUEST" and public(error) == ("PROVIDER_UNAVAILABLE", 503)
    assert reliability.classify(error).kind == reliability.FailureKind.BLOCKED


def test_ai_upstream_error(monkeypatch):
    monkeypatch.setattr(ai_provider, "_call_openai_resilient",
                        AsyncMock(return_value=(httpx.Response(418, json={}), "k")))
    error = produced("openai", monkeypatch)
    assert error.code == "AI_UPSTREAM_ERROR" and public(error) == ("PROVIDER_UNAVAILABLE", 503)


def test_ai_circuit_open(monkeypatch):
    attempts = AsyncMock()
    monkeypatch.setattr(ai_provider._providers, "require_authorized", lambda *a, **k: None)
    monkeypatch.setattr(ai_provider, "_openai_attempts", attempts)
    monkeypatch.setattr(reliability, "provider_gate",
                        lambda name: SimpleNamespace(breaker=SimpleNamespace(acquire=lambda: False)))
    error = produced("openai", monkeypatch)
    assert error.code == "AI_CIRCUIT_OPEN" and public(error) == ("PROVIDER_UNAVAILABLE", 503)
    assert not attempts.called


def test_ai_queue_busy_after_ai_queue_timeout(monkeypatch):
    # AI_QUEUE_TIMEOUT names the wait setting; the code it produces is AI_QUEUE_BUSY.
    monkeypatch.setenv("AI_QUEUE_TIMEOUT", "0.01")
    monkeypatch.setattr(ai_provider, "_get_ai_semaphore", lambda: asyncio.Semaphore(0))
    error = produced("gemini", monkeypatch)
    assert error.code == "AI_QUEUE_BUSY" and public(error) == ("PROVIDER_UNAVAILABLE", 503)
    assert incidents.safe_code("AI_QUEUE_TIMEOUT") == "AI_QUEUE_TIMEOUT"


def test_ai_error_default():
    error = ai_provider.AIProviderError("failed")
    assert error.code == "AI_ERROR" and reliability.classify(error).code == "AI_ERROR"
    assert public(error) == ("PROVIDER_UNAVAILABLE", 503)


def test_ai_empty_is_budgeted_malformed_output(client, monkeypatch):
    base = ai_draft(client)
    failing_planner(monkeypatch, lambda n: outage("AI_EMPTY"))
    response = client.post(base + "/render-pdf", json={})
    assert response.status_code == 502 and response.json()["error"]["code"] == "PROVIDER_RESPONSE_INVALID"
    assert engine.cause("PROVIDER_RESPONSE_INVALID", outage("AI_EMPTY")) == "malformed_output"


@pytest.mark.parametrize("error,code,status,retryable", [
    (sqlite3.IntegrityError("UNIQUE constraint failed"), "DATA_CONFLICT", 409, True),
    (sqlite3.OperationalError("database is locked"), "DATABASE_UNAVAILABLE", 503, True),
    (FileNotFoundError("/tmp/x"), "FILE_UNAVAILABLE", 404, True),
    (ConnectionResetError("reset"), "CONNECTION_FAILED", 503, True),
    (json.JSONDecodeError("Expecting value", "", 0), "INVALID_DATA", 422, True),
])
def test_infrastructure_codes(error, code, status, retryable):
    failure = reliability.classify(error)
    assert (failure.code, failure.status, failure.as_dict()["retryable"]) == (code, status, retryable)
    assert str(error) not in failure.message and failure.action
    assert not engine.should_retry(engine.classify(code, error)[0], 0, False)


def test_auth_rate_limit():
    account_security.check_limit("preflight", "someone", 1, record=True)
    with pytest.raises(ReliabilityError) as caught:
        account_security.check_limit("preflight", "someone", 1, record=True)
    assert caught.value.failure.code == "AUTH_RATE_LIMIT" and caught.value.status_code == 429
    assert int(caught.value.headers["Retry-After"]) > 0


def test_operation_in_progress():
    guard = reliability.AsyncGuard()
    with guard.hold("k"):
        with pytest.raises(ReliabilityError) as caught, guard.hold("k"):
            pass
    assert caught.value.failure.code == "OPERATION_IN_PROGRESS"
    with guard.hold("k"):
        pass


def test_unsafe_file_path(tmp_path):
    assert reliability.contained_path(tmp_path / "a", tmp_path) == (tmp_path / "a").resolve()
    with pytest.raises(ReliabilityError) as caught:
        reliability.contained_path(tmp_path / ".." / "a", tmp_path)
    assert caught.value.failure.code == "UNSAFE_FILE_PATH" and caught.value.status_code == 403


def test_pdf_preview_failed(tmp_path, monkeypatch):
    from portal import routes_notes

    path = tmp_path / "n.pdf"
    path.write_bytes(b"not a pdf")
    monkeypatch.setattr(routes_notes, "preview_note", lambda note: None)
    monkeypatch.setattr(routes_notes, "_available_note", lambda note: ({"original_name": "n.pdf"}, path))
    with pytest.raises(ReliabilityError) as caught:
        routes_notes.preview_pdf_page("n", 1)
    assert caught.value.failure.code == "PDF_PREVIEW_FAILED" and caught.value.status_code == 415


def test_measurement_evidence_required_regenerates_once(client, monkeypatch):
    base = ai_draft(client)
    calls = failing_planner(monkeypatch, lambda n: provenance.ModelMeasurement())
    response = client.post(base + "/render-pdf", json={})
    assert response.status_code == 422 and response.json()["error"]["code"] == "MEASUREMENT_EVIDENCE_REQUIRED"
    assert len(calls) == 2
    assert engine.cause("MEASUREMENT_EVIDENCE_REQUIRED", ValueError()) == "missing_evidence"


def test_word_export_failed_keeps_the_pdf(flow, monkeypatch):
    variant = flow.generate().json()["variants"]["modern"]
    # The stored copy is lost, so the download has to rebuild it.
    for stored_copy in flow.cache.glob("*/*.docx"):
        stored_copy.unlink()

    def broken(*a):
        raise RuntimeError("private")
    monkeypatch.setattr(report_docx, "build", broken)
    response = flow.client.get(variant["docxUrl"])
    assert response.status_code == 503 and "private" not in response.text
    assert any("WORD_EXPORT_FAILED" in str(row) for row in stored())
    assert flow.client.get(variant["downloadUrl"]).status_code == 200
