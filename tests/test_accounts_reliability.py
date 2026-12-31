import copy
from concurrent.futures import ThreadPoolExecutor

import pytest

from portal import auth, db, templates_repo


def register(c, email):
    r = c.post("/api/tools/auth/register", json={
        "email": email, "password": "fictional-password-123", "displayName": "Test Student",
    })
    assert r.status_code == 200, r.text


def test_recovery_code_is_single_use_and_revokes_sessions(client, second_client):
    email = "recover-account@example.com"
    register(client, email)
    assert client.post("/api/tools/auth/recovery-code", json={"password": "wrong"}).status_code == 401
    r = client.post("/api/tools/auth/recovery-code", json={"password": "fictional-password-123"})
    assert r.status_code == 200
    code = r.json()["recoveryCode"]
    with db.db_session() as conn:
        stored = conn.execute("SELECT code_hash FROM student_account_recovery").fetchall()
    assert all(code != row["code_hash"] for row in stored)
    body = {"email": email, "recoveryCode": code, "newPassword": "new-fictional-password"}
    recovered = second_client.post("/api/tools/auth/recover", json=body)
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["recoveryCode"] != code
    assert second_client.post("/api/tools/auth/recover", json=body).status_code == 401
    assert client.get("/api/tools/me").json()["sessionExpired"] is True
    assert second_client.post("/api/tools/auth/login", json={"email": email, "password": "fictional-password-123"}).status_code == 401
    assert second_client.post("/api/tools/auth/login", json={"email": email, "password": "new-fictional-password"}).status_code == 200
    assert second_client.get("/api/tools/me").json()["isAuthenticatedUser"] is True


def test_login_failures_are_limited(client):
    email = "limited-account@example.com"
    register(client, email)
    client.post("/api/tools/auth/logout")
    for _ in range(10):
        assert client.post("/api/tools/auth/login", json={"email": email, "password": "wrong"}).status_code == 401
    r = client.post("/api/tools/auth/login", json={"email": email, "password": "fictional-password-123"})
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_password_change_keeps_only_current_session(client, second_client):
    email = "change-account@example.com"
    register(client, email)
    assert second_client.post("/api/tools/auth/login", json={"email": email, "password": "fictional-password-123"}).status_code == 200
    r = client.post("/api/tools/auth/change-password", json={
        "currentPassword": "fictional-password-123", "newPassword": "another-fictional-password",
    })
    assert r.status_code == 200
    assert client.get("/api/tools/me").json()["isAuthenticatedUser"]
    assert not second_client.get("/api/tools/me").json()["isAuthenticatedUser"]


def test_explicit_guest_transfer(client, second_client):
    created = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"})
    assert created.status_code in (200, 201), created.text
    data = created.json()
    draft_id = data.get("id") or data.get("draft", {}).get("id")
    assert draft_id, data
    assert client.post("/api/tools/auth/guest-work").status_code == 401
    register(client, "transfer-account@example.com")
    assert client.get(f"/api/tools/assignments/drafts/{draft_id}").status_code == 404
    assert client.get("/api/tools/auth/guest-work").json()["counts"]["reports"] == 1
    assert client.post("/api/tools/auth/guest-work").status_code == 200
    assert client.get(f"/api/tools/assignments/drafts/{draft_id}").status_code == 200
    assert second_client.get(f"/api/tools/assignments/drafts/{draft_id}").status_code == 404
    assert client.get("/api/tools/auth/guest-work").json()["counts"]["reports"] == 0


def test_template_validation_and_concurrent_publish(client, author_headers):
    rev, original = templates_repo.get_latest_published_template()
    bad = copy.deepcopy(original)
    bad["mini"]["branchSelector"] = "invalid"
    assert client.post("/api/tools/admin/templates/draft", json={"data": bad}, headers=author_headers).status_code == 400
    bad = copy.deepcopy(original)
    bad["institution"]["vision"] = "<script>alert(1)</script>"
    assert client.post("/api/tools/admin/templates/draft", json={"data": bad}, headers=author_headers).status_code == 400
    assert client.post("/api/tools/admin/templates/draft", json={"data": original}).status_code == 401
    templates_repo.save_template_draft(original, "concurrency test")

    def publish(_):
        from fastapi import HTTPException
        try:
            return templates_repo.publish_template_draft()["revision"]
        except HTTPException as e:
            return e.status_code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(publish, range(2)))
        assert sorted(results) == [rev + 1, 404]
        rolled = templates_repo.rollback_template(rev)
        assert rolled["revision"] == rev + 2
    finally:
        current, _ = templates_repo.get_latest_published_template()
        if current != rev:
            templates_repo.rollback_template(rev)


def test_custom_branch_preview_returns_not_found(client):
    assert client.get("/api/tools/templates/branch/CUSTOM").status_code == 404
