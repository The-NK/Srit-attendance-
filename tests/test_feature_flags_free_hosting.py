import os
import subprocess
import sys
from pathlib import Path

from portal import db


def test_notes_and_assistant_default_off_across_menus_pages_scripts_and_apis(
    client, author_headers, monkeypatch
):
    monkeypatch.delenv("ENABLE_NOTES_SHARING", raising=False)
    monkeypatch.delenv("ENABLE_AI_ASSISTANT", raising=False)

    # 1. Public menus contain ONLY Assignments and PPT (no Notes or AI Assistant links)
    home = client.get("/")
    assert home.status_code == 200
    assert home.text.count('href="/tools/assignments"') == 2
    assert home.text.count('href="/tools/ppt"') == 2
    assert 'href="/tools/notes"' not in home.text
    assert 'href="/tools/assistant"' not in home.text

    # 2. Direct pages, feature scripts, and all backend endpoints return 404 for BOTH guests and Author
    blocked_calls = [
        ("GET", "/tools/notes", None),
        ("GET", "/tools/assistant", None),
        ("GET", "/static/tools/notes.js", None),
        ("GET", "/static/tools/assistant.js", None),
        ("GET", "/api/tools/notes", None),
        ("POST", "/api/tools/notes", None),
        ("GET", "/api/tools/notes/x/download", None),
        ("POST", "/api/tools/notes/x/rate", {"rating": 5}),
        ("GET", "/api/tools/assistant/history", None),
        ("DELETE", "/api/tools/assistant/history", None),
        ("POST", "/api/tools/assistant/chat", {"message": "hello"}),
        ("POST", "/api/tools/assistant/admin/notices", {"title": "t", "body": "b"}),
    ]
    for method, path, payload in blocked_calls:
        kwargs = {"json": payload} if payload is not None else {}
        g = client.request(method, path, **kwargs)
        assert g.status_code == 404, f"Guest {method} {path} returned {g.status_code}"
        a = client.request(method, path, headers=author_headers, **kwargs)
        assert a.status_code == 404, f"Author {method} {path} returned {a.status_code}"

    # 3. Toggling global Author pause OFF -> ON never turns Notes or Assistant back on
    try:
        assert client.post("/api/admin/config", json={"studentToolsEnabled": False}, headers=author_headers).status_code == 200
        assert client.get("/tools/assignments").status_code == 503
        assert client.get("/api/tools/notes").status_code == 503
        assert client.get("/api/tools/notes", headers=author_headers).status_code == 404
        assert client.post("/api/admin/config", json={"studentToolsEnabled": True}, headers=author_headers).status_code == 200
        assert client.get("/tools/notes").status_code == 404
        assert client.get("/tools/assistant").status_code == 404
        assert client.get("/api/tools/notes").status_code == 404
        assert client.get("/api/tools/assistant/history").status_code == 404
    finally:
        client.post("/api/admin/config", json={"studentToolsEnabled": True}, headers=author_headers)

    # 4. Retained tools stay fully functional & disclose temporary Render Free storage
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/tools/me").status_code == 200
    asg_page = client.get("/tools/assignments")
    ppt_page = client.get("/tools/ppt")
    assert asg_page.status_code == 200
    assert ppt_page.status_code == 200
    assert "temporary" in asg_page.text.lower() and "render free" in asg_page.text.lower()
    assert "temporary" in ppt_page.text.lower() and "render free" in ppt_page.text.lower()

    draft = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"})
    assert draft.status_code in (200, 201)
    deck = client.post("/api/tools/ppt/generate", json={"topic": "Solar Collectors", "slideCount": 5})
    assert deck.status_code == 200


def test_owner_env_flags_reactivate_preserved_notes_and_assistant(client, monkeypatch):
    # Preserved tables exist even while features are disabled by default
    with db.db_session() as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "shared_notes" in tables
    assert "assistant_messages" in tables

    monkeypatch.setenv("ENABLE_NOTES_SHARING", "true")
    monkeypatch.setenv("ENABLE_AI_ASSISTANT", "true")
    assert client.get("/tools/notes").status_code == 200
    assert client.get("/api/tools/notes").status_code == 200
    assert client.get("/static/tools/notes.js").status_code == 200
    assert client.get("/tools/assistant").status_code == 200
    assert client.get("/api/tools/assistant/history").status_code == 200
    assert client.get("/static/tools/assistant.js").status_code == 200


def test_cold_boot_keeps_notes_and_assistant_off_by_default(tmp_path):
    repo_root = Path(__file__).resolve().parent.parent
    env = os.environ.copy()
    env.pop("ENABLE_NOTES_SHARING", None)
    env.pop("ENABLE_AI_ASSISTANT", None)
    env["ENABLE_STUDENT_TOOLS"] = "true"
    env["PORTAL_DATA_DIR"] = str(tmp_path)
    env["PORTAL_DB_PATH"] = str(tmp_path / "cold.db")
    for k in list(env.keys()):
        if k.startswith(("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY")):
            env.pop(k, None)
    code = (
        "from fastapi.testclient import TestClient; import main; "
        "c = TestClient(main.app); "
        "assert c.get('/').status_code == 200; "
        "assert c.get('/tools/assignments').status_code == 200; "
        "assert c.get('/tools/ppt').status_code == 200; "
        "assert c.get('/tools/notes').status_code == 404; "
        "assert c.get('/tools/assistant').status_code == 404; "
        "assert c.get('/api/tools/notes').status_code == 404; "
        "assert c.get('/api/tools/assistant/history').status_code == 404; "
        "assert c.get('/static/tools/notes.js').status_code == 404; "
        "assert c.get('/static/tools/assistant.js').status_code == 404; "
        "print('DEFAULT_OFF_COLD_BOOT_OK')"
    )
    out = subprocess.check_output([sys.executable, "-c", code], cwd=str(repo_root), env=env, text=True)
    assert "DEFAULT_OFF_COLD_BOOT_OK" in out
