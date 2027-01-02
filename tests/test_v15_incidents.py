"""Private incident timelines: references, privacy, access boundaries and retention."""

import asyncio
import json
import logging
import re
import sqlite3
import uuid

import pytest
from fastapi import HTTPException

from portal import auth, db, incidents, job_metrics, routes_assignments as routes
from portal.pdf_engine import checkpoints, recovery_budget
from portal.pdf_engine.academic_plan import RecoverableAcademicError
from portal.reliability import FailureKind, ReliabilityError
from tests.test_pdf_contracts import _create_and_fill
from tests.test_report_reliability import wait_job
from tests.test_v15_recovery_budget import ai_draft, claim, failing_planner

OWN = "/api/tools/assignments/incidents"
ADMIN = "/api/tools/admin/incidents"
CANARIES = ["canarytopic", "Canary Studentname", "canary-notes-text", "canaryprompt",
            "AIza" + "Canary" * 5, "sk-canarycanarycanary", "/tmp/canary/private.json", "canaryjob"]


@pytest.fixture(autouse=True)
def empty_store(isolated_portal_env):
    with incidents._conn() as conn:
        conn.execute("DELETE FROM diagnostic_incidents")


def stored():
    with incidents._conn() as conn:
        return [tuple(r) for r in conn.execute("SELECT * FROM diagnostic_incidents")]


def register(client):
    r = client.post("/api/tools/auth/register", json={
        "email": f"{uuid.uuid4().hex[:10]}@example.com", "password": "fictional-password-123",
        "displayName": "Fictional Student"})
    assert r.status_code == 200, r.text
    return "user:" + r.json()["user"]["id"]


def outage(*args, **kwargs):
    async def run():
        raise ReliabilityError(FailureKind.RETRYABLE, "PROVIDER_UNAVAILABLE", "Down.", "Later.", 503)
    return run()


def fail_direct(client, base, **body):
    r = client.post(base + "/render-pdf", json=body)
    assert r.status_code >= 400, r.text
    data = r.json()
    ref = data["error"]["reference"]
    assert r.headers["X-SRIT-Reference"] == ref
    if r.status_code >= 500 or data["error"]["code"] == "RECOVERY_EXHAUSTED":
        assert f"Reference: {ref}" in data["detail"]
    return ref


def fail_job(client, base):
    job = client.post(base + "/render-pdf/start", json={}).json()
    result = wait_job(client, base, job["jobId"])
    assert result["status"] == "error"
    assert f"Reference: {result['error']['reference']}" in result["detail"]
    return result


def make(owner, **extra):
    ref = uuid.uuid4().hex[:12]
    assert incidents.save(owner, {"reference": ref, **extra})
    return ref


def shape(r):
    body = r.json()
    body["error"].pop("reference")
    return r.status_code, body


def test_timeline_records_stages_calls_retries_and_revision(client, monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "1ab3b6f" + "0" * 33)
    base = ai_draft(client)
    calls = []

    async def impl(owner, draft, req, progress, existing):
        calls.append(1)
        job = checkpoints.current.get()
        incidents.progress("Step 3/4: Writing 9 pages", 30)
        await checkpoints.stage("validated_plan", lambda: asyncio.sleep(0, {"body": [len(calls)]}))
        job.commit_repair({"body": [len(calls)]})
        with job_metrics.stage("writing"):
            job_metrics.record_call(200, provider="gemini", seconds=0.5)
            job_metrics.record_call(503, provider="gemini", seconds=0.25)
        raise ReliabilityError(FailureKind.RECOVERABLE, "ACADEMIC_VERIFICATION_INCOMPLETE", f"Defect {len(calls)}",
                               "Retry.", 503) from RecoverableAcademicError(f"Defect {len(calls)} on page 7")

    monkeypatch.setattr(routes, "_render_impl", impl)
    ref = fail_job(client, base)["error"]["reference"]
    r = client.get(f"{OWN}/{ref}")
    assert r.status_code == 200 and "no-store" in r.headers["Cache-Control"]
    rec = r.json()["incident"]
    assert rec["reference"] == ref and rec["runId"] != ref and rec["workerEpoch"] == incidents.WORKER_EPOCH
    assert rec["revision"]["commit"].startswith("1ab3b6f") and rec["revision"]["engine"]
    assert rec["revision"]["app"] != "unknown"
    assert rec["mode"] == "background"
    assert rec["terminal"]["disposition"] == "recoverable" and rec["terminal"]["approvedWorkSaved"]
    assert rec["attempts"]["passes"] == 3 and rec["attempts"]["retries"] == 2
    assert rec["attempts"]["byClass"] == {"academic": 3} and rec["attempts"]["budgetedFailures"] == 3
    assert rec["modelCalls"]["total"] == 6 and rec["modelCalls"]["byStatus"] == {"ok": 3, "server_error": 3}
    assert rec["stageTotals"]["pipeline-pass"]["runs"] == 3
    assert rec["stageTotals"]["writing"]["callSeconds"] == 2.25
    assert rec["phaseTotals"]["writing"]["runs"] == 3
    assert rec["checkpoints"]["transitions"]["hit"] == 2 and rec["checkpoints"]["retained"] == {"plan": 1}
    failures = [e for e in rec["timeline"] if e["type"] == "failure"]
    assert [e["budgetRemaining"] for e in failures] == [3, 3, 3]
    assert failures[0]["signature"] == "new" and failures[0]["page"] == 7
    assert failures[1]["validatorChanged"] is False
    assert [e["retry"] for e in rec["timeline"] if e["type"] == "retry"] == [1, 2]
    assert ref in client.get(f"{OWN}/{ref}/handoff").text
    assert client.get(OWN).json()["incidents"][0]["reference"] == ref


def test_exhausted_reference_matches_everywhere(client, monkeypatch, caplog):
    base = ai_draft(client)
    failing_planner(monkeypatch, lambda n: (checkpoints.current.get().put("call:x", {"a": 1}), claim(n))[1])
    with caplog.at_level(logging.INFO):
        first = fail_direct(client, base)
        fail_job(client, base)
        result = fail_job(client, base)
    ref = result["error"]["reference"]
    assert result["error"]["code"] == "RECOVERY_EXHAUSTED"
    assert f"Assignment job failed reference={ref}" in caplog.text
    rec = client.get(f"{OWN}/{ref}").json()["incident"]
    assert rec["terminal"]["code"] == "RECOVERY_EXHAUSTED" and rec["terminal"]["disposition"] == "withheld"
    assert rec["attempts"]["budgetedFailures"] == recovery_budget.MAX_UNCHANGED
    assert any(e.get("signature") == "seen" for e in rec["timeline"])
    earlier = client.get(f"{OWN}/{first}").json()["incident"]
    assert earlier["invalidations"]["regeneration"] >= 1
    assert any(e.get("section") == 1 for e in earlier["timeline"])
    assert fail_direct(client, base) == ref
    again = client.get(f"{OWN}/{ref}").json()["incident"]
    assert again["runId"] == rec["runId"] and again["attempts"]["blockedResubmissions"] == 1
    # A lost record is recreated under the same reference.
    with incidents._conn() as conn:
        conn.execute("DELETE FROM diagnostic_incidents")
    assert fail_direct(client, base) == ref
    assert client.get(f"{OWN}/{ref}").json()["incident"]["timeline"][1]["verdict"] == "blocked"


@pytest.mark.parametrize("error,code", [
    (RuntimeError("boom"), "INTERNAL_ERROR"), (HTTPException(422, "Bad input."), "HTTP_422"),
    (HTTPException(503, "Busy."), "HTTP_503"), (OSError("disk"), "STORAGE_UNAVAILABLE")])
def test_job_and_direct_errors_match(client, monkeypatch, error, code):
    base = ai_draft(client)

    async def impl(*args):
        raise error

    monkeypatch.setattr(routes, "_render_impl", impl)
    for ref in (fail_direct(client, base), fail_job(client, base)["error"]["reference"]):
        assert client.get(f"{OWN}/{ref}").json()["incident"]["terminal"]["code"] == code
    monkeypatch.setattr(routes, "_execute_render_pipeline", impl)
    ref = fail_job(client, base)["error"]["reference"]
    assert client.get(f"{OWN}/{ref}").status_code == 200


def test_internal_error_inside_pipeline_matches(client, monkeypatch, caplog):
    base = ai_draft(client)
    failing_planner(monkeypatch, lambda n: RuntimeError("boom"))
    ref = fail_job(client, base)["error"]["reference"]
    assert f"rendering failed reference={ref}" in caplog.text
    assert client.get(f"{OWN}/{ref}").status_code == 200


def test_cancel_and_recovered_runs_are_kept(client, monkeypatch):
    base = ai_draft(client)

    async def hang(*args):
        await asyncio.sleep(30)

    monkeypatch.setattr(routes, "_render_impl", hang)
    job = client.post(base + "/render-pdf/start", json={}).json()
    client.delete(f"{base}/render-pdf/jobs/{job['jobId']}")
    assert client.get(OWN).json()["incidents"][0]["terminal"]["disposition"] == "canceled"
    calls = []

    async def heal(*args):
        calls.append(1)
        if len(calls) == 1:
            raise ReliabilityError(FailureKind.RETRYABLE, "PDF_EXPORT_INCOMPLETE", "m", "a", 503)
        return {"ok": True}

    monkeypatch.setattr(routes, "_render_impl", heal)
    assert client.post(base + "/render-pdf", json={}).status_code == 200
    assert client.get(OWN).json()["incidents"][0]["terminal"]["disposition"] == "saved"
    assert client.post(base + "/render-pdf", json={}).status_code == 200
    assert len(stored()) == 2


def test_canaries_never_reach_logs_store_or_responses(client, monkeypatch, caplog, author_headers):
    owner = register(client)
    leak = " ".join(CANARIES)
    monkeypatch.setenv("RENDER_GIT_COMMIT", leak)
    did = _create_and_fill(client, "caseStudy", contentSource="ai", inputMode="topic", topicInput=CANARIES[0],
                           studentName=CANARIES[1], notes=CANARIES[2])
    base = f"/api/tools/assignments/drafts/{did}"

    def poison():
        job = checkpoints.current.get()
        job.put(f"call:{leak}", {"prompt": leak})
        job.put(leak, leak)
        job_metrics.record_call(500, stage=CANARIES[0], provider=leak)
        job_metrics.record_call(leak, stage=leak)
        incidents.progress(leak, 50)
        incidents.note("repair", strategy=leak, prompt=leak, code=leak, style=leak, page=leak)
        incidents.note(leak)

    async def build(d, progress_cb=None, **kwargs):
        poison()
        progress_cb(leak, 40)
        raise RuntimeError(leak)

    async def impl(*args):
        poison()
        err = ReliabilityError(FailureKind.RECOVERABLE, "ACADEMIC_VERIFICATION_INCOMPLETE", leak, leak, 503)
        cause = ValueError(leak)
        cause.provider_failure, cause.provider_code = True, leak
        raise err from cause

    async def odd(*args):
        poison()
        raise HTTPException(503, {"message": leak, "code": leak})

    with caplog.at_level(logging.DEBUG):
        monkeypatch.setattr(routes, "build_plan_async", build)
        results = [fail_job(client, base)]
        for fn in (impl, odd):
            monkeypatch.setattr(routes, "_render_impl", fn)
            results.append(fail_job(client, base))
        ref = fail_direct(client, base, jobId="canaryjob")
    refs = [ref] + [r["error"]["reference"] for r in results]
    views = [client.get(f"{root}/{r}{tail}", headers=author_headers).text
             for root in (OWN, ADMIN) for r in refs for tail in ("", "/handoff")]
    views += [client.get(OWN).text, client.get(ADMIN, headers=author_headers).text]
    assert all("Incident not found" not in v for v in views)
    records = " ".join(row[4] for row in stored())
    logs = "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))
    assert "Incident recorded" in logs
    for text in (records, logs, *views, json.dumps(results)):
        for canary in CANARIES + ["canary", "Canary"]:
            assert canary not in text
    for text in (records, *views):
        for private in (did, owner, owner[5:], checkpoints.digest((owner, did))[:32]):
            assert private not in text


def test_tampered_rows_are_filtered_on_read():
    ref = make("user:a")
    bad = {"reference": ref, "prompt": "canary", "terminal": {"code": "canary"}, "timeline": [{"type": "canary"}],
           "stageTotals": {"canary": {"runs": 1}}, "revision": {"commit": "canary"}}
    with incidents._conn() as conn:
        conn.execute("UPDATE diagnostic_incidents SET record=?", (json.dumps(bad),))
    rec = incidents.lookup(ref, "user:a")
    assert "canary" not in json.dumps(rec) and "canary" not in incidents.handoff(rec)


def test_access_boundaries_are_uniform(client, second_client, app_module, author_headers, monkeypatch):
    owner = register(client)
    register(second_client)
    ref = make(owner)
    assert client.get(f"{OWN}/{ref}").status_code == 200
    missing = shape(second_client.get(f"{OWN}/{'0' * 12}"))
    assert missing[0] == 404
    for path in (f"{OWN}/{ref}", f"{OWN}/{ref}/handoff", f"{OWN}/not-a-ref", f"{ADMIN}/{ref}",
                 f"{ADMIN}/{ref}/handoff", ADMIN):
        assert shape(second_client.get(path)) == missing
        assert shape(second_client.get(path, headers={"X-Admin-Key": "wrong"})) == missing
    assert shape(client.get(f"{ADMIN}/{ref}")) == missing
    assert second_client.get(OWN).json()["incidents"] == []
    assert client.get(f"{ADMIN}/{ref}", headers=author_headers).status_code == 200
    assert client.get(ADMIN, headers=author_headers).json()["incidents"][0]["reference"] == ref
    assert shape(client.get(f"{ADMIN}/{'0' * 12}", headers=author_headers)) == missing
    cookie = {"Cookie": f"srit_author_session={app_module.create_author_token('test-author-secret-2026')}"}
    assert second_client.get(f"{ADMIN}/{ref}", headers=cookie).status_code == 200
    # A reference alone, a forged cookie or a revoked session grants nothing.
    token = client.cookies.get(auth.USER_COOKIE_NAME)
    client.post("/api/tools/auth/logout")
    client.cookies.clear()
    assert shape(client.get(f"{OWN}/{ref}")) == missing
    assert shape(client.get(OWN)) == missing
    assert shape(client.get(f"{OWN}/{ref}", headers={"Cookie": f"{auth.USER_COOKIE_NAME}={token}"})) == missing
    forged = f"{auth.USER_COOKIE_NAME}=usr.{owner[5:]}.9999999999.n.bad"
    assert shape(client.get(f"{OWN}/{ref}", headers={"Cookie": forged})) == missing
    assert not incidents.save("user:other", {"reference": ref})
    monkeypatch.setattr(incidents.time, "time", lambda: 4_000_000_000)
    assert incidents.lookup(ref, owner) is None


def test_expired_looks_missing(client):
    owner = register(client)
    ref = make(owner)
    with incidents._conn() as conn:
        conn.execute("UPDATE diagnostic_incidents SET expires_at=1")
    assert shape(client.get(f"{OWN}/{ref}")) == shape(client.get(f"{OWN}/{'f' * 12}"))
    assert stored() == []


def test_guest_clear_removes_incidents(client, monkeypatch):
    base = ai_draft(client)
    monkeypatch.setattr(routes, "_render_impl", outage)
    ref = fail_direct(client, base)
    assert client.get(f"{OWN}/{ref}").status_code == 200
    client.post("/api/tools/guest/clear")
    assert stored() == []


def test_retention_and_size_bounds(monkeypatch):
    monkeypatch.setattr(incidents, "MAX_PER_OWNER", 3)
    monkeypatch.setattr(incidents, "MAX_INCIDENTS", 5)
    refs = [make("user:a") for _ in range(5)]
    assert [r["reference"] for r in incidents.recent("user:a")] == refs[:1:-1]
    for i in range(4):
        make(f"user:b{i}")
    assert len(stored()) == 5
    assert all(row[3] - row[2] == incidents.RETENTION_SECONDS for row in stored())
    line = incidents.begin("user:c")
    for i in range(500):
        incidents.provider_call("writing", "timeout", 1.0, "gemini")
        incidents.note("failure", code="TIMEOUT", attempt=i, findings=i, section=i, block=i, page=i)
    incidents.note("end", code="TIMEOUT")
    assert len(line.events) == incidents.MAX_EVENTS and line.dropped > 900
    ref = incidents.finish(line, None, TimeoutError())
    assert len(stored()[-1][4]) <= incidents.MAX_RECORD_BYTES
    assert incidents.lookup(ref, "user:c")["timeline"][-1]["type"] == "end"


def test_records_survive_in_the_database():
    ref = make("user:a")
    conn = sqlite3.connect(str(db.get_db_path()))
    assert conn.execute("SELECT reference FROM diagnostic_incidents").fetchone()[0] == ref
    conn.close()


@pytest.mark.parametrize("target", ["save", "revision", "Timeline", "clean_event", "sanitize"])
def test_diagnostics_failure_never_breaks_generation(client, monkeypatch, target):
    base = ai_draft(client)

    def broken(*args, **kwargs):
        raise RuntimeError("diagnostics down")

    monkeypatch.setattr(incidents, target, broken)
    calls = []

    async def impl(*args):
        calls.append(1)
        checkpoints.current.get().put("validated_plan", {"body": []})
        job_metrics.record_call(500)
        if len(calls) == 1:
            raise ReliabilityError(FailureKind.RETRYABLE, "PDF_EXPORT_INCOMPLETE", "m", "a", 503)
        return {"ok": True}

    monkeypatch.setattr(routes, "_render_impl", impl)
    assert client.post(base + "/render-pdf", json={}).json() == {"ok": True}
    monkeypatch.setattr(routes, "_render_impl", outage)
    r = client.post(base + "/render-pdf", json={})
    assert r.status_code == 503 and re.fullmatch(r"[0-9a-f]{12}", r.json()["error"]["reference"])
    job = client.post(base + "/render-pdf/start", json={}).json()
    result = wait_job(client, base, job["jobId"])
    assert result["statusCode"] == 503 and result["error"]["reference"]
