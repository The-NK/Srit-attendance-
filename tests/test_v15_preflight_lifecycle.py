"""Preflight CRASH, DUP and CANCEL through the real job lifecycle.

Planning, rendering and review are scripted so that each interleaving is controlled. Storage,
checkpoints, budgets, job registry, publication and download routes are the production code.
"""

import asyncio
import copy
import json
import os
import threading
from types import SimpleNamespace

import pytest

from portal import routes_assignments as routes
from portal.pdf_engine import (academic_plan, cache, checkpoints, content_recovery, evidence,
                               independent_review as review, recovery_budget as rb, scorecard)
from tests.test_report_reliability import wait_job
from tests.test_v15_recovery_budget import ai_draft
from tests.test_v15_recovery_engine import academic, drive, history, run


class Gate:
    def __init__(self):
        self.reached, self.opened = threading.Event(), threading.Event()

    def hold(self):
        self.reached.set()
        assert self.opened.wait(20)

    async def wait(self):
        self.reached.set()
        while not self.opened.is_set():
            await asyncio.sleep(0.005)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(checkpoints.db, "get_db_path", lambda: tmp_path / "t.db")
    return tmp_path


@pytest.fixture
def flow(client, monkeypatch, tmp_path):
    f = SimpleNamespace(client=client, base=ai_draft(client), builds=0, renders=0, reviews=0, plan_hook=None,
                        render_hook=None, review_hook=None, cache=tmp_path / "cache", jobs=[], text="Body text.")

    async def build(d, **kwargs):
        assert getattr(f, "legacy", False) or academic_plan.enabled()
        f.builds += 1
        f.jobs.append(checkpoints.current.get())
        if f.plan_hook:
            await f.plan_hook()
        contract = evidence.seal(dict(evidence.build_contract(d), academicVersion=15))
        return {"title": "Query planning in databases", "body": [["Intro", "", [["p", f.text]]]], "refs": [],
                "evidenceContract": contract}

    def render(d, plan, styles, template):
        f.renders += 1
        if f.render_hook:
            f.render_hook()
        qa = {"ok": True, "pages": d["pages"], "warnings": [], "fill": {}}
        return {s: b"%PDF-" + plan["body"][0][2][0][1].encode() + b"%%EOF" for s in styles}, qa, {s: qa for s in styles}, True

    async def enforce(plan, d, call, **kwargs):
        f.reviews += 1
        if f.review_hook:
            await f.review_hook(plan)
        verdict = {"status": "passed", "version": 15, "contentHash": review.content_digest(plan), "findings": []}
        plan = copy.deepcopy(plan)
        plan["independentReview"] = dict(verdict)
        return plan, verdict

    async def same(plan):
        return plan
    from portal.pdf_engine import research_ledger
    monkeypatch.setattr(research_ledger, "refresh_incomplete_authors", same)
    monkeypatch.setattr(content_recovery, "prepare_generated_plan", lambda *a: False)
    monkeypatch.setattr(routes, "build_plan_async", build)
    monkeypatch.setattr(routes, "_render_binaries_sync", render)
    monkeypatch.setattr(routes, "sanitize_edited_plan", lambda kind, plan: copy.deepcopy(plan))
    monkeypatch.setattr(routes, "get_ai_provider_status", lambda: {"configured": True})
    monkeypatch.setattr(review, "enforce", enforce)
    monkeypatch.setattr(scorecard, "assess", lambda *a, **k: {})
    monkeypatch.setattr(cache, "PDF_CACHE_DIR", f.cache)
    monkeypatch.setattr(cache, "get_pdf_page_count", lambda _: 9)
    f.start = lambda **body: client.post(f.base + "/render-pdf/start", json=body)
    f.cancel = lambda job: client.delete(f"{f.base}/render-pdf/jobs/{job}")
    f.poll = lambda job: client.get(f"{f.base}/render-pdf/jobs/{job}").json()
    f.published = lambda: [p.name for p in f.cache.iterdir()] if f.cache.exists() else []
    f.generate = lambda **body: client.post(f.base + "/render-pdf", json=body)
    return f


# ---------------------------------------------------------------- read-back of rejected candidates

def test_control_publishes_and_keeps_its_approval_on_rerender(flow):
    first = flow.generate()
    assert first.status_code == 200, first.text
    url = first.json()["variants"]["modern"]["downloadUrl"]
    assert flow.client.get(url).content.startswith(b"%PDF-")
    again = flow.generate(action="rerender")
    assert again.status_code == 200 and again.json()["qa"]["academicReview"]["status"] == "passed"
    assert flow.generate(action="rerender").json()["qa"]["academicReview"]["status"] == "passed"


def test_forged_approval_is_not_read_back(flow):
    plan = flow.generate().json()["reportPlan"]
    plan["body"][0][2][0][1] = "Edited body text."
    plan["independentReview"]["contentHash"] = review.content_digest(plan)
    assert flow.client.put(flow.base, json={"reportPlan": plan}).status_code == 200
    again = flow.generate(action="rerender")
    assert again.status_code == 200, again.text
    assert again.json()["qa"]["academicReview"]["status"] == "unreviewed"
    assert "independentReview" not in again.json()["reportPlan"]


def test_approval_without_its_contract_is_dropped(flow):
    plan = flow.generate().json()["reportPlan"]
    plan.pop("evidenceContract")
    flow.client.put(flow.base, json={"reportPlan": plan})
    again = flow.generate(action="rerender").json()
    assert again["qa"]["academicReview"]["status"] == "unreviewed" and "independentReview" not in again["reportPlan"]


def test_verdict_for_other_content_is_not_published(flow, monkeypatch):
    async def stale(plan, d, call, **kwargs):
        return plan, {"status": "passed", "version": 15, "contentHash": "0" * 64}
    monkeypatch.setattr(review, "enforce", stale)
    assert flow.generate().status_code == 503 and not flow.published()


@pytest.mark.parametrize("approved", [True, False])
def test_cli_resume_exports_only_approved_content(store, monkeypatch, approved):
    from portal.pdf_engine import resume
    data = {"source": "ai", "input": "Query planning", "kind": "caseStudy", "pages": 9}

    async def nothing():
        return None

    async def build(d):
        contract = evidence.seal(dict(evidence.build_contract(d), academicVersion=15))
        return {"title": "T", "body": [["Intro", "", [["p", "Body."]]]], "refs": [], "evidenceContract": contract}

    async def enforce(plan, d, call, **kwargs):
        return plan, {"status": "passed", "contentHash": review.content_digest(plan) if approved else "0" * 64}

    monkeypatch.setattr(resume, "refresh_models", nothing)
    monkeypatch.setattr(resume, "build_plan_async", build)
    monkeypatch.setattr(resume, "_render_binaries_sync", lambda d, p, styles, t: ({s: b"%PDF-x" for s in styles},))
    monkeypatch.setattr(review, "enforce", enforce)
    source, out = store / "in.json", store / "out"
    source.write_text(json.dumps(data))
    monkeypatch.setattr("sys.argv", ["resume", str(source), "--job-id", "cli", "--output", str(out)])
    if approved:
        asyncio.run(resume.main())
        assert len(list(out.iterdir())) == 3
    else:
        with pytest.raises(ValueError, match="does not cover"):
            asyncio.run(resume.main())
        assert not out.exists()


def test_corrupt_open_findings_force_a_new_examination(store):
    from tests.test_v15_resumed_review import interrupted
    from tests.test_v15_meaning_recovery import GOOD, ON, engine
    from tests.test_v15_paragraph_repair import D, plan_for
    from unittest.mock import patch

    with patch.object(review, "validate_content", side_effect=lambda p, d: p):
        with checkpoints.scope("j", "k"):
            interrupted()
            job = checkpoints.current.get()
            assert job.get(review.OPEN_SUBSTANCE) and job.get(review.EXAMINED_SUBSTANCE)
        state = json.loads(job.path.read_text())
        state["outputs"][review.OPEN_SUBSTANCE][0] = "corrupt"
        job.path.write_text(json.dumps(state))
        with checkpoints.scope("j", "k"):
            assert checkpoints.current.get().get(review.EXAMINED_SUBSTANCE) is None
            from tests.test_v15_resumed_review import DEFECT
            with pytest.raises(academic_plan.RecoverableAcademicError):
                asyncio.run(review.enforce(plan_for(GOOD, **ON), D, engine(lambda r: r["paragraph"], [DEFECT]),
                                           grounded=True))


@pytest.mark.parametrize("lost", ["finding-ledger-v1", "independent-review-open-v15",
                                  "independent-review-unresolved-v15"])
def test_lost_findings_revoke_dependent_approvals(store, lost):
    job = checkpoints.Job("j", "k")
    for key in (lost, "independent-review-carried-v15", "independent-review-section-v16:a",
                "substance-examined-v1", "verified-research-v15:a"):
        job.put(key, {"x": 1})
    state = json.loads(job.path.read_text())
    state["outputs"][lost][0] = "corrupt"
    job.path.write_text(json.dumps(state))
    again = checkpoints.Job("j", "k")
    assert set(again.data) == {"verified-research-v15:a"} and again.dropped >= 1


# ---------------------------------------------------------------- CRASH

def test_crash_between_write_and_replace_keeps_the_last_revision(store, monkeypatch):
    job = checkpoints.Job("j", "k")
    job.put("research", "verified")
    real = os.replace

    def crash(src, dst):
        raise KeyboardInterrupt
    with monkeypatch.context() as m:
        m.setattr(checkpoints.os, "replace", crash)
        with pytest.raises(KeyboardInterrupt):
            job.put("research", "half")
    assert os.replace is real
    (job.path.parent / "orphan.tmp").write_text('{"schema": 1, "outp')
    assert checkpoints.Job("j", "k").get("research") == "verified"


def test_torn_latest_revision_recovers_the_last_verified_state(store):
    job = checkpoints.Job(("o", "d", "j"), "k")
    job.put("verified-research-v15:a", "verified")
    job.put("validated_plan", {"body": ["candidate"]})
    job.put("independent-review-passed-v15", {"contentHash": "h"})
    job.put("render_pdf:modern", b"%PDF-x")
    job.path.write_text(job.path.read_text()[:40])
    again = checkpoints.Job(("o", "d", "j"), "k")
    assert again.get("verified-research-v15:a") == "verified" and again.dropped >= 1
    assert set(again.data) == {"verified-research-v15:a"}
    assert checkpoints.Job(("o", "d", "j"), "other").data == {}
    checkpoints.remove_draft("o", "d")
    assert not list(job.path.parent.iterdir())


def test_completed_or_reset_work_is_never_restored(store):
    job = checkpoints.Job("j", "k")
    job.put("verified-research-v15:a", "old")
    job.put("validated_plan", {"body": []})
    checkpoints.Job("j", "k", force=True)
    job.path.write_text("{torn")
    assert checkpoints.Job("j", "k").data == {}
    job = checkpoints.Job("j", "k")
    job.put("verified-research-v15:a", "old")
    job.put("validated_plan", {"body": []})
    job.complete()
    job.path.write_text("{torn")
    assert checkpoints.Job("j", "k").data == {}


def test_incompatible_schema_and_undecodable_entries_are_dropped(store):
    job = checkpoints.Job("j", "k")
    job.put("good", 1)
    state = json.loads(job.path.read_text())
    bad = ["bad-type", []]
    state["outputs"]["bad"] = [checkpoints.digest(bad), bad]
    job.path.write_text(json.dumps(state))
    again = checkpoints.Job("j", "k")
    assert set(again.data) == {"good"} and again.dropped == 1
    job.path.write_text(json.dumps(dict(state, schema=99)))
    assert checkpoints.Job("j", "k").data == {}


def test_torn_ledger_does_not_reset_the_budget(store):
    budget = rb.Budget("o", "d", {"input": "x"})
    for _ in range(rb.MAX_UNCHANGED):
        budget.record("A", "c")
    ref = budget.exhausted()
    budget.path.write_text("{torn")
    assert budget.exhausted() == ref
    budget.clear()
    assert not budget.exhausted()


def test_interrupted_publication_keeps_the_previous_render(flow, monkeypatch):
    first = flow.generate().json()
    real = cache.get_pdf_page_count
    monkeypatch.setattr(cache, "get_pdf_page_count", lambda _: 8)
    assert flow.generate().status_code == 422
    monkeypatch.setattr(cache, "get_pdf_page_count", real)
    assert flow.published() == [first["renderId"]]
    assert flow.client.get(first["variants"]["modern"]["downloadUrl"]).status_code == 200


def test_corrupt_cache_metadata_is_a_missing_render(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "PDF_CACHE_DIR", tmp_path)
    monkeypatch.setattr(cache, "get_pdf_page_count", lambda _: 1)
    meta = cache.store_rendered_variants(owner_id="o", draft_id="d", revision_hash="r", template_revision=1,
                                         report_title="t", binaries={"modern": b"%PDF-a"})
    look = dict(render_id=meta["renderId"], owner_id="o", draft_id="d", style="modern")
    pdf = tmp_path / meta["renderId"] / "modern.pdf"
    pdf.write_bytes(b"%PDF-b")
    with pytest.raises(ValueError):
        cache.load_verified_render(**look)
    (pdf.parent / "meta.json").write_text("[]")
    with pytest.raises(FileNotFoundError):
        cache.load_verified_render(**look)


# ---------------------------------------------------------------- DUP

def test_duplicate_clicks_share_one_job(flow, second_client):
    gate = Gate()
    flow.plan_hook = gate.wait
    one = flow.start().json()
    assert gate.reached.wait(10)
    two = flow.start(jobId="other-tab").json()
    assert two["reused"] and two["jobId"] == one["jobId"]
    assert second_client.get(f"{flow.base}/render-pdf/jobs/{one['jobId']}").status_code == 404
    assert second_client.delete(f"{flow.base}/render-pdf/jobs/{one['jobId']}").json()["status"] == "not_found"
    gate.opened.set()
    assert wait_job(flow.client, flow.base, one["jobId"])["status"] == "done"
    assert flow.builds == 1 and len(flow.published()) == 1


def test_duplicate_click_during_publication_joins_the_job(flow, monkeypatch):
    gate, real = Gate(), routes.store_rendered_variants

    def slow(**kwargs):
        gate.hold()
        return real(**kwargs)
    monkeypatch.setattr(routes, "store_rendered_variants", slow)
    one = flow.start().json()
    assert gate.reached.wait(10)
    try:
        two = flow.start()
        assert two.status_code == 202 and two.json()["reused"] and two.json()["jobId"] == one["jobId"]
    finally:
        gate.opened.set()
    assert wait_job(flow.client, flow.base, one["jobId"])["status"] == "done" and flow.builds == 1


def test_replaced_render_is_not_reported_ready(flow):
    one = flow.start(jobId="first").json()["jobId"]
    old = wait_job(flow.client, flow.base, one)["result"]
    two = flow.start(jobId="second").json()["jobId"]
    new = wait_job(flow.client, flow.base, two)["result"]
    assert old["revisionHash"] == new["revisionHash"]
    assert flow.client.get(old["variants"]["modern"]["downloadUrl"]).status_code == 404
    assert flow.poll(one)["status"] == "error" and "result" not in flow.poll(one)
    assert flow.poll(two)["status"] == "done"


def test_stale_writer_in_another_process_cannot_resurrect_completed_work(store):
    old = checkpoints.Job("j", "k")
    old.put("research", "a")
    new = checkpoints.Job("j", "k")
    new.put("plan", "b")
    new.complete()
    checkpoints._writers[old.path] = old  # Another process has its own registry.
    old.put("research", "stale")
    assert not old.path.exists() and not old.active()


def test_stale_writer_stops_retrying_and_charging(store, monkeypatch):
    budget = rb.Budget("o", "d", {"input": "x"})

    def step(n, job):
        checkpoints.Job(("o", "d", "j"), "k")
        raise academic("x")
    calls = drive(monkeypatch, step)
    with pytest.raises(Exception) as caught:
        run(budget)
    assert len(calls) == 1 and history(budget) == 0 and caught.value.status_code == 409


def test_concurrent_stage_calls_run_once(store):
    calls = []

    async def work():
        calls.append(1)
        await asyncio.sleep(0)
        return {"v": 1}

    async def both():
        return await asyncio.gather(checkpoints.stage("s", work), checkpoints.stage("s", work))
    with checkpoints.scope("j", "k"):
        assert asyncio.run(both()) == [{"v": 1}] * 2 and len(calls) == 1


def test_takeover_during_publication_leaves_one_render(flow, monkeypatch):
    gate, real = Gate(), routes.store_rendered_variants

    def slow(**kwargs):
        gate.hold()
        return real(**kwargs)
    monkeypatch.setattr(routes, "store_rendered_variants", slow)
    one = flow.start(jobId="takeover").json()["jobId"]
    assert gate.reached.wait(10)
    job = routes._render_jobs[one]
    newer = checkpoints.Job((job["ownerId"], job["draftId"], one), flow.jobs[0].key)
    gate.opened.set()
    result = wait_job(flow.client, flow.base, one)
    assert result["status"] == "error" and result["statusCode"] == 409 and not flow.published()
    assert newer.active()


# ---------------------------------------------------------------- CANCEL

@pytest.mark.parametrize("where", ["plan", "render", "review"])
def test_cancel_in_each_stage_publishes_nothing(flow, where):
    gate = Gate()
    if where == "plan":
        flow.plan_hook = gate.wait
    elif where == "render":
        flow.render_hook = gate.hold
    else:
        flow.review_hook = lambda plan: gate.wait()
    job = flow.start().json()["jobId"]
    assert gate.reached.wait(10)
    try:
        assert flow.cancel(job).json()["status"] == "canceled"
    finally:
        gate.opened.set()
    assert flow.poll(job)["status"] == "canceled" and not flow.published()
    assert flow.client.get(flow.base).json()["draft"]["reportPlan"] is None
    if where != "review":
        assert flow.reviews == 0


def test_cancel_during_publication_withdraws_the_render(flow, monkeypatch):
    gate, real, done = Gate(), routes.store_rendered_variants, threading.Event()

    def slow(**kwargs):
        gate.hold()
        try:
            return real(**kwargs)
        finally:
            done.set()
    monkeypatch.setattr(routes, "store_rendered_variants", slow)
    job = flow.start().json()["jobId"]
    assert gate.reached.wait(10)
    threading.Timer(0.1, gate.opened.set).start()
    assert flow.cancel(job).json()["status"] == "canceled"
    assert done.wait(10)
    assert flow.poll(job)["status"] == "canceled" and not flow.published()


def test_cancel_during_retry_starts_no_further_pass(store, monkeypatch):
    budget = rb.Budget("o", "d", {"input": "x"})

    def step(n, job):
        asyncio.current_task().cancel()  # The cancellation was swallowed by an inner stage.
        raise academic("x")
    calls = drive(monkeypatch, step)

    async def main():
        with checkpoints.scope(("o", "d", "j"), "k"):
            await asyncio.create_task(routes._render_with_stage_recovery("o", "d", None, None, {}, budget=budget))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main())
    assert len(calls) == 1 and history(budget) == 0


def test_late_success_after_cancel_keeps_budget_and_checkpoints(store, monkeypatch):
    budget = rb.Budget("o", "d", {"input": "x"})
    budget.record("A", "c")

    def step(n, job):
        asyncio.current_task().cancel()
        return {"ok": True}
    drive(monkeypatch, step)

    async def main():
        with checkpoints.scope(("o", "d", "j"), "k"):
            await asyncio.create_task(routes._render_with_stage_recovery("o", "d", None, None, {}, budget=budget))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main())


def test_late_progress_callback_is_ignored(flow, monkeypatch):
    hooks, gate = [], Gate()

    async def impl(owner, draft, req, progress, existing):
        hooks.append(progress)
        await gate.wait()
    monkeypatch.setattr(routes, "_render_impl", impl)
    job = flow.start().json()["jobId"]
    assert gate.reached.wait(10)
    flow.cancel(job)
    hooks[0]("Ready", 100)
    assert flow.poll(job)["status"] == "canceled" and flow.poll(job)["stage"] == "Canceled"


def test_closed_scope_dispatches_no_new_stage(store):
    calls = []

    async def work():
        calls.append(1)
        return 1
    with checkpoints.scope("j", "k"):
        job = checkpoints.current.get()
    token = checkpoints.current.set(job)
    try:
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(checkpoints.stage("late", work))
    finally:
        checkpoints.current.reset(token)
    assert not calls
