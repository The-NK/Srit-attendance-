"""Preflight follow-up: review history across repairs, the V15 review gate, late cancellation, deadlines."""

import asyncio
import copy
import threading

import pytest

from portal import routes_assignments as routes
from portal.pdf_engine import (academic_plan, checkpoints, evidence, independent_review as review,
                               performance_recovery, publication, recovery_budget as rb, recovery_engine as engine,
                               recurrence, research_expansion, scorecard, subject_review)
from scripts import bench_critical_path as bench
from tests import test_v15_integration as integration
from tests.test_report_reliability import wait_job
from tests.test_v15_critical_path import Transport
from tests.test_v15_grounded_repair import job
from tests.test_v15_preflight_lifecycle import Gate, flow, store  # noqa: F401
from tests.test_v15_recovery_budget import D, claim
from tests.test_v15_recovery_engine import academic, drive


def text(plan):
    return plan["body"][0][2][0][1]


def edited(plan, value):
    plan = copy.deepcopy(plan)
    plan["body"][0][2][0][1] = value
    return plan


def pending(plan, **extra):
    return dict(dict(plan=plan, findings=[{"message": "old"}], history=[dict(attempt=0, findings=[])],
                     removed=["Withdrawn."], failedRuns=1, layoutPending=False, baseline={"1": 80}), **extra)


def seed(flow, **extra):
    """Leave a saved plan and a failed review draft behind, as an interrupted generation does."""
    held = {}

    async def fail(plan):
        held["plan"], held["draft"] = copy.deepcopy(plan), edited(plan, "Corrected draft text.")
        checkpoints.current.get().put(review.PENDING_REVIEW, pending(held["draft"], **extra))
        error = ValueError("down")
        error.provider_failure, error.provider_code = True, "AI_RATE_LIMIT"
        raise error
    flow.review_hook = fail
    assert flow.generate().status_code == 429

    async def observe(plan):
        held["seen"] = (copy.deepcopy(plan), checkpoints.current.get().get(review.PENDING_REVIEW))
    flow.review_hook = observe
    return held


def kept(held, value):
    plan, record = held["seen"]
    assert text(plan) == value
    assert record and record["failedRuns"] == 1 and record["history"] and record["removed"] == ["Withdrawn."]
    assert review.content_digest(record["plan"]) == review.content_digest(plan)
    return record


# ---------------------------------------------------------------- commit_repair

def test_repair_keeps_review_history_for_the_real_reviewer(monkeypatch):
    monkeypatch.setattr(review, "deterministic", lambda *a, **k: [])
    plan, d = bench.fixture(13)
    keys = [k for k in review._prose(plan) if not k.startswith(("0.", "5."))]
    with job() as saved:
        saved.put(review.PENDING_REVIEW, dict(plan=plan, findings=[], history=[dict(attempt=0, findings=[])],
                                              failedRuns=0))
        repaired = copy.deepcopy(plan)
        block = next(b for b in repaired["body"][-1][2] if b[0] == "p")
        block[1] += " The same reasoning holds here."
        saved.put(review.PASSED_REVIEW, {"contentHash": "stale"})
        saved.commit_repair(repaired)
        assert saved.get(review.PASSED_REVIEW) is None
        model = bench.Model(repaired, keys[:1], down=lambda name, m: name == "rewrite")
        with pytest.raises(ValueError):
            asyncio.run(review.enforce(review.review_input(repaired, saved), d, Transport(model), grounded=True))
        assert saved.get(review.PENDING_REVIEW)["failedRuns"] == 1


def test_record_without_history_is_still_dropped(store):
    saved = checkpoints.Job("j", "k")
    plan = {"body": [["A", "", [["p", "x"]]]]}
    saved.put(review.PENDING_REVIEW, dict(plan=plan, findings=[], history=[], failedRuns=0))
    saved.commit_repair(plan)
    assert saved.get(review.PENDING_REVIEW) is None


def test_healing_the_review_draft_keeps_its_history(flow, monkeypatch):
    held = seed(flow)

    def heal(plan, notes, **kw):
        if text(plan) != "Corrected draft text.":
            return False
        plan["body"][0][2][0][1] = "Healed draft text."
        return True
    monkeypatch.setattr(performance_recovery, "recover_generated_performance", heal)
    assert flow.generate().status_code == 200
    assert kept(held, "Healed draft text.")["findings"] == []


def test_healing_the_base_plan_keeps_the_review_draft(flow, monkeypatch):
    held = seed(flow)

    def check(plan):
        if text(plan) == "Body text.":
            raise claim()

    def heal(plan, notes, **kw):
        if text(plan) != "Body text.":
            return False
        plan["body"][0][2][0][1] = "Healed base text."
        return True
    monkeypatch.setattr(routes, "check_performance", check)
    monkeypatch.setattr(performance_recovery, "recover_generated_performance", heal)
    assert flow.generate().status_code == 200
    assert kept(held, "Corrected draft text.")["layoutPending"]


def test_layout_repair_of_the_base_plan_keeps_the_review_draft(flow, monkeypatch):
    held, calls = seed(flow), []

    def render():
        if not calls:
            calls.append(1)
            raise routes._QualityAuditError([("modern", "Page 3: overflow in body")])

    async def recover(d, plan, *a, **k):
        plan["body"][0][2][0][1] = "Fitted base text."
        return True
    flow.render_hook = render
    monkeypatch.setattr(routes, "_recover_generated_layout", recover)
    assert flow.generate().status_code == 200
    assert kept(held, "Corrected draft text.")["layoutPending"]


@pytest.mark.parametrize("repairable", [True, False])
def test_claim_repair_of_the_base_plan_keeps_history(flow, monkeypatch, repairable):
    held, calls = seed(flow), []

    def render():
        if not calls:
            calls.append(1)
            raise claim()

    async def repair(d, plan):
        if text(plan) == "Body text.":
            return edited(plan, "Repaired base text.")
        if not repairable:
            raise claim()
        return edited(plan, "Repaired draft text.")
    flow.render_hook = render
    monkeypatch.setattr(routes, "_repair_generated_claims", repair)
    assert flow.generate().status_code == 200
    kept(held, "Repaired draft text." if repairable else "Repaired base text.")


def test_repair_inside_review_keeps_history_for_a_resume(flow, monkeypatch):
    held = seed(flow)
    after = []

    async def recover(d, plan, *a, **k):
        plan["body"][0][2][0][1] = "Fitted draft text."
        return True

    async def enforce(plan, d, call, rerender=None, **kw):
        def render():
            flow.render_hook = None
            raise routes._QualityAuditError([("modern", "Page 3: overflow in body")])
        flow.render_hook = render
        candidate = await rerender(edited(plan, "Candidate text."))
        after.append((copy.deepcopy(candidate), checkpoints.current.get().get(review.PENDING_REVIEW)))
        error = ValueError("down")
        error.provider_failure, error.provider_code = True, "AI_RATE_LIMIT"
        raise error
    monkeypatch.setattr(routes, "_recover_generated_layout", recover)
    monkeypatch.setattr(review, "enforce", enforce)
    assert flow.generate().status_code == 429
    held["seen"] = after[0]
    assert kept(held, "Fitted draft text.")["layoutPending"]


# ---------------------------------------------------------------- V15 review gate

def legacy(monkeypatch):
    calls = []

    async def incomplete(*a, **k):
        calls.append(1)
        raise ValueError("incomplete")
    monkeypatch.setattr(subject_review, "review", incomplete)
    monkeypatch.setattr(subject_review, "inventory", lambda plan: ({}, {}))
    return calls


def without_contract(monkeypatch, how):
    real = routes.build_plan_async

    async def build(d, **kw):
        plan = await real(d, **kw)
        if how == "missing":
            plan.pop("evidenceContract")
        elif how == "forged":
            plan["evidenceContract"]["signature"] = "0" * 64
        else:
            plan["evidenceContract"] = evidence.seal(evidence.build_contract(d))
        return plan
    monkeypatch.setattr(routes, "build_plan_async", build)
    return real


@pytest.mark.parametrize("how", ["missing", "forged", "legacy"])
def test_v15_generation_without_a_trusted_contract_fails_closed(flow, monkeypatch, how):
    calls = legacy(monkeypatch)
    without_contract(monkeypatch, how)
    response = flow.generate()
    assert response.status_code == 503 and not calls and not flow.published()
    assert response.json()["error"]["code"] == "ACADEMIC_VERIFICATION_INCOMPLETE"


def test_plan_saved_before_v15_is_rebuilt(flow, monkeypatch):
    calls = legacy(monkeypatch)
    real = without_contract(monkeypatch, "legacy")
    monkeypatch.setenv("SRIT_ACADEMIC_PIPELINE", "0")
    flow.legacy = True

    def stop():
        raise RuntimeError("interrupted")
    flow.render_hook = stop
    assert flow.generate().status_code == 500 and flow.builds == 1
    flow.render_hook = None
    monkeypatch.setenv("SRIT_ACADEMIC_PIPELINE", "1")
    monkeypatch.setattr(routes, "build_plan_async", real)
    response = flow.generate()
    assert response.status_code == 200, response.text
    assert not calls and flow.builds == 2 and flow.reviews == 1
    assert response.json()["qa"]["academicReview"]["status"] == "passed"


def test_cli_resume_refuses_a_plan_without_a_contract(store, monkeypatch):
    import json
    from portal.pdf_engine import resume

    async def nothing():
        return None

    async def build(d):
        return {"title": "T", "body": [["Intro", "", [["p", "Body."]]]], "refs": []}
    monkeypatch.setattr(resume, "refresh_models", nothing)
    monkeypatch.setattr(resume, "build_plan_async", build)
    monkeypatch.setattr(resume, "_render_binaries_sync", lambda d, p, styles, t: ({s: b"%PDF-x" for s in styles},))
    source = store / "in.json"
    source.write_text(json.dumps({"source": "ai", "input": "x", "kind": "caseStudy", "pages": 9}))
    monkeypatch.setattr("sys.argv", ["resume", str(source), "--job-id", "cli", "--output", str(store / "out")])
    with pytest.raises(ValueError, match="evidence"):
        asyncio.run(resume.main())
    assert not (store / "out").exists()


# ---------------------------------------------------------------- fingerprints

def test_defect_keys_already_catch_every_cycle_a_fingerprint_would():
    a = dict(section="Method", category="unsupported claim", block="1.1", evidence="Flow rose by 12 m/s [1].",
             message="The claim is unsupported.")
    variants = [dict(a, evidence="flow rose by 12 m/s [3]", block="2.4"),
                dict(a, evidence="The measured flow increased 12 m/s.", block="2.4"),
                dict(a, message="No source supports this.", category="citation")]
    mark = lambda f: recurrence.fingerprint(f["section"], f["evidence"], "", f["category"])
    assert mark(a) == mark(variants[0])
    for other in variants:
        assert recurrence.futile(recurrence.keys([other]), [recurrence.keys([a])])
    # Production ledgers always take the path that reports these keys.
    assert research_expansion.applicable({"officialRank": 1, "entries": []})


# ---------------------------------------------------------------- approval and cancellation

def test_real_approval_survives_rerender(client, monkeypatch):
    seen, post = [], client.post

    def spy(url, **kw):
        response = post(url, **kw)
        if url.endswith("/render-pdf") and response.status_code == 200:
            seen.append((url, response.json()))
        return response
    monkeypatch.setattr(client, "post", spy)
    integration.test_default_pipeline_plans_reviews_and_renders(client, monkeypatch, "caseStudy", 6, "")
    url, first = seen[0]
    again = post(url, json={"action": "rerender", "style": "modern"})
    assert again.status_code == 200, again.text
    verdict = again.json()["qa"]["academicReview"]
    assert verdict["status"] == "passed"
    assert verdict["contentHash"] == first["qa"]["academicReview"]["contentHash"]


@pytest.mark.parametrize("where", ["scoring", "inline-pages"])
def test_cancel_after_storage_withdraws_the_render(flow, monkeypatch, where):
    gate = Gate()
    if where == "scoring":
        monkeypatch.setattr(scorecard, "assess", lambda *a, **k: gate.hold() or {})
        body = {}
    else:
        monkeypatch.setattr(routes, "rasterize_pdf_pages", lambda data: gate.hold() or [])
        body = {"includeInlinePages": True}
    started = flow.start(**body).json()["jobId"]
    assert gate.reached.wait(10) and len(flow.published()) == 1
    threading.Timer(0.05, gate.opened.set).start()
    assert flow.cancel(started).json()["status"] == "canceled"
    gate.opened.set()
    assert flow.poll(started)["status"] == "canceled" and not flow.published()


def test_swallowed_cancel_after_storage_withdraws_the_render(flow, monkeypatch):
    real = routes._render_impl

    async def late(*args):
        result = await real(*args)
        asyncio.current_task().cancel()
        return result
    monkeypatch.setattr(routes, "_render_impl", late)
    started = flow.start().json()["jobId"]
    assert wait_job(flow.client, flow.base, started)["status"] == "canceled" and not flow.published()


# ---------------------------------------------------------------- job deadline

def timed(monkeypatch, pages, elapsed, make):
    now = [0.0]
    monkeypatch.setattr(engine, "clock", lambda: now[0])

    def step(n, saved):
        now[0] = elapsed
        raise make()
    calls = drive(monkeypatch, step)
    budget = rb.Budget("o", "d", D)
    with checkpoints.scope(("o", "d", "j"), "k"):
        with pytest.raises(Exception) as caught:
            asyncio.run(routes._render_with_stage_recovery(
                "o", "d", None, None, {"draft": {"totalPages": pages}}, budget=budget))
    return len(calls), budget, caught.value


@pytest.mark.parametrize("pages,elapsed,passes", [(9, 1800, 1), (24, 1800, 3), (24, 4799.9, 3), (24, 4800, 1)])
def test_job_deadline_scales_with_report_length(store, monkeypatch, pages, elapsed, passes):
    assert timed(monkeypatch, pages, elapsed, lambda: academic("x", code="PDF_EXPORT_INCOMPLETE"))[0] == passes


def test_expiry_does_not_exhaust_an_unused_regeneration(store, monkeypatch):
    def stuck():
        cause = academic_plan.RecoverableAcademicError("Stuck.")
        cause.defects, cause.unrepairable = ["verified-analysis"], True
        return academic("x", cause)
    passes, budget, error = timed(monkeypatch, 9, 1800, stuck)
    assert passes == 1 and error.failure.code == "ACADEMIC_VERIFICATION_INCOMPLETE"
    assert not budget.exhausted() and budget.take_regeneration()
