"""Preflight CRASH-STORAGE: losing the ephemeral disk of a Render Free instance fails safe.

A new instance is simulated with an empty data directory, an empty export cache and empty
in-process job registries. The signing secret is kept, as a configured secret would be.
"""

import asyncio
import shutil

import pytest

from portal import db, routes_assignments as routes
from portal.pdf_engine import (cache, checkpoints, claim_tracker, independent_review as review,
                               publication, recovery_budget as rb)
from tests.test_report_reliability import wait_job
from tests.test_v15_preflight_lifecycle import Gate, flow, store  # noqa: F401
from tests.test_v15_recovery_budget import ai_draft


@pytest.fixture
def wipe(flow, tmp_path, monkeypatch):
    def lose():
        fresh = tmp_path / "fresh-instance"
        fresh.mkdir()
        monkeypatch.setenv("PORTAL_DB_PATH", str(fresh / "portal.db"))
        monkeypatch.setattr(db, "get_db_path", lambda: fresh / "portal.db")
        db.init_db(force=True)
        flow.cache = fresh / "cache"
        monkeypatch.setattr(cache, "PDF_CACHE_DIR", flow.cache)
        monkeypatch.setattr(routes, "_render_jobs", {})
        monkeypatch.setattr(routes, "_direct_renders", {})
        checkpoints._writers.clear()
    return lose


def test_lost_instance_serves_nothing_and_dispatches_nothing(flow, wipe):
    job = flow.start(jobId="before-loss").json()["jobId"]
    old = wait_job(flow.client, flow.base, job)["result"]
    urls = [old["variants"]["modern"][k] for k in ("downloadUrl", "docxUrl")]
    assert all(flow.client.get(u).status_code == 200 for u in urls)

    wipe()
    assert flow.client.get(flow.base).status_code == 404
    assert flow.client.get(f"{flow.base}/render-pdf/jobs/{job}").status_code == 404
    assert all(flow.client.get(u).status_code == 404 for u in urls)
    assert flow.start(jobId=job).status_code == 404
    assert flow.generate().status_code == 404
    assert flow.generate(action="rerender").status_code == 404
    assert flow.builds == 1 and not flow.published()


def test_old_approval_does_not_carry_into_a_new_draft(flow, wipe):
    old = flow.generate().json()["reportPlan"]
    assert old["independentReview"]["seal"]
    wipe()
    flow.base = ai_draft(flow.client)
    assert flow.client.put(flow.base, json={"reportPlan": old}).status_code == 200
    again = flow.generate(action="rerender")
    assert again.status_code == 200, again.text
    assert again.json()["qa"]["academicReview"]["status"] == "unreviewed"
    assert "independentReview" not in again.json()["reportPlan"]


def test_resubmission_after_loss_runs_once_and_is_reviewed_again(flow, wipe):
    flow.generate()
    wipe()
    flow.base = ai_draft(flow.client)
    gate = Gate()
    flow.plan_hook = gate.wait
    one = flow.start(jobId="after-loss").json()
    assert gate.reached.wait(10)
    two = flow.start(jobId="second-tab").json()
    assert two["reused"] and two["jobId"] == one["jobId"]
    gate.opened.set()
    assert wait_job(flow.client, flow.base, one["jobId"])["status"] == "done"
    assert flow.builds == 2 and flow.reviews == 2 and len(flow.published()) == 1


def test_lost_checkpoints_leave_no_verdicts_and_fence_the_old_writer(store):
    key = ("o", "d", "j")
    old = checkpoints.Job(key, "k")
    for name in (review.PASSED_REVIEW, claim_tracker.SAVED, "independent-review-section-v16:a",
                 "verified-research-v15:a"):
        old.put(name, {"status": "passed"})
    shutil.rmtree(store / "pdf_jobs")
    assert not old.active()
    with pytest.raises(publication.Withdrawn):
        def guarded(guard, **_):
            with guard():
                return {"renderId": "x"}
        asyncio.run(publication.publish(guarded, old))
    new = checkpoints.Job(key, "k")
    assert new.opened == "fresh" and new.data == {}
    old.put("late", 1)
    assert checkpoints.Job(key, "k").data == {}


def test_budget_is_reset_only_with_the_whole_disk(store):
    budget = rb.Budget("o", "d", {"input": "x"})
    for _ in range(rb.MAX_UNCHANGED):
        budget.record("A", "c")
    assert rb.Budget("o", "d", {"input": "x"}).exhausted()
    shutil.rmtree(store / "pdf_jobs")
    # The accepted limitation: a new instance starts with a full budget.
    assert not rb.Budget("o", "d", {"input": "x"}).exhausted()
