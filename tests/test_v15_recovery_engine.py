"""Failure classes, outage isolation and checkpoint fencing."""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

from portal import routes_assignments as routes
from portal.pdf_engine import checkpoints, planner, recovery_budget, recovery_engine as engine
from portal.pdf_engine.academic_plan import RecoverableAcademicError
from portal.reliability import FailureKind, ReliabilityError
from tests.test_v15_recovery_budget import D, ai_draft, failing_planner

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(checkpoints.db, "get_db_path", lambda: tmp_path / "t.db")
    return tmp_path


def outage(code):
    error = ValueError("service said no")
    error.provider_failure, error.provider_code = True, code
    return error


def academic(message, cause=None, code="ACADEMIC_VERIFICATION_INCOMPLETE"):
    error = ReliabilityError(FailureKind.RECOVERABLE, code, message, "Retry.", 503)
    error.__cause__ = cause
    return error


def run(budget):
    with checkpoints.scope(("o", "d", "j"), "k"):
        return asyncio.run(routes._render_with_stage_recovery("o", "d", None, None, {}, budget=budget))


def history(budget):
    return recovery_budget._load(budget.path).get(budget.key, {}).get("total", 0)


@pytest.mark.parametrize("code,exc,kind", [
    ("PROVIDER_LIMIT", academic("x", outage("AI_RATE_LIMIT")), engine.QUOTA),
    ("ACADEMIC_VERIFICATION_INCOMPLETE", academic("x", engine.carry(ValueError("y"), outage("AI_BUDGET_EXCEEDED"))), engine.QUOTA),
    ("ACADEMIC_VERIFICATION_INCOMPLETE", academic("x", engine.carry(ValueError("y"), outage("AI_HIGH_DEMAND"))), engine.TRANSPORT),
    ("ACADEMIC_VERIFICATION_INCOMPLETE", academic("Independent academic review is incomplete."), engine.INVALID_RESPONSE),
    ("ACADEMIC_VERIFICATION_INCOMPLETE", academic("Unsupported claim on page 3."), engine.ACADEMIC),
    ("PDF_EXPORT_INCOMPLETE", academic("x"), engine.RENDERING),
    ("TEMPLATE_FIELD_OVERFLOW", academic("x"), engine.OTHER),
])
def test_failure_classes(code, exc, kind):
    assert engine.classify(code, exc)[0] == kind


def test_swallowed_outage_counts_only_while_recent():
    state = engine.Attempt()
    incomplete = academic("The technical correctness check is incomplete.")
    state.failed("AI_RATE_LIMIT", "technical-check")
    state.succeeded("coherence-check")
    assert engine.classify("ACADEMIC_VERIFICATION_INCOMPLETE", incomplete, state)[0] == engine.QUOTA
    # A real defect found in the same pass remains an academic failure.
    assert engine.classify("ACADEMIC_VERIFICATION_INCOMPLETE", academic("Defect."), state)[0] == engine.ACADEMIC
    state.succeeded("technical-check")
    assert engine.classify("ACADEMIC_VERIFICATION_INCOMPLETE", incomplete, state)[0] == engine.INVALID_RESPONSE
    state.failed("AI_RATE_LIMIT", "optional")
    for _ in range(7):
        state.succeeded("writing")
    assert not state.unresolved()


def test_quota_during_review_keeps_budget_and_verified_work(client, monkeypatch):
    base = ai_draft(client)
    seen = []

    async def build(d, **kwargs):
        job = checkpoints.current.get()
        seen.append(job.get("verified-research-v15:fixture"))
        job.put("verified-research-v15:fixture", {"ok": True})
        engine.current.get().failed("AI_RATE_LIMIT", "technical-check")
        raise RecoverableAcademicError("The technical correctness check is incomplete.")

    monkeypatch.setattr(routes, "build_plan_async", build)
    for _ in range(recovery_budget.MAX_TOTAL + 1):
        response = client.post(base + "/render-pdf", json={})
        assert response.status_code == 429 and response.json()["error"]["code"] == "PROVIDER_LIMIT"
    assert len(seen) == recovery_budget.MAX_TOTAL + 1  # No in-job retry against exhausted quota.
    assert seen[0] is None and all(item == {"ok": True} for item in seen[1:])
    assert "recoveryExhausted" not in client.get(base + "/render-pdf/jobs").json()


def test_same_message_without_outage_is_budgeted(client, monkeypatch):
    base = ai_draft(client)
    calls = failing_planner(monkeypatch, lambda n: RecoverableAcademicError(
        "The technical correctness check is incomplete."))
    client.post(base + "/render-pdf", json={})
    assert client.post(base + "/render-pdf", json={}).json()["error"]["code"] == "RECOVERY_EXHAUSTED"
    assert len(calls) == recovery_budget.MAX_UNCHANGED


def drive(monkeypatch, steps):
    calls = []

    async def impl(*args):
        calls.append(1)
        return steps(len(calls), checkpoints.current.get())

    monkeypatch.setattr(routes, "_render_impl", impl)
    monkeypatch.setattr(routes, "_load_owned_draft", lambda *a: {})
    return calls


def test_transport_failure_recovers_in_one_submission(store, monkeypatch):
    budget = recovery_budget.Budget("o", "d", D)

    def steps(n, job):
        if n == 1:
            raise academic("x", engine.carry(ValueError("y"), outage("AI_TIMEOUT")))
        return {"ok": True}

    assert len(calls := drive(monkeypatch, steps)) == 0
    assert run(budget) == {"ok": True} and len(calls) == 2 and history(budget) == 0


def test_unchanged_academic_candidate_stops_early(store, monkeypatch):
    budget = recovery_budget.Budget("o", "d", D)
    with checkpoints.scope(("o", "d", "j"), "k"):
        checkpoints.current.get().put("validated_plan", {"body": ["same text"]})

    def steps(n, job):
        raise academic("Defect on page 4.")

    calls = drive(monkeypatch, steps)
    with pytest.raises(ReliabilityError):
        run(budget)
    assert len(calls) == 2


def test_changing_candidate_keeps_its_retries(store, monkeypatch):
    budget = recovery_budget.Budget("o", "d", D)

    def steps(n, job):
        job.put("validated_plan", {"body": [f"text {n}"]})
        if n < 3:
            raise academic("Defect on page 4.")
        return {"ok": True}

    calls = drive(monkeypatch, steps)
    assert run(budget) and len(calls) == 3


def test_cancellation_is_not_retried_or_counted(store, monkeypatch):
    budget = recovery_budget.Budget("o", "d", D)

    def steps(n, job):
        raise asyncio.CancelledError()

    calls = drive(monkeypatch, steps)
    with pytest.raises(asyncio.CancelledError):
        run(budget)
    assert len(calls) == 1 and history(budget) == 0


def test_shared_backoff_and_idempotent_records(store):
    shared = {"backoff": 0.0}
    assert engine.Attempt(shared).allow_backoff(engine.MAX_SHARED_BACKOFF - 1)
    assert not engine.Attempt(shared).allow_backoff(2)
    budget = recovery_budget.Budget("o", "d", D)
    budget.record("A", "c", token="t1")
    budget.record("A", "c", token="t1")
    assert history(budget) == 1
    budget.record("A", "c", token="t2")
    assert history(budget) == 2


def test_planner_reports_outages_to_the_attempt(monkeypatch):
    async def down(*args):
        raise outage("AI_RATE_LIMIT")

    async def up(*args):
        return {"ok": True}

    with engine.attempt() as state:
        monkeypatch.setattr(planner, "_provider_call", down)
        with pytest.raises(ValueError):
            asyncio.run(planner.provider_call("Judge.", {}))
        assert state.unresolved() == "AI_RATE_LIMIT"
        monkeypatch.setattr(planner, "_provider_call", up)
        asyncio.run(planner.provider_call("Judge.", {}))
        assert not state.unresolved()


def other_process(store, body):
    code = ("import sys; from portal.pdf_engine import checkpoints as c;"
            "c.db.get_db_path=lambda: sys.argv[1];" + body)
    return subprocess.run([sys.executable, "-c", code, str(store / "t.db")], capture_output=True,
                          text=True, cwd=ROOT, check=True).stdout.strip()


def test_restart_resumes_and_fences_the_stale_worker(store):
    old = checkpoints.Job(("o", "d", "j"), "k")
    old.put("research", "verified")
    assert old.active()
    out = other_process(store, "j=c.Job(('o','d','j'),'k'); print(j.get('research')); j.put('plan','newer work')")
    assert out == "verified"
    assert not old.active()
    old.put("plan", "stale")
    old.complete()
    assert checkpoints.Job(("o", "d", "j"), "k").get("plan") == "newer work"


def test_corrupt_entries_are_dropped_and_intact_ones_kept(store):
    job = checkpoints.Job(("o", "d", "j"), "k")
    job.put("good", "kept")
    job.put("bad", "original")
    state = json.loads(job.path.read_text())
    state["outputs"]["bad"][1] = "tampered"
    state["outputs"]["torn"] = 7
    job.path.write_text(json.dumps(state))
    again = checkpoints.Job(("o", "d", "j"), "k")
    assert list(again.data) == ["good"]
    job.path.write_text("{torn")
    assert checkpoints.Job(("o", "d", "j"), "k").data == {}


def test_state_is_bound_to_owner_job_and_input(store):
    job = checkpoints.Job(("o", "d", "j"), "k")
    job.put("research", "private")
    assert checkpoints.Job(("o", "d", "j"), "other input").data == {}
    target = checkpoints.Job(("intruder", "d", "j"), "k").path
    target.write_bytes(job.path.read_bytes())
    assert checkpoints.Job(("intruder", "d", "j"), "k").data == {}
    assert checkpoints.Job(("o", "d", "j"), "k").get("research") == "private"

    budget = recovery_budget.Budget("o", "d", D)
    for _ in range(recovery_budget.MAX_UNCHANGED):
        budget.record("A", "c")
    foreign = recovery_budget.Budget("intruder", "d", D)
    foreign.path.write_bytes(budget.path.read_bytes())
    assert budget.exhausted() and not foreign.exhausted()


def test_job_metrics_are_logged_without_content(client, monkeypatch, caplog):
    import logging
    from portal import job_metrics

    base = ai_draft(client)

    async def build(d, **kwargs):
        job_metrics.record_call(429, stage="writing", provider="gemini")
        raise engine.carry(RecoverableAcademicError("Stopped."), outage("AI_BUDGET_EXCEEDED"))

    monkeypatch.setattr(routes, "build_plan_async", build)
    with caplog.at_level(logging.INFO, logger=routes.__name__):
        assert client.post(base + "/render-pdf", json={}).status_code == 429
    line = next(r.getMessage() for r in caplog.records if "Assignment job metrics" in r.getMessage())
    data = json.loads(line.split("metrics ", 1)[1])
    assert data["outcome"] == "PROVIDER_LIMIT" and data["calls"]["total"] == 1
    assert data["stages"]["pipeline-pass"]["runs"] == 1 and "generation" in data["preflight"]
    assert "Query planning" not in line

@pytest.mark.parametrize("make,calls,code", [
    (lambda: outage("AI_RATE_LIMIT"), 1, "AI_RATE_LIMIT"),
    (lambda: outage("AI_INVALID_SCHEMA"), 3, ""),
    (lambda: ValueError("bad plan"), 3, ""),
    (lambda: asyncio.TimeoutError(), 3, "AI_TIMEOUT"),
])
def test_planning_outage_spends_no_correction_attempts(make, calls, code):
    from portal.pdf_engine import academic_plan

    seen = []

    async def call(prompt, payload):
        seen.append(prompt)
        raise make()

    d = {"kind": "mini", "input": "Design of a truss bridge", "notes": ""}
    with pytest.raises(ValueError) as caught:
        asyncio.run(academic_plan.create(d, [(0, 0, 1)], {"disciplines": ["quantitative"]}, {"entries": []},
                                         call, {0: ["Overview"]}, [], ["Intro"]))
    assert len(seen) == calls and engine.provider_code(caught.value) == code