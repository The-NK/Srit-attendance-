"""Preflight HOST: memory exhaustion, concurrent jobs and blocked I/O in the job lifecycle."""
import asyncio
import io
import time
from pathlib import Path

import pytest
from PIL import Image

from portal import diagram_renderer, report_docx, report_runtime, routes_assignments as routes
from portal.pdf_engine import checkpoints, planner, research_ledger, scorecard
from tests.test_pdf_contracts import _create_and_fill
from tests.test_report_reliability import wait_job
from tests.test_v15_early_stop import REQUEST, answer_for, research
from tests.test_v15_preflight_lifecycle import Gate, flow  # noqa: F401
from tests.test_v15_recovery_budget import ai_draft


def oom(*args, **kwargs):
    raise MemoryError("private-detail")


async def aoom(*args, **kwargs):
    raise MemoryError("private-detail")


def until(check, seconds=10):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "condition not reached"
        time.sleep(0.01)


def idle():
    """Every render slot, queue place and registry entry of running work has been released."""
    def free():
        taken = 0
        while report_runtime._slots.acquire(blocking=False):
            taken += 1
        for _ in range(taken):
            report_runtime._slots.release()
        return (taken == report_runtime._limit_value and report_runtime._waiting == 0
                and not routes._direct_renders
                and not any(routes._job_active(j) for j in list(routes._render_jobs.values())))
    until(free)


def pair(flow, data):
    v = data["variants"]["modern"]
    got = [flow.client.get(v[k]) for k in ("downloadUrl", "docxUrl")]
    assert [g.status_code for g in got] == [200, 200]
    return [g.content for g in got]


def inject(flow, m, where):
    if where == "planning":
        flow.plan_hook = aoom
    elif where == "render":
        flow.render_hook = oom
    elif where == "review":
        flow.review_hook = aoom
    elif where == "docx":
        m.setattr(report_docx, "build", oom)
    elif where == "publication":
        real = Path.write_bytes

        def write(self, content):
            if self.suffix == ".docx":
                real(self, content[:8])
                raise MemoryError("private-detail")
            return real(self, content)
        m.setattr(Path, "write_bytes", write)
    else:
        m.setattr(scorecard, "assess", oom)


STAGES = ["planning", "render", "review", "docx", "publication", "after-storage"]


@pytest.mark.parametrize("where,mode", [(w, "job") for w in STAGES] + [("render", "direct"), ("review", "direct"),
                                                                       ("publication", "direct")])
def test_memory_error_fails_cleanly_and_keeps_the_previous_pair(flow, monkeypatch, where, mode):
    first = flow.generate().json()
    before = pair(flow, first)
    with monkeypatch.context() as m:
        inject(flow, m, where)
        if mode == "direct":
            failed = flow.generate()
            status, text = failed.status_code, failed.text
        else:
            done = wait_job(flow.client, flow.base, flow.start().json()["jobId"])
            assert done["status"] == "error" and "result" not in done
            status, text = done["statusCode"], str(done)
        flow.plan_hook = flow.render_hook = flow.review_hook = None
    assert status >= 500 and "private-detail" not in text and "MemoryError" not in text
    assert flow.published() == [first["renderId"]]
    assert pair(flow, first) == before
    assert all(j.closed for j in flow.jobs)
    idle()
    again = flow.generate()
    assert again.status_code == 200 and flow.published() == [again.json()["renderId"]]


def test_memory_error_does_not_spend_the_recovery_budget(flow):
    flow.review_hook = aoom
    for _ in range(5):
        assert flow.generate().status_code >= 500
    assert flow.builds == 1  # The validated plan is kept.
    flow.review_hook = None
    assert flow.generate().status_code == 200


def test_one_exhausted_job_leaves_concurrent_jobs_intact(flow, second_client, monkeypatch):
    other = ai_draft(second_client, studentName="Second Student")
    real = routes._render_binaries_sync
    gate = Gate()

    def render(d, plan, styles, template):
        if "Second Student" in str(d):
            gate.hold()
            return real(d, plan, styles, template)
        raise MemoryError()
    monkeypatch.setattr(routes, "_render_binaries_sync", render)
    good = second_client.post(other + "/render-pdf/start", json={}).json()["jobId"]
    try:
        assert gate.reached.wait(10)
        bad = flow.start().json()["jobId"]
        until(lambda: report_runtime._waiting == 1)
        assert flow.client.get(f"{other}/render-pdf/jobs/{good}").status_code == 404
    finally:
        gate.opened.set()
    assert wait_job(flow.client, flow.base, bad)["status"] == "error"
    done = wait_job(second_client, other, good)
    assert done["status"] == "done" and flow.published() == [done["result"]["renderId"]]
    assert flow.client.get(done["result"]["variants"]["modern"]["downloadUrl"]).status_code in (403, 404)
    idle()


def test_blocked_storage_does_not_block_the_server(flow, monkeypatch):
    gate, real = Gate(), routes.store_rendered_variants

    def held(**kwargs):
        gate.hold()
        return real(**kwargs)
    monkeypatch.setattr(routes, "store_rendered_variants", held)
    job = flow.start().json()["jobId"]
    try:
        assert gate.reached.wait(10)
        assert flow.client.get("/api/health").status_code == 200
        assert flow.poll(job)["status"] == "running" and not flow.published()
    finally:
        gate.opened.set()
    assert wait_job(flow.client, flow.base, job)["status"] == "done"
    idle()


def test_blocked_model_io_ends_at_the_review_deadline(flow, monkeypatch):
    from portal.pdf_engine import recovery_engine
    monkeypatch.setattr(recovery_engine, "REVIEW_DEADLINE", 0.05)
    live = []

    async def hang(plan):
        live.append(1)
        try:
            await asyncio.Event().wait()
        finally:
            live.pop()
    flow.review_hook = hang
    done = wait_job(flow.client, flow.base, flow.start().json()["jobId"])
    assert done["status"] == "error" and not live and not flow.published()
    idle()


def test_cancelled_waiter_and_running_render_release_their_places(flow):
    gate = Gate()
    flow.render_hook = gate.hold
    second = ai_draft(flow.client, studentName="Second Student")
    first = flow.start().json()["jobId"]
    try:
        assert gate.reached.wait(10)
        waiting = flow.client.post(second + "/render-pdf/start", json={}).json()["jobId"]
        until(lambda: report_runtime._waiting == 1)
        assert flow.client.delete(f"{second}/render-pdf/jobs/{waiting}").json()["status"] == "canceled"
        until(lambda: report_runtime._waiting == 0)
    finally:
        gate.opened.set()
    assert wait_job(flow.client, flow.base, first)["status"] == "done"
    assert len(flow.published()) == 1
    idle()


# ---------------------------------------------------------------- the real planner and reviewer

@pytest.fixture
def pipeline(client, monkeypatch):
    monkeypatch.setattr(research_ledger, "build", research)
    monkeypatch.setattr(routes, "get_ai_provider_status", lambda: {"configured": True, "provider": "gemini"})
    did = _create_and_fill(
        client, "caseStudy", contentSource="ai", inputMode="topic", topicInput="Trigonometry",
        notes="Assume 50 m horizontal distance, 28.87 m rise and 1.50 m instrument height.", totalPages=7)
    return f"/api/tools/assignments/drafts/{did}"


@pytest.mark.parametrize("fault", [MemoryError, RuntimeError])
def test_failure_in_writing_stops_sibling_batches(client, pipeline, monkeypatch, fault):
    live, started = set(), []

    async def provider(instruction, payload, search=False):
        if isinstance(payload, dict) and "allPagesOverview" in payload:
            started.append(1)
            if len(started) == 1:
                await asyncio.sleep(0.05)
                raise fault()
            me = asyncio.current_task()
            live.add(me)
            try:
                await asyncio.sleep(30)
            finally:
                live.discard(me)
        return await answer_for(instruction, payload, search)
    monkeypatch.setattr(planner, "provider_call", provider)
    job = client.post(pipeline + "/render-pdf/start", json=REQUEST).json()["jobId"]
    done = wait_job(client, pipeline, job, timeout=20)
    try:
        assert done["status"] == "error" and len(started) > 1
        until(lambda: not live, 2)
    finally:
        for task in list(live):
            task.get_loop().call_soon_threadsafe(task.cancel)


def test_memory_error_inside_the_real_review_publishes_nothing(client, pipeline, monkeypatch):
    seen = []

    async def provider(instruction, payload, search=False):
        if instruction.startswith("INDEPENDENT ACADEMIC REVIEW"):
            seen.append(checkpoints.current.get())
            raise MemoryError()
        return await answer_for(instruction, payload, search)
    monkeypatch.setattr(planner, "provider_call", provider)
    job = client.post(pipeline + "/render-pdf/start", json=REQUEST).json()["jobId"]
    done = wait_job(client, pipeline, job, timeout=30)
    assert seen and done["status"] == "error" and done["statusCode"] >= 500
    assert seen[0].closed and "validated_plan" in seen[0].data
    idle()


# ---------------------------------------------------------------- bounds

def encoded(size, fmt="PNG", mode="RGB"):
    out = io.BytesIO()
    Image.new(mode, size, "white").save(out, fmt)
    return out.getvalue()


def test_oversized_image_is_refused_before_decoding(tmp_path, monkeypatch):
    data = encoded((400, 300))
    monkeypatch.setattr(diagram_renderer, "MAX_IMAGE_PIXELS", 100_000)
    monkeypatch.setattr(diagram_renderer.ImageOps, "exif_transpose", oom)
    with pytest.raises(ValueError, match="resolution"):
        diagram_renderer.sanitize_and_save_photo(data, tmp_path / "a.jpg")
    assert not (tmp_path / "a.jpg").exists()


@pytest.mark.parametrize("fmt,mode", [("JPEG", "RGB"), ("JPEG", "L"), ("PNG", "RGBA"), ("WEBP", "RGB")])
def test_large_photo_keeps_its_proportions(tmp_path, fmt, mode):
    w, h, _ = diagram_renderer.sanitize_and_save_photo(encoded((4000, 3000), fmt, mode), tmp_path / "a.jpg", 90)
    assert (w, h) == (1350, 1800)


def test_reduced_photo_drops_its_metadata(tmp_path):
    out = io.BytesIO()
    Image.new("RGB", (4000, 2000)).save(out, "JPEG", comment=b"private-comment", icc_profile=b"private-icc" * 20)
    diagram_renderer.sanitize_and_save_photo(out.getvalue(), tmp_path / "a.jpg")
    assert b"private-" not in (tmp_path / "a.jpg").read_bytes()


def test_retained_inline_pages_are_bounded(monkeypatch):
    now = time.time()
    big = {"variants": {"modern": {"pages": ["x" * 600], "pdf": "y" * 100}}}
    jobs = {str(i): {"status": "done", "updatedAt": now - 10 + i, "task": None, "result": big} for i in range(4)}
    jobs["plain"] = {"status": "done", "updatedAt": now - 20, "task": None, "result": {"variants": {"modern": {}}}}
    monkeypatch.setattr(routes, "_render_jobs", jobs)
    monkeypatch.setattr(routes, "RENDER_JOB_INLINE_BYTES", 1500)
    routes._prune_render_jobs()
    assert set(jobs) == {"plain", "2", "3"}


def test_concurrent_generation_is_queued_and_bounded(flow, monkeypatch):
    monkeypatch.setattr(routes, "RENDER_JOBS_ACTIVE", 1)
    monkeypatch.setattr(routes, "RENDER_JOBS_QUEUED", 2)
    entered, real = [], routes._execute_render_pipeline

    async def spy(owner, draft, *args, **kwargs):
        entered.append(draft)
        return await real(owner, draft, *args, **kwargs)
    monkeypatch.setattr(routes, "_execute_render_pipeline", spy)
    gate = Gate()
    flow.plan_hook = gate.wait
    second, third, fourth = (ai_draft(flow.client, studentName=f"Student {n}") for n in "ABC")
    first = flow.start().json()["jobId"]
    try:
        assert gate.reached.wait(10)
        assert flow.start().json()["reused"] is True  # Joining running work needs no new place.
        queued = [flow.client.post(base + "/render-pdf/start", json={}) for base in (second, third)]
        assert [q.status_code for q in queued] == [202, 202]
        ids = [q.json()["jobId"] for q in queued]
        state = flow.client.get(f"{second}/render-pdf/jobs/{ids[0]}").json()
        assert state["status"] == "running" and state["stage"].startswith("Queued")
        assert flow.client.get(second + "/render-pdf/jobs").json()["job"]["stage"].startswith("Queued")
        assert flow.client.post(fourth + "/render-pdf/start", json={}).status_code == 503
        assert flow.client.post(fourth + "/render-pdf", json={}).status_code == 503
        assert flow.client.delete(f"{second}/render-pdf/jobs/{ids[0]}").json()["status"] == "canceled"
        time.sleep(0.3)
        assert entered == [flow.base.rsplit("/", 1)[1]]  # Waiting work never entered the pipeline.
    finally:
        gate.opened.set()
    assert wait_job(flow.client, flow.base, first)["status"] == "done"
    assert wait_job(flow.client, third, ids[1])["status"] == "done"
    assert entered == [flow.base.rsplit("/", 1)[1], third.rsplit("/", 1)[1]]
    idle()


def test_direct_render_waits_its_turn_and_waiting_is_bounded(flow, monkeypatch):
    import threading
    monkeypatch.setattr(routes, "RENDER_JOBS_ACTIVE", 1)
    gate = Gate()
    flow.plan_hook = gate.wait
    second = ai_draft(flow.client, studentName="Second Student")
    first = flow.start().json()["jobId"]
    try:
        assert gate.reached.wait(10)
        with monkeypatch.context() as m:
            m.setattr(routes, "RENDER_QUEUE_WAIT", 0)
            late = wait_job(flow.client, second, flow.client.post(second + "/render-pdf/start", json={}).json()["jobId"])
            assert late["status"] == "error" and late["statusCode"] == 503
        got = []
        caller = threading.Thread(target=lambda: got.append(flow.client.post(second + "/render-pdf", json={})))
        caller.start()
        until(lambda: routes._render_work()[1])
    finally:
        gate.opened.set()
    caller.join(20)
    assert got[0].status_code == 200 and wait_job(flow.client, flow.base, first)["status"] == "done"
    idle()


@pytest.mark.parametrize("k", [1, 2])
def test_reduced_photo_keeps_its_camera_orientation(tmp_path, k):
    image = Image.new("RGB", (2000 * k, 1000 * k), "white")
    image.paste((255, 0, 0), (0, 0, 500 * k, 1000 * k))
    exif = Image.Exif()
    exif[0x0112] = 6
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    assert diagram_renderer.sanitize_and_save_photo(out.getvalue(), tmp_path / "a.jpg")[:2] == (900, 1800)
    with Image.open(tmp_path / "a.jpg") as saved:
        assert not saved.getexif()
        assert saved.getpixel((450, 100))[1] < 60 and saved.getpixel((450, 1700))[1] > 200


def test_photo_heavy_generations_take_turns():
    from portal import host_limits
    heavy = host_limits.PHOTO_BYTES * 3 // 4
    assert host_limits.admits([], heavy * 4, 8)  # One generation is always admitted.
    assert not host_limits.admits([heavy], heavy, 8)
    assert host_limits.admits([heavy], 0, 8) and host_limits.admits([0, 0], heavy, 8)


def test_lost_storage_and_restart_are_reported_cleanly(flow):
    import shutil
    job = flow.start().json()["jobId"]
    done = wait_job(flow.client, flow.base, job)
    idle()
    routes._render_jobs.clear()  # What a new process starts with.
    shutil.rmtree(flow.cache)
    assert flow.client.get(f"{flow.base}/render-pdf/jobs/{job}").status_code == 404
    assert flow.client.get(done["result"]["variants"]["modern"]["downloadUrl"]).status_code == 404
    assert flow.client.get(flow.base + "/render-pdf/jobs").json()["job"] is None
    assert flow.generate().status_code == 200


def test_sibling_cancellation_does_not_blame_the_provider():
    from portal import host_limits
    from portal.gemini_router import MODELS, Router
    from tests.test_resume_router import run

    async def hang(*args):
        await asyncio.sleep(30)

    async def fail():
        await asyncio.sleep(0.01)
        raise ValueError("bad batch")

    async def go():
        router = Router()
        with pytest.raises(ValueError):
            await host_limits.gather(host_limits.gather(run(router, hang)), fail())
        assert router.health[MODELS[0]].consecutive_failures == 0
        with pytest.raises(TimeoutError):  # An enclosing deadline still counts.
            await asyncio.wait_for(host_limits.gather(run(router, hang)), 0.01)
        assert router.health[MODELS[0]].consecutive_failures == 1
        assert len(asyncio.all_tasks()) == 1
    asyncio.run(go())


def test_no_plain_gather_can_orphan_siblings():
    import ast
    for path in Path("portal").rglob("*.py"):
        if path.name in ("host_limits.py", "subject_review.py"):  # The latter cancels in `finally`.
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf8"))):
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "asyncio.gather":
                assert any(k.arg == "return_exceptions" for k in node.keywords), f"{path}:{node.lineno}"


def test_images_are_decoded_one_at_a_time(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    real, live, peak = diagram_renderer.Image.open, [], []

    def watched(*args, **kwargs):
        live.append(1)
        peak.append(len(live))
        time.sleep(0.02)
        live.pop()
        return real(*args, **kwargs)
    data = encoded((50, 50))
    monkeypatch.setattr(diagram_renderer.Image, "open", watched)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda i: diagram_renderer.sanitize_and_save_photo(data, tmp_path / f"{i}.jpg"), range(4)))
    assert max(peak) == 1


def test_strip_reduction_matches_a_whole_resize():
    from PIL import ImageChops, ImageStat
    image = Image.effect_mandelbrot((900, 700), (-2, -1.2, 1, 1.2), 40).convert("RGBA")
    whole = image.convert("RGB").resize((400, 311), Image.Resampling.LANCZOS)
    strips = diagram_renderer.shrink_in_strips(image, (400, 311))
    assert max(ImageStat.Stat(ImageChops.difference(whole, strips)).mean) < 1


def test_retained_renders_have_a_disk_budget(tmp_path, monkeypatch):
    import json
    from portal.pdf_engine import cache
    monkeypatch.setattr(cache, "PDF_CACHE_DIR", tmp_path)
    monkeypatch.setattr(cache, "get_pdf_page_count", lambda _: 1)

    def store(draft, age=0):
        meta = cache.store_rendered_variants(owner_id="o", draft_id=draft, revision_hash="r", template_revision=1,
                                             report_title="t", binaries={"modern": b"%PDF-" + b"x" * 1000})
        path = tmp_path / meta["renderId"] / "meta.json"
        path.write_text(json.dumps(dict(meta, createdAt=meta["createdAt"] - age)))
        return meta["renderId"]
    old, recent = store("a", 2000), store("c")
    store("b", 3000)
    size = sum(f.stat().st_size for f in (tmp_path / old).iterdir())
    monkeypatch.setattr(cache, "MAX_DISK_BYTES", size * 3 + size // 2)
    new = store("d")
    assert {p.name for p in tmp_path.iterdir()} == {old, recent, new}
    monkeypatch.setattr(cache, "MAX_DISK_BYTES", 1)
    newest = store("e")
    assert {p.name for p in tmp_path.iterdir()} == {recent, new, newest}  # Fresh renders are kept.
