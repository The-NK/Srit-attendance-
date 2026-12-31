import asyncio
import json
import sqlite3
from pathlib import Path

import httpx
import pytest

from portal import auth, db, reliability as rel


def register(client, email="reliability@example.com"):
    r = client.post("/api/tools/auth/register", json={
        "email": email, "password": "fictional-password-123", "displayName": "Fictional Student",
    })
    assert r.status_code == 200, r.text
    return r


def test_atomic_write_preserves_previous_file(tmp_path, monkeypatch):
    target = tmp_path / "artifact.bin"
    rel.atomic_write(target, b"original")

    def fail(*args):
        raise OSError("injected disk failure")

    monkeypatch.setattr(rel.os, "replace", fail)
    with pytest.raises(OSError):
        rel.atomic_write(target, b"replacement")
    assert target.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [target]


def test_checkpoint_validation_isolation_and_corruption(client):
    store = rel.CheckpointStore("guest:one", "ppt", {"topic": "Bridge"})
    same = rel.CheckpointStore("guest:one", "ppt", {"topic": "Bridge"})
    other = rel.CheckpointStore("guest:two", "ppt", {"topic": "Bridge"})
    changed = rel.CheckpointStore("guest:one", "ppt", {"topic": "Motor"})
    validate = lambda v: v if isinstance(v, dict) and v.get("ok") else None
    assert store.job_id == same.job_id
    with pytest.raises(ValueError):
        store.save("draft", {"ok": False}, validate)
    assert store.load("draft", validate) is None
    store.save("draft", {"ok": True, "text": "valid"}, validate)
    assert same.load("draft", validate) == {"ok": True, "text": "valid"}
    assert other.load("draft", validate) is None
    assert changed.load("draft", validate) is None
    with db.db_session() as conn:
        conn.execute("UPDATE tool_checkpoints SET value_json='{}' WHERE job_id=?", (store.job_id,))
    assert store.load("draft", validate) is None


@pytest.mark.parametrize("error,kind", [
    (sqlite3.IntegrityError("x"), rel.FailureKind.RECOVERABLE),
    (sqlite3.OperationalError("database is locked"), rel.FailureKind.RETRYABLE),
    (TimeoutError(), rel.FailureKind.RETRYABLE),
    (httpx.ConnectError("x"), rel.FailureKind.RETRYABLE),
    (OSError("disk"), rel.FailureKind.RETRYABLE),
    (RuntimeError("x"), rel.FailureKind.RECOVERABLE),
])
def test_failure_classification(error, kind):
    assert rel.classify(error).kind == kind


def test_bounded_retry_and_cancellation():
    async def run():
        calls = 0

        async def flaky():
            nonlocal calls
            calls += 1
            if calls < 3:
                raise ConnectionError()
            return "ok"

        assert await rel.retry_async(flaky, base_delay=0) == "ok"
        assert calls == 3

        calls = 0

        async def always():
            nonlocal calls
            calls += 1
            raise ConnectionError()

        with pytest.raises(ConnectionError):
            await rel.retry_async(always, attempts=2, base_delay=0)
        assert calls == 2

        async def cancelled():
            raise asyncio.CancelledError()

        with pytest.raises(asyncio.CancelledError):
            await rel.retry_async(cancelled, base_delay=0)

        async def slow():
            await asyncio.sleep(1)

        with pytest.raises(asyncio.TimeoutError):
            await rel.retry_async(slow, attempts=1, timeout=.01)

    asyncio.run(run())


def test_circuit_breaker_half_open():
    breaker = rel.CircuitBreaker(threshold=2, cooldown=10)
    breaker.failure()
    breaker.failure()
    assert not breaker.acquire()
    breaker.opened_at -= 11
    assert breaker.acquire()
    assert not breaker.acquire()
    breaker.success()
    assert breaker.acquire()
    assert breaker.state() == "closed"


@pytest.mark.parametrize("error,status", [
    (RuntimeError("secret C:\\private\\file.txt"), 500),
    (sqlite3.OperationalError("database is locked"), 503),
    (OSError("C:\\private\\file.txt"), 503),
])
def test_unexpected_errors_are_safe(client, monkeypatch, error, status):
    from portal import routes_assistant

    monkeypatch.setenv("ENABLE_AI_ASSISTANT", "true")

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(routes_assistant, "db_session", fail)
    r = client.get("/api/tools/assistant/notices")
    assert r.status_code == status
    body = r.json()
    assert body["error"]["reference"] == r.headers["X-SRIT-Reference"]
    assert "private" not in r.text and "database is locked" not in r.text
    assert body["error"]["nextAction"]


def test_validation_error_does_not_echo_credentials(client):
    r = client.post("/api/tools/auth/login", json={"email": "x", "password": {"secret": "hidden-value"}})
    assert r.status_code == 422
    assert "hidden-value" not in r.text
    assert r.json()["error"]["category"] == "invalid-input"


def test_cross_site_mutation_rejected(client):
    r = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"},
                    headers={"Origin": "https://attacker.example"})
    assert r.status_code == 403
    r = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"},
                    headers={"Origin": "http://localhost:8000"})
    assert r.status_code in (200, 201), r.text


def test_logout_revokes_copied_session(client, second_client):
    register(client, "logout-reliability@example.com")
    token = client.cookies.get(auth.USER_COOKIE_NAME)
    assert token
    assert client.post("/api/tools/auth/logout").status_code == 200
    second_client.cookies.set(auth.USER_COOKIE_NAME, token)
    r = second_client.post("/api/tools/assignments/drafts", json={"reportType": "mini"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "SESSION_EXPIRED"


def test_expired_session_does_not_create_guest_data(client):
    token = auth._sign_token("usr", "missing", ttl=-10)
    client.cookies.set(auth.USER_COOKIE_NAME, token)
    me = client.get("/api/tools/me")
    assert me.status_code == 200 and me.json()["sessionExpired"] is True
    r = client.post("/api/tools/ppt/generate", json={"topic": "Bridge"})
    assert r.status_code == 401
    assert client.post("/api/tools/auth/logout").status_code == 200


def test_non_ascii_cookie_signature_is_rejected():
    token = auth._sign_token("usr", "someone")
    assert auth._verify_token(token.rsplit(".", 1)[0] + ".é", "usr") is None


def test_metrics_require_author(client, author_headers, monkeypatch):
    monkeypatch.setenv("ENABLE_AI_ASSISTANT", "true")
    assert client.get("/api/tools/admin/reliability").status_code == 401
    client.get("/api/tools/assistant/notices")
    r = client.get("/api/tools/admin/reliability", headers=author_headers)
    assert r.status_code == 200
    assert r.json()["tools"]["assistant"]["requests"] >= 1


def test_provider_privacy_and_usage(client):
    from portal import ai_provider

    register(client, "privacy-reliability@example.com")
    actor = auth.PortalActor("guest:test", False, False, display_name="Fictional Student",
                             email="privacy-reliability@example.com")
    captured = []

    def handler(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200, json={
            "usage": {"prompt_tokens": 12, "completion_tokens": 7},
            "choices": [{"message": {"content": "{\"reply\":\"ok\"}"}}],
        })

    async def run():
        token = rel.trace.set(rel.RequestTrace(actor=actor))
        try:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
                await ai_provider._post_openai_chat(
                    c, "https://provider.invalid", "model", "key", "system",
                    json.dumps({"question": "Fictional Student privacy-reliability@example.com my attendance is 62%. Explain 20 N force."}),
                )
        finally:
            rel.trace.reset(token)

    before = rel.metrics.snapshot()["events"].get("ai.openai.input_tokens", 0)
    asyncio.run(run())
    sent = json.dumps(captured)
    assert "Fictional Student" not in sent
    assert "privacy-reliability@example.com" not in sent
    assert "62%" not in sent
    assert "20 N" in sent
    assert rel.metrics.snapshot()["events"]["ai.openai.input_tokens"] == before + 12


def test_database_backup_is_consistent(client, tmp_path):
    client.get("/api/tools/me")
    path = db.backup_database(tmp_path / "backup.db")
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] >= 2
    finally:
        conn.close()
    with pytest.raises(ValueError):
        db.backup_database(db.get_db_path())
