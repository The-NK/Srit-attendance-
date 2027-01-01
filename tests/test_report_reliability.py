import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from portal import report_runtime
from portal import routes_assignments as routes
from portal.pdf_engine import checkpoints
from tests.test_pdf_contracts import _create_and_fill


def wait_job(client, base, job_id, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        response = client.get(f"{base}/render-pdf/jobs/{job_id}")
        assert response.status_code == 200, response.text
        data = response.json()
        if data["status"] != "running":
            return data
        time.sleep(0.05)
    raise AssertionError("Render job did not finish")


def block_planner(monkeypatch):
    original = routes.build_plan_async
    started = threading.Event()
    release = threading.Event()
    calls = []

    async def blocked(d, **kwargs):
        calls.append(d["input"])
        started.set()
        while not release.is_set():
            await asyncio.sleep(0.01)
        return await original(d, **kwargs)

    monkeypatch.setattr(routes, "build_plan_async", blocked)
    return started, release, calls


def test_duplicate_background_jobs_share_work(client, second_client, monkeypatch):
    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"
    started, release, calls = block_planner(monkeypatch)
    try:
        first = client.post(base + "/render-pdf/start", json={"action": "generate"})
        assert first.status_code == 202, first.text
        assert started.wait(10)
        second = client.post(base + "/render-pdf/start", json={"action": "generate", "jobId": "another-tab"})
        assert second.status_code == 202, second.text
        assert second.json()["reused"] is True
        assert second.json()["jobId"] == first.json()["jobId"]
        conflict = client.post(base + "/render-pdf/start", json={"action": "rerender"})
        assert conflict.status_code == 409
        latest = client.get(base + "/render-pdf/jobs").json()
        assert latest["job"]["status"] == "running"
        assert second_client.get(base + "/render-pdf/jobs").status_code == 404
        assert len(calls) == 1
    finally:
        release.set()
    result = wait_job(client, base, first.json()["jobId"])
    assert result["status"] == "done", result


def test_duplicate_direct_requests_share_work(client, monkeypatch):
    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"
    started, release, calls = block_planner(monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            first = pool.submit(client.post, base + "/render-pdf", json={"action": "generate"})
            assert started.wait(10)
            second = pool.submit(client.post, base + "/render-pdf", json={"action": "generate"})
            deadline = time.time() + 10
            while time.time() < deadline:
                if any(entry["waiters"] == 2 for entry in routes._direct_renders.values()):
                    break
                time.sleep(0.02)
            assert any(entry["waiters"] == 2 for entry in routes._direct_renders.values())
        finally:
            release.set()
        a, b = first.result(60), second.result(60)
    assert a.status_code == b.status_code == 200, (a.text[:300], b.text[:300])
    assert a.json()["renderId"] == b.json()["renderId"]
    assert len(calls) == 1


def test_concurrent_draft_edits_survive_generation(client, monkeypatch):
    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"
    started, release, _ = block_planner(monkeypatch)
    try:
        job = client.post(base + "/render-pdf/start", json={"action": "generate"}).json()
        assert started.wait(10)
        saved = client.put(base, json={"studentName": "Updated Student"})
        assert saved.status_code == 200
    finally:
        release.set()
    result = wait_job(client, base, job["jobId"])
    assert result["status"] == "error"
    assert result["statusCode"] == 409
    draft = client.get(base).json()["draft"]
    assert draft["studentName"] == "Updated Student"
    assert draft["reportPlan"]
    updated = client.post(base + "/render-pdf", json={"action": "rerender"})
    assert updated.status_code == 200, updated.text[:500]


def test_concurrent_topic_edit_does_not_receive_old_report(client, monkeypatch):
    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"
    started, release, _ = block_planner(monkeypatch)
    try:
        job = client.post(base + "/render-pdf/start", json={"action": "generate"}).json()
        assert started.wait(10)
        assert client.put(base, json={"topicInput": "Trigonometry and tower height", "notes": "New notes"}).status_code == 200
    finally:
        release.set()
    result = wait_job(client, base, job["jobId"])
    assert result["statusCode"] == 409
    draft = client.get(base).json()["draft"]
    assert draft["topicInput"] == "Trigonometry and tower height"
    assert draft["notes"] == "New notes"
    assert draft["reportPlan"] is None


def test_generator_stage_failure_recovers_inside_the_same_job(client, monkeypatch):
    from portal.reliability import FailureKind, ReliabilityError

    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"
    original = routes._render_impl
    calls = []

    async def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise ReliabilityError(
                FailureKind.RECOVERABLE, "ACADEMIC_VERIFICATION_INCOMPLETE",
                "The generated report did not pass verification.",
                "Retry to continue from your saved work.", 503,
            )
        return await original(*args, **kwargs)

    monkeypatch.setattr(routes, "_render_impl", flaky)
    job = client.post(base + "/render-pdf/start", json={"action": "generate"}).json()
    result = wait_job(client, base, job["jobId"], timeout=90)
    assert result["status"] == "done", result
    assert len(calls) == 2


def test_exhausted_generator_recovery_stops_without_a_third_retry(client, monkeypatch):
    from portal.reliability import FailureKind, ReliabilityError

    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"
    calls = []

    async def always_fail(*args, **kwargs):
        calls.append(1)
        raise ReliabilityError(
            FailureKind.RECOVERABLE, "ACADEMIC_VERIFICATION_INCOMPLETE",
            "The generated report did not pass verification.",
            "Retry to continue from your saved work.", 503,
        )

    monkeypatch.setattr(routes, "_render_impl", always_fail)
    job = client.post(base + "/render-pdf/start", json={"action": "generate"}).json()
    result = wait_job(client, base, job["jobId"], timeout=30)
    assert result["status"] == "error"
    assert result["error"]["code"] == "ACADEMIC_VERIFICATION_INCOMPLETE"
    assert len(calls) == 1 + routes._MAX_GENERATOR_RECOVERIES


def test_review_timeout_recovers_inside_the_same_job(client, monkeypatch):
    from portal.reliability import FailureKind, ReliabilityError

    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"
    original = routes._render_impl
    calls = []

    async def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise ReliabilityError(
                FailureKind.RECOVERABLE, "ACADEMIC_REVIEW_TIMEOUT",
                "Independent academic review did not finish in this stage.",
                "The same generation job continues from those saved sections.", 503,
            )
        return await original(*args, **kwargs)

    monkeypatch.setattr(routes, "_render_impl", flaky)
    job = client.post(base + "/render-pdf/start", json={"action": "generate"}).json()
    result = wait_job(client, base, job["jobId"], timeout=90)
    assert result["status"] == "done", result
    assert len(calls) == 2


def test_background_errors_are_sanitized(client, monkeypatch):
    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"

    async def fail(*args, **kwargs):
        raise RuntimeError(r"C:\private\secret.db sqlite3. password=very-secret")

    monkeypatch.setattr(routes, "build_plan_async", fail)
    job = client.post(base + "/render-pdf/start", json={"action": "generate"}).json()
    result = wait_job(client, base, job["jobId"])
    assert result["status"] == "error"
    assert "very-secret" not in str(result)
    assert "private" not in str(result)
    assert "Reference:" in result["detail"]

    async def fail_pipeline(*args, **kwargs):
        raise RuntimeError("unexpected private detail")

    monkeypatch.setattr(routes, "_execute_render_pipeline", fail_pipeline)
    job = client.post(base + "/render-pdf/start", json={"action": "generate"}).json()
    result = wait_job(client, base, job["jobId"])
    assert result["status"] == "error"
    assert "unexpected private detail" not in str(result)


def test_direct_generation_resumes_checkpoint(client, monkeypatch):
    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"
    original_plan = routes.build_plan_async
    original_render = routes._render_binaries_sync
    calls = []

    async def plan(*args, **kwargs):
        calls.append(1)
        return await original_plan(*args, **kwargs)

    def fail(*args, **kwargs):
        raise RuntimeError("interrupted")

    monkeypatch.setattr(routes, "build_plan_async", plan)
    monkeypatch.setattr(routes, "_render_binaries_sync", fail)
    first = client.post(base + "/render-pdf", json={"action": "generate"})
    assert first.status_code == 500
    assert client.get(base + "/render-pdf/jobs").json()["resumable"] is True

    monkeypatch.setattr(routes, "_render_binaries_sync", original_render)
    second = client.post(base + "/render-pdf", json={"action": "generate", "style": "classic"})
    assert second.status_code == 200, second.text[:500]
    assert len(calls) == 1
    assert client.get(base + "/render-pdf/jobs").json()["resumable"] is False

    third = client.post(base + "/render-pdf", json={"action": "generate"})
    assert third.status_code == 200
    assert len(calls) == 2


def test_canceled_render_keeps_concurrency_slot_until_worker_finishes():
    async def scenario():
        started = threading.Event()
        release = threading.Event()
        lock = threading.Lock()
        active = 0
        peak = 0

        def work(first=False):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            try:
                if first:
                    started.set()
                    release.wait(10)
                return 1
            finally:
                with lock:
                    active -= 1

        first = asyncio.create_task(report_runtime.run_render(work, True))
        while not started.is_set():
            await asyncio.sleep(0.01)
        first.cancel()
        try:
            await first
        except asyncio.CancelledError:
            pass
        others = [asyncio.create_task(report_runtime.run_render(work)) for _ in range(3)]
        await asyncio.sleep(0.1)
        if report_runtime._limit_value == 1:
            assert not any(t.done() for t in others)
        release.set()
        assert await asyncio.gather(*others) == [1, 1, 1]
        assert peak <= report_runtime._limit_value

    asyncio.run(scenario())


def test_pruning_preserves_running_jobs(monkeypatch):
    jobs = {
        "running": {"status": "running", "updatedAt": 0, "task": None},
        "old": {"status": "done", "updatedAt": 0, "task": None},
    }
    monkeypatch.setattr(routes, "_render_jobs", jobs)
    routes._prune_render_jobs()
    assert set(jobs) == {"running"}
