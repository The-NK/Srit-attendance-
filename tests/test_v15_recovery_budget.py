"""Persisted bounds on repeated generator failures across submissions and restarts."""

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

from portal import routes_assignments as routes
from portal.pdf_engine import checkpoints, recovery_budget, semantic_v9
from portal.pdf_engine.academic_plan import RecoverableAcademicError
from portal.reliability import FailureKind, ReliabilityError
from tests.test_pdf_contracts import _create_and_fill
from tests.test_report_reliability import wait_job

D = dict(kind="mini", source="ai", input="Query planning", pages=17, notes="")


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(checkpoints.db, "get_db_path", lambda: tmp_path / "t.db")
    return tmp_path


def ai_draft(client, **extra):
    did = _create_and_fill(client, "caseStudy", contentSource="ai", inputMode="topic",
                           topicInput="Query planning in databases", notes="", **extra)
    return f"/api/tools/assignments/drafts/{did}"


def failing_planner(monkeypatch, make):
    calls = []

    async def build(d, **kwargs):
        calls.append(d["input"])
        checkpoints.current.get().put("verified-research-v15:fixture", {"ok": True})
        raise make(len(calls))

    monkeypatch.setattr(routes, "build_plan_async", build)
    return calls


def claim(n=0):
    return semantic_v9.PerformanceEvidenceError("Unsupported performance quantity 0.5 s", {(1, 0, 0, None): {("0.5", "s")}})


def test_signature_ignores_cosmetic_changes():
    a = recovery_budget.signature("C", ValueError("Claim [1] is unsupported."))
    assert a == recovery_budget.signature("C", ValueError("claim  [7] IS unsupported"))
    assert a != recovery_budget.signature("C", ValueError("Another defect."))


def test_cycles_and_paraphrases_are_bounded(store):
    budget = recovery_budget.Budget("o", "d", D)
    results = [budget.record("A" if i % 2 else "B", str(i))[1] for i in range(12)]
    assert any(results)
    other = recovery_budget.Budget("o", "e", D)
    results = [other.record(f"s{i}", str(i))[1] for i in range(recovery_budget.MAX_TOTAL)]
    assert results[-1] and not any(results[:-1])


def test_budget_survives_a_new_process_and_ignores_cosmetic_input(store):
    budget = recovery_budget.Budget("o", "d", D)
    for _ in range(recovery_budget.MAX_UNCHANGED):
        budget.record("A", "same")
    code = (
        "import sys; from portal.pdf_engine import checkpoints, recovery_budget as r;"
        "checkpoints.db.get_db_path=lambda: sys.argv[1];"
        f"print(r.Budget('o','d',{D!r}).exhausted())"
    )
    out = subprocess.run([sys.executable, "-c", code, str(store / "t.db")], capture_output=True, text=True,
                         cwd=Path(__file__).resolve().parent.parent, check=True)
    assert out.stdout.strip() == budget.exhausted()
    assert recovery_budget.Budget("o", "d", {**D, "input": " query  PLANNING. ", "student": "X"}).exhausted()
    assert not recovery_budget.Budget("o", "d", {**D, "notes": "New evidence"}).exhausted()
    assert not recovery_budget.Budget("someone", "d", D).exhausted()
    checkpoints.remove_draft("o", "d")
    assert not budget.exhausted()


def test_corrupt_or_expired_ledger_is_ignored(store, monkeypatch):
    budget = recovery_budget.Budget("o", "d", D)
    for _ in range(recovery_budget.MAX_UNCHANGED):
        budget.record("A", "same")
    monkeypatch.setattr(recovery_budget, "TTL_SECONDS", -1)
    assert not budget.exhausted()
    monkeypatch.undo()
    budget.path.write_text("{torn")
    budget.path.with_name(recovery_budget.MIRROR).write_text("{torn")  # Both copies lost.
    assert not budget.exhausted()


def test_repeated_claim_failure_stops_across_direct_and_background(client, monkeypatch):
    base = ai_draft(client)
    calls = failing_planner(monkeypatch, claim)
    first = client.post(base + "/render-pdf", json={"action": "generate"})
    assert first.status_code == 422 and first.json()["error"]["code"] == "PERFORMANCE_EVIDENCE_REQUIRED"
    assert len(calls) == 2  # One in-job regeneration.
    for _ in range(2):
        job = client.post(base + "/render-pdf/start", json={"action": "generate"}).json()
        result = wait_job(client, base, job["jobId"])
    assert result["error"]["code"] == "RECOVERY_EXHAUSTED"
    assert result["error"]["resumable"] is False and result["error"]["retryable"] is False
    assert len(calls) == recovery_budget.MAX_UNCHANGED
    routes._render_jobs.clear()  # Restart of the in-memory registry.
    state = client.get(base + "/render-pdf/jobs").json()
    assert state == {"job": None, "resumable": False, "recoveryExhausted": True}
    for body in ({}, {"force": True}, {"jobId": "fresh-id"}, {"style": "classic"}):
        again = client.post(base + "/render-pdf", json={"action": "generate", **body})
        assert again.json()["error"]["code"] == "RECOVERY_EXHAUSTED"
    assert len(calls) == recovery_budget.MAX_UNCHANGED
    assert client.put(base, json={"notes": "Focus on cost estimation."}).status_code == 200
    assert "recoveryExhausted" not in client.get(base + "/render-pdf/jobs").json()
    client.post(base + "/render-pdf", json={"action": "generate"})
    assert len(calls) > recovery_budget.MAX_UNCHANGED


def test_repeated_academic_failure_is_bounded(client, monkeypatch):
    base = ai_draft(client)
    calls = failing_planner(monkeypatch, lambda n: RecoverableAcademicError(f"Defect in [{n}]."))
    assert client.post(base + "/render-pdf", json={}).status_code == 503
    assert client.post(base + "/render-pdf", json={}).json()["error"]["code"] == "RECOVERY_EXHAUSTED"
    client.post(base + "/render-pdf", json={})
    assert len(calls) == recovery_budget.MAX_UNCHANGED


def test_outages_do_not_consume_budget(client, monkeypatch):
    base = ai_draft(client)
    calls = []

    async def down(*args, **kwargs):
        calls.append(1)
        raise ReliabilityError(FailureKind.RETRYABLE, "PROVIDER_UNAVAILABLE", "Down.", "Later.", 503)

    monkeypatch.setattr(routes, "_render_impl", down)
    for _ in range(recovery_budget.MAX_TOTAL + 1):
        assert client.post(base + "/render-pdf", json={}).status_code == 503
    assert len(calls) == recovery_budget.MAX_TOTAL + 1


def test_claim_regeneration_heals_in_one_submission(store, monkeypatch):
    budget = recovery_budget.Budget("o", "d", D)
    seen = []

    async def impl(*args):
        job = checkpoints.current.get()
        seen.append((job.get("validated_plan"), job.get("verified-research-v15:x")))
        if len(seen) == 1:
            job.put("verified-research-v15:x", {"ok": True})
            job.put("validated_plan", {"body": []})
            raise ReliabilityError(FailureKind.INVALID_INPUT, "PERFORMANCE_EVIDENCE_REQUIRED", "m", "a", 422)
        return {"ok": True}

    monkeypatch.setattr(routes, "_render_impl", impl)
    monkeypatch.setattr(routes, "_load_owned_draft", lambda *a: {})
    with checkpoints.scope(("o", "d", "j"), "k"):
        assert asyncio.run(routes._render_with_stage_recovery("o", "d", None, None, {}, budget=budget))
    assert seen[1] == (None, {"ok": True})

def test_required_student_data_is_not_regenerated(store):
    assert not recovery_budget.Budget('o', 'd', {**D, 'notes': 'Use only my own measurements.'}).take_regeneration()
