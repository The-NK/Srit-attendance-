"""Preflight LOOP: nested causes, defect fingerprints, cycles across restart and nested limits."""

import asyncio
import json
import math
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from portal import routes_assignments as routes
from portal.pdf_engine import academic_plan, checkpoints, recovery_budget as rb, recovery_engine as engine, recurrence
from portal.reliability import ReliabilityError
from tests.test_v15_recovery_budget import D, ai_draft, failing_planner
from tests.test_v15_recovery_engine import academic, drive, history, outage, run

ROOT = Path(__file__).resolve().parent.parent
CODE = "ACADEMIC_VERIFICATION_INCOMPLETE"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(checkpoints.db, "get_db_path", lambda: tmp_path / "t.db")
    return tmp_path


def wrap(outer, inner, implicit=False):
    if implicit:
        outer.__context__ = inner
    else:
        outer.__cause__ = inner
    return outer


def marked(defects, message="The report did not pass independent academic review."):
    cause = academic_plan.RecoverableAcademicError(message)
    cause.defects = list(defects)
    return academic("x", cause)


def test_production_pipeline_is_selected():
    assert academic_plan.enabled()


# ---------------------------------------------------------------- classification

@pytest.mark.parametrize("make,kind,upstream", [
    (lambda: academic("x", ExceptionGroup("g", [ValueError("a"), outage("AI_RATE_LIMIT")])), engine.QUOTA, "AI_RATE_LIMIT"),
    (lambda: academic("x", wrap(outage("AI_INVALID_SCHEMA"), wrap(RuntimeError("mid"), outage("AI_TIMEOUT")))),
     engine.TRANSPORT, "AI_TIMEOUT"),
    (lambda: academic("x", wrap(ValueError("could not be fitted"), asyncio.TimeoutError())), engine.TRANSPORT, "AI_TIMEOUT"),
    (lambda: academic("x", wrap(ValueError("w"), ConnectionResetError())), engine.TRANSPORT, "AI_NETWORK"),
    (lambda: academic("x", ValueError("Gemini models are temporarily unavailable. The next retry window opens in 6 seconds.")),
     engine.TRANSPORT, "AI_HIGH_DEMAND"),
    (lambda: academic("x", ValueError("Every configured Gemini key has used its daily quota. Quotas reset at midnight.")),
     engine.QUOTA, "AI_RATE_LIMIT"),
])
def test_true_cause_survives_nesting(make, kind, upstream):
    assert engine.classify(CODE, make()) == (kind, upstream)


@pytest.mark.parametrize("message", [
    "The whole-report review is incomplete. Your work is saved; retry to continue.",
    "Independent academic review did not cover every section. Retry to continue.",
    "Foundational equation review is incomplete.",
])
def test_every_incomplete_review_is_an_invalid_response(message):
    assert engine.classify(CODE, academic(message))[0] == engine.INVALID_RESPONSE


def test_generator_defects_stay_academic():
    assert engine.classify(CODE, academic("x", ValueError("The timeout value in the code is wrong.")))[0] == engine.ACADEMIC
    quoted = "The report did not pass independent academic review. Page 3: Gemini models are temporarily unavailable."
    assert engine.classify(CODE, academic("x", ValueError(quoted)))[0] == engine.ACADEMIC
    hidden = ValueError("bad plan")
    hidden.__context__, hidden.__suppress_context__ = outage("AI_TIMEOUT"), True
    assert engine.classify(CODE, academic("x", hidden))[0] == engine.ACADEMIC


def test_grouped_outage_reaches_the_route_without_spending_budget(client, monkeypatch):
    base = ai_draft(client)
    calls = failing_planner(monkeypatch, lambda n: wrap(
        academic_plan.RecoverableAcademicError("Stopped."), ExceptionGroup("g", [outage("AI_RATE_LIMIT")])))
    response = client.post(base + "/render-pdf", json={})
    assert response.status_code == 429 and response.json()["error"]["code"] == "PROVIDER_LIMIT" and len(calls) == 1


def test_malformed_reply_at_the_route_is_budgeted(client, monkeypatch):
    base = ai_draft(client)
    calls = failing_planner(monkeypatch, lambda n: outage("AI_INVALID_SCHEMA"))
    codes = [client.post(base + "/render-pdf", json={}).json()["error"]["code"] for _ in range(rb.MAX_UNCHANGED + 2)]
    assert codes[0] == "PROVIDER_RESPONSE_INVALID" and codes[-1] == "RECOVERY_EXHAUSTED"
    assert len(calls) == rb.MAX_UNCHANGED


def test_fine_grained_causes():
    import sqlite3
    cases = [
        (CODE, academic("x", ValueError("Defect.")), "invalid_generation"),
        ("PERFORMANCE_EVIDENCE_REQUIRED", academic("x"), "missing_evidence"),
        ("GENERATED_CODE_REPAIR_INCOMPLETE", academic("x"), "code_defect"),
        ("PDF_EXPORT_INCOMPLETE", academic("x"), "renderer_crash"),
        (CODE, academic("x", ValueError("Content on page 4 is too long.")), "repairable_layout"),
        (CODE, academic("x", ValueError("Independent academic review is incomplete. s5.0: failed review has no critical or major finding")),
         "reviewer_inconsistency"),
        (CODE, academic("x", outage("AI_INVALID_SCHEMA")), "malformed_output"),
        (CODE, academic("x", outage("AI_NETWORK")), "transport"),
        (CODE, academic("x", outage("AI_RATE_LIMIT")), "provider_quota"),
        (CODE, academic("x", outage("AI_BUDGET_EXCEEDED")), "local_budget"),
        ("TEMPLATE_FIELD_OVERFLOW", academic("x"), "invalid_input"),
        ("", wrap(RuntimeError("w"), sqlite3.OperationalError("locked")), "storage"),
        ("", wrap(RuntimeError("w"), asyncio.CancelledError()), "cancellation"),
        ("", RuntimeError("bug"), "unknown"),
    ]
    assert [engine.cause(c, e) for c, e, _ in cases] == [want for *_, want in cases]
    from portal import incidents
    assert set(engine.CAUSES) <= incidents.CAUSES


# ---------------------------------------------------------------- fingerprints

@pytest.mark.parametrize("a,b", [
    ("Offset is -5 units", "Offset is 5 units"),
    ("Offset is −5 units", "Offset is +5 units"),
    ("Share is 40%", "Share is 40"),
    ("Cost is $40", "Cost is 40"),
    ("Rate is 3 km/h", "Rate is 3 km h"),
    ("Load x < 5", "Load x > 5"),
    ("Area is 4 m^2", "Area is 4 m 2"),
    ("The valve is open", "The valve is not open"),
    ("Delay is 5 ms", "Delay is 5 s"),
])
def test_meaning_changes_the_fingerprint(a, b):
    assert rb.normalize(a) != rb.normalize(b)


@pytest.mark.parametrize("a,b", [
    ("The valve isn't open [1].", "the valve is not open [4, 5]"),
    ("Offset is −5 units.", "offset is -5 units"),
    ("Share is 40 %", "share is 40%"),
    ("“Quoted”  text, here!", '"quoted" text here'),
    ("Rate is 3 km / h", "rate is 3 km/h"),
])
def test_cosmetic_edits_keep_the_fingerprint(a, b):
    assert rb.normalize(a) == rb.normalize(b)


def test_content_state_ignores_key_order_and_keeps_signs(store):
    job = checkpoints.Job(("o", "d", "j"), "k")

    def state(body):
        job.put("validated_plan", {"body": body})
        return rb.content_state(job)
    assert state([{"a": "x is 5", "b": 2}]) == state([{"b": 2, "a": "X is 5."}])
    assert state([{"a": -5}]) != state([{"a": 5}])
    assert state(["x is -5"]) != state(["x is 5"])


def test_defect_fingerprint_covers_each_component():
    base = dict(location="3. Method", claim="Flow is 5 m/s [1].", evidence="doi:10.1/a", invariant="unsupported", unit="m/s")
    one = recurrence.fingerprint(**base)
    assert one == recurrence.fingerprint(**dict(base, location="4. Method", claim="flow is 5 m/s [7]"))
    for change in (dict(location="Results"), dict(claim="Flow is -5 m/s."), dict(claim="Flow is not 5 m/s."),
                   dict(evidence="doi:10.1/b"), dict(invariant="contradiction"), dict(unit="km/s")):
        assert one != recurrence.fingerprint(**dict(base, **change))


def finding(proof, block, message="The cited source does not establish this."):
    return dict(category="unsupported claim", section="Method", block=block, evidence=proof, message=message)


@pytest.mark.parametrize("other", [
    "The turbine rotor output changes by -12 kW under steady load.",
    "The turbine rotor output does not change by 12 kW under steady load.",
    "The turbine rotor output changes by 12 MW under steady load.",
])
def test_similar_wording_with_other_meaning_is_another_defect(other):
    a = finding("The turbine rotor output changes by 12 kW under steady load.", "1.1")
    assert not recurrence.same(a, finding(other, "1.4"))
    assert recurrence.same(a, finding("Under steady load the turbine rotor output changes by 12 kW.", "1.4"))


# ---------------------------------------------------------------- cycles

def sequence(monkeypatch, steps):
    def step(n, job):
        defects, text = steps[min(n, len(steps)) - 1]
        job.put("validated_plan", {"body": [text]})
        raise marked(defects, f"Wording {n} {text}")
    return drive(monkeypatch, step)


def test_same_defect_after_restart_gets_no_further_passes(store, monkeypatch):
    calls = sequence(monkeypatch, [(["citation@method"], f"text {i}") for i in range(9)])
    with pytest.raises(ReliabilityError):
        run(rb.Budget("o", "d", D))
    assert len(calls) == 2
    again = rb.Budget("o", "d", D)  # A new process reads the same ledger.
    with pytest.raises(ReliabilityError):
        run(again)
    assert len(calls) == 3 and history(again) == 3


def test_cycle_split_across_a_restart_is_detected(store, monkeypatch):
    budget = rb.Budget("o", "d", D)
    budget.remember(["citation@method"], "c1")
    budget.remember(["repetition@scope"], "c2")
    calls = sequence(monkeypatch, [(["citation@method"], "back again"), (["gap@scope"], "other")])
    with pytest.raises(ReliabilityError):
        run(rb.Budget("o", "d", D))
    assert len(calls) == 1


def test_new_defect_after_restart_keeps_its_recovery(store, monkeypatch):
    rb.Budget("o", "d", D).remember(["citation@method"], "c1")
    calls = sequence(monkeypatch, [(["gap@scope"], "one"), (["layout@scope"], "two"), (["code@scope"], "three")])
    with pytest.raises(ReliabilityError):
        run(rb.Budget("o", "d", D))
    assert len(calls) == 3


def test_content_cycle_across_restart(store, monkeypatch):
    def fail(texts):
        def step(n, job):
            job.put("validated_plan", {"body": [texts[min(n, len(texts)) - 1]]})
            raise academic("x", ValueError("The same defect."))
        return drive(monkeypatch, step)
    budget = rb.Budget("o", "d", D)
    fail(["alpha", "beta", "gamma"])
    with pytest.raises(ReliabilityError):
        run(budget)
    calls = fail(["alpha", "delta", "epsilon"])
    with pytest.raises(ReliabilityError):
        run(rb.Budget("o", "d", D))
    assert len(calls) == 1


def test_paraphrased_unmarked_failure_across_restart(store, monkeypatch):
    first = "The turbine rotor efficiency claim lacks supporting measurements from the cited manufacturer."
    second = "Claim about turbine rotor efficiency lacks supporting measurements in the cited manufacturer source."

    def fail(message, tag):
        def step(n, job):
            job.put("validated_plan", {"body": [f"{tag} {n}"]})
            raise academic("x", ValueError(message))
        return drive(monkeypatch, step)
    fail(first, "a")
    with pytest.raises(ReliabilityError):
        run(rb.Budget("o", "d", D))
    calls = fail(second, "b")
    with pytest.raises(ReliabilityError):
        run(rb.Budget("o", "d", D))
    assert len(calls) == 1
    calls = fail("The bibliography lists an author whose surname is misspelled throughout.", "c")
    with pytest.raises(ReliabilityError):
        run(rb.Budget("o", "d", D))
    assert len(calls) == 3
    assert "turbine" not in rb.Budget("o", "d", D).path.read_text()


def test_cycle_memory_survives_a_real_process(store):
    rb.Budget("o", "d", D).remember(["citation@method"], "c1")
    code = ("import sys; from portal.pdf_engine import checkpoints, recovery_budget as r;"
            "checkpoints.db.get_db_path=lambda: sys.argv[1];"
            f"print(r.Budget('o','d',{D!r}).cycled(['citation@method'], 'c9'))")
    out = subprocess.run([sys.executable, "-c", code, str(store / "t.db")], capture_output=True, text=True,
                         cwd=ROOT, check=True)
    assert out.stdout.strip() == "True"


# ---------------------------------------------------------------- limits

def test_recovery_limit_is_one_value_and_bounds_the_loop(store, monkeypatch):
    assert routes._MAX_GENERATOR_RECOVERIES == engine.MAX_RECOVERIES == 2
    monkeypatch.setattr(engine, "MAX_RECOVERIES", 1)

    def step(n, job):
        raise academic("x", code="PDF_EXPORT_INCOMPLETE")
    calls = drive(monkeypatch, step)
    with pytest.raises(ReliabilityError):
        run(None)
    assert len(calls) == 2


def test_backoff_boundaries():
    state = engine.Attempt()
    assert not state.allow_backoff(-10) and not state.allow_backoff(math.nan)
    assert state.allow_backoff(engine.MAX_SHARED_BACKOFF)
    assert not state.allow_backoff(0.001)


def test_concurrent_backoff_cannot_exceed_the_allowance():
    shared, gate, granted = {"backoff": 0.0}, threading.Barrier(16), []

    def take():
        gate.wait()
        for _ in range(200):
            if engine.Attempt(shared).allow_backoff(0.5):
                granted.append(0.5)
    threads = [threading.Thread(target=take) for _ in range(16)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(granted) == shared["backoff"] == engine.MAX_SHARED_BACKOFF


def test_backoff_never_outlives_its_enclosing_deadline(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(engine, "clock", lambda: now[0])
    with engine.attempt(engine.shared_limits()) as state:
        with engine.deadline(130.0):
            with engine.deadline(500.0):  # An inner allowance cannot extend the outer one.
                assert state.allow_backoff(29.0)
                assert not state.allow_backoff(30.0)
                now[0] = 131.0
                assert not state.allow_backoff(0.0)
        assert state.allow_backoff(10.0)
        now[0] = 100.0 + engine.JOB_DEADLINE - 5
        assert not state.allow_backoff(5.0) and state.allow_backoff(4.0)


@pytest.mark.parametrize("elapsed,passes", [(-0.001, 3), (0.0, 1), (0.001, 1)])
def test_no_recovery_pass_starts_after_the_job_deadline(store, monkeypatch, elapsed, passes):
    now = [0.0]
    monkeypatch.setattr(engine, "clock", lambda: now[0])

    def step(n, job):
        now[0] = engine.JOB_DEADLINE + elapsed
        raise academic("x", code="PDF_EXPORT_INCOMPLETE")
    calls = drive(monkeypatch, step)
    with pytest.raises(ReliabilityError):
        run(None)
    assert len(calls) == passes


def test_expired_deadline_keeps_the_regeneration(store, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(engine, "clock", lambda: now[0])

    def step(n, job):
        now[0] = engine.JOB_DEADLINE
        raise academic("x", code="PERFORMANCE_EVIDENCE_REQUIRED")
    drive(monkeypatch, step)
    budget = rb.Budget("o", "d", D)
    with pytest.raises(ReliabilityError):
        run(budget)
    assert budget.take_regeneration()


# ---------------------------------------------------------------- persisted budget

def test_late_duplicate_token_is_counted_once(store):
    budget = rb.Budget("o", "d", D)
    for token in ("t1", "t2", "t1"):
        budget.record("A", "c", token=token)
    assert history(budget) == 2


def test_rotating_inputs_cannot_evict_an_exhausted_budget(store):
    budget = rb.Budget("o", "d", D)
    for _ in range(rb.MAX_UNCHANGED):
        budget.record("A", "c")
    for i in range(rb.MAX_INPUTS + 2):
        rb.Budget("o", "d", {**D, "notes": f"variant {i}"}).record("B", "c")
    assert budget.exhausted()


def test_concurrent_records_are_all_counted(store):
    gate = threading.Barrier(8)

    def take(i):
        gate.wait()
        rb.Budget("o", "d", D).record(f"s{i}", "c", token=f"t{i}")
    threads = [threading.Thread(target=take, args=(i,)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert history(rb.Budget("o", "d", D)) == 8


def test_only_one_concurrent_fresh_start(store):
    rb.Budget("o", "d", D).stop("A")
    gate, won = threading.Barrier(8), []

    def take():
        gate.wait()
        won.append(rb.Budget("o", "d", D).take_fresh_start())
    threads = [threading.Thread(target=take) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert won.count(True) == 1


def test_records_from_two_processes_are_all_counted(store):
    code = ("import sys; from portal.pdf_engine import checkpoints, recovery_budget as r;"
            "checkpoints.db.get_db_path=lambda: sys.argv[1]; r.MAX_TOTAL=1000; r.MAX_HISTORY=1000;"
            f"b=r.Budget('o','d',{D!r}); [b.record(sys.argv[2]+str(i),'c') for i in range(25)]")
    procs = [subprocess.Popen([sys.executable, "-c", code, str(store / "t.db"), tag], cwd=ROOT) for tag in "ab"]
    assert [p.wait(60) for p in procs] == [0, 0]
    assert history(rb.Budget("o", "d", D)) == 50


def test_budget_survives_storage_failure_within_the_process(store, monkeypatch):
    budget = rb.Budget("o", "d", D)

    def full(*args):
        raise OSError("no space")
    with monkeypatch.context() as m:
        m.setattr(rb, "atomic_write", full)
        for _ in range(rb.MAX_UNCHANGED):
            budget.record("A", "c")
        assert budget.exhausted()
    budget.record("B", "c")
    assert json.loads(budget.path.read_text())["body"]["inputs"][budget.key]["exhausted"]
