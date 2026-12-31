import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock


def test_homepage_is_attendance_with_exact_tools_menu(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    assert "SRIT Attendance" in html
    assert "Check Attendance" in html
    assert "Created by" in html and "Dept of CAD" in html
    assert "Student Tools" in html

    # Verify exact 2 active links in exact order with no roll numbers or disabled tools in URLs
    expected = [
        ('href="/tools/assignments"', "Assignment Generator"),
        ('href="/tools/ppt"', "PPT Generator"),
    ]
    pos = -1
    for href, label in expected:
        idx = html.find(href, pos + 1)
        assert idx > pos, f"Missing or out-of-order link {href}"
        assert label in html[idx : idx + 220]
        pos = idx
    assert 'href="/tools/notes"' not in html
    assert 'href="/tools/assistant"' not in html


def test_existing_attendance_security_and_contracts(client, app_module, author_headers, monkeypatch):
    # /api/health returns minimal ok publicly, detailed telemetry for Author
    pub_h = client.get("/api/health")
    assert pub_h.status_code == 200
    assert pub_h.json() == {"status": "ok"}

    auth_h = client.get("/api/health", headers=author_headers)
    assert auth_h.status_code == 200
    assert "memoryRssMb" in auth_h.json()
    assert auth_h.json()["config"]["studentToolsEnabled"] is True

    # /api/diagnose stays locked (401) for non-authors
    assert client.get("/api/diagnose").status_code == 401

    # /api/attendance blocks missing origin/referer (same-origin guard)
    assert client.post("/api/attendance", json={"rollNumber": "234G1A3201"}).status_code == 403

    # Mock ECAP fetch and verify Name + Present Attendance response
    fake_payload = {
        "rollNumber": "234G1A3299",
        "name": "SYNTHETIC STUDENT",
        "branch": "",
        "semester": "",
        "subjects": [{"name": "ML", "held": 20, "attended": 18, "percentage": 90.0, "isLab": False}],
        "overall": {"held": 20, "attended": 18, "percentage": 90.0},
    }
    monkeypatch.setattr(app_module.session_pool, "fetch_attendance", AsyncMock(return_value=(fake_payload, [])))

    ok_res = client.post(
        "/api/attendance",
        json={"rollNumber": "234G1A3299"},
        headers={"Origin": "http://localhost:8000"},
    )
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["rollNumber"] == "234G1A3299"
    assert body["name"] == "SYNTHETIC STUDENT"
    assert len(body["subjects"]) == 1


def test_owner_switch_disables_tools_while_attendance_stays_live(client, app_module, author_headers):
    try:
        # Author disables Student Tools live
        res = client.post(
            "/api/admin/config",
            json={"studentToolsEnabled": False},
            headers=author_headers,
        )
        assert res.status_code == 200
        assert res.json()["config"]["studentToolsEnabled"] is False

        # Public config reflects disabled switch
        cfg = client.get("/api/config").json()
        assert cfg["studentToolsEnabled"] is False

        # Students receive 503 on tools pages & APIs, while Attendance "/" and "/api/health" remain 200
        assert client.get("/").status_code == 200
        assert client.get("/api/health").status_code == 200
        assert client.get("/tools/assignments").status_code == 503
        assert client.get("/api/tools/me").status_code == 503
        assert client.get("/api/tools/notes").status_code == 503

        # Author can still access active tools routes, while Notes remains disabled (404) by default
        assert client.get("/api/tools/me", headers=author_headers).status_code == 200
        assert client.get("/api/tools/notes", headers=author_headers).status_code == 404
    finally:
        # Restore enabled state for remaining tests
        client.post(
            "/api/admin/config",
            json={"studentToolsEnabled": True},
            headers=author_headers,
        )


def test_cold_boot_attendance_works_with_enable_student_tools_false():
    """Verify Attendance starts and serves requests with ENABLE_STUDENT_TOOLS=false and zero portal DB/AI keys."""
    repo_root = Path(__file__).resolve().parent.parent
    env = os.environ.copy()
    env["ENABLE_STUDENT_TOOLS"] = "false"
    env.pop("GEMINI_API_KEY", None)
    env.pop("OPENAI_API_KEY", None)
    code = (
        "import sys; from fastapi.testclient import TestClient; import main; "
        "assert 'portal.router' not in sys.modules; "
        "c = TestClient(main.app); "
        "assert c.get('/').status_code == 200; "
        "assert c.get('/api/health').json() == {'status': 'ok'}; "
        "assert c.get('/api/config').json()['studentToolsEnabled'] is False; "
        "assert c.get('/tools/assignments').status_code == 404; "
        "print('ATTENDANCE_ONLY_OK')"
    )
    out = subprocess.check_output([sys.executable, "-c", code], cwd=str(repo_root), env=env, text=True)
    assert "ATTENDANCE_ONLY_OK" in out
