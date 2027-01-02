"""Publication, storage failure, corrupt artifact and ownership checks for report exports."""

import errno
import io
import json
import logging
import os
import shutil
import threading
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.test_pdf_contracts import _create_and_fill, _make_jpeg_with_fake_exif
from tests.test_report_reliability import wait_job
from tests.test_v15_preflight_lifecycle import flow  # noqa: F401

CANARY = "Zqcanaryexport"
REQUEST = {"action": "generate", "style": "modern", "includeAll": True}


@pytest.fixture(scope="module")
def published(app_module):
    """One real 6-page render shared by the checks that only read or damage its files."""
    from tests.legacy_pipeline import pipeline_for

    with pipeline_for(__name__), TestClient(app_module.app, base_url="http://localhost:8000") as client:
        did = _create_and_fill(client, "caseStudy", totalPages=6, studentName=f"{CANARY} Student")
        base = f"/api/tools/assignments/drafts/{did}"
        response = client.post(base + "/render-pdf", json=REQUEST)
        assert response.status_code == 200, response.text[:400]
        yield client, did, base, response.json()


@pytest.fixture()
def folder(published):
    from portal.pdf_engine import cache

    path = cache.PDF_CACHE_DIR / published[3]["renderId"]
    saved = {p.name: p.read_bytes() for p in path.iterdir()}
    yield path
    path.mkdir(exist_ok=True)
    for name, data in saved.items():
        (path / name).write_bytes(data)


def renders_of(did):
    from portal.pdf_engine import cache

    if not cache.PDF_CACHE_DIR.exists():
        return []
    found = []
    for entry in cache.PDF_CACHE_DIR.iterdir():
        meta = entry / "meta.json"
        if meta.exists() and json.loads(meta.read_text(encoding="utf-8")).get("draftId") == did:
            found.append(entry.name)
    return sorted(found)


def urls(data):
    v = data["variants"]["modern"]
    return [v["downloadUrl"], v["openUrl"], v["pageUrls"][0], v["docxUrl"]]


def test_pipeline_is_production():
    assert os.environ["SRIT_ACADEMIC_PIPELINE"] == "1"


def test_pair_is_bound_to_one_revision(published, folder):
    from docx import Document
    from portal.pdf_engine import checkpoints

    client, did, base, data = published
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["revisionHash"] == data["revisionHash"] == client.get(base).json()["revisionHash"]
    snapshot = checkpoints.unpack(json.loads((folder / "content.json").read_bytes()))
    assert snapshot["plan"]["title"] == data["title"]
    assert renders_of(did) == [data["renderId"]]
    word = Document(io.BytesIO(client.get(data["variants"]["modern"]["docxUrl"]).content))
    assert word.core_properties.title == data["title"]


def test_other_owner_cannot_reach_any_artifact(published, second_client):
    client, did, base, data = published
    own = _create_and_fill(second_client, "caseStudy", totalPages=6)
    for url in urls(data):
        assert second_client.get(url).status_code in (403, 404)
        # The same render reference under the intruder's own draft.
        crossed = second_client.get(url.replace(did, own))
        assert crossed.status_code in (403, 404)
        assert CANARY.encode() not in crossed.content
    assert second_client.post(base + "/export/docx", json={"renderId": data["renderId"]}).status_code in (403, 404)
    crossed = second_client.post(f"/api/tools/assignments/drafts/{own}/export/docx", json={"renderId": data["renderId"]})
    assert crossed.status_code in (403, 404)
    assert second_client.get(base).status_code == 404
    assert second_client.get(base + "/render-pdf/jobs").status_code == 404
    assert client.get(urls(data)[0]).status_code == 200


def test_corrupt_and_expired_artifacts_are_refused(published, folder):
    client, did, base, data = published
    pdf = folder / "modern.pdf"
    original = pdf.read_bytes()
    pdf.write_bytes(original[: len(original) // 2])
    for url in urls(data):
        assert client.get(url).status_code == 409, url
    pdf.write_bytes(original)
    (folder / "content.json").unlink()
    assert client.get(urls(data)[3]).status_code == 404
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    (folder / "meta.json").write_text(json.dumps({**meta, "revisionHash": "0" * 24}), encoding="utf-8")
    for url in urls(data):
        assert client.get(url).status_code == 409, url
    (folder / "meta.json").write_text(json.dumps({**meta, "expiresAt": 1}), encoding="utf-8")
    for url in urls(data):
        assert client.get(url).status_code == 404, url


@pytest.mark.parametrize("damage", ["truncated", "list", "no-pages", "bad-hashes", "bad-expiry"])
def test_damaged_manifest_is_a_clean_refusal(published, folder, damage):
    client, did, base, data = published
    path = folder / "meta.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    body = {
        "truncated": '{"renderId": ',
        "list": "[]",
        "no-pages": json.dumps({k: v for k, v in meta.items() if k != "totalPages"}),
        "bad-hashes": json.dumps({**meta, "pdfSha256": ["x"]}),
        "bad-expiry": json.dumps({**meta, "expiresAt": None}),
    }[damage]
    path.write_text(body, encoding="utf-8")
    quiet = TestClient(client.app, base_url="http://localhost:8000", raise_server_exceptions=False)
    quiet.cookies.update(client.cookies)
    for url in urls(data):
        response = quiet.get(url)
        assert response.status_code in (404, 409), (url, response.status_code)
        detail = response.json()["detail"]
        assert "Expecting" not in detail and "invalid literal" not in detail
    assert quiet.post(base + "/export/docx").status_code in (404, 409)


def test_full_disk_does_not_break_a_verified_preview(published, folder, monkeypatch):
    client, did, base, data = published
    for png in folder.glob("*.png"):
        png.unlink()
    real = Path.write_bytes

    def full(self, content):
        if self.parent == folder:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(self, content)

    monkeypatch.setattr(Path, "write_bytes", full)
    response = client.get(urls(data)[2])
    assert response.status_code == 200 and response.content.startswith(b"\x89PNG")


@pytest.mark.parametrize("failure", ["corrupt", "crash"])
def test_second_format_failure_keeps_pdf_and_leaks_nothing(published, folder, monkeypatch, caplog, failure):
    from portal import report_docx

    client, did, base, data = published
    before = client.get(urls(data)[0]).content
    calls = []

    def broken(*args, **kwargs):
        calls.append(1)
        if failure == "crash":
            raise RuntimeError(CANARY)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("word/other.xml", CANARY)
        return out.getvalue()

    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(report_docx, "build", broken)
    response = client.get(urls(data)[3])
    assert response.status_code == 503 and CANARY not in response.text
    assert len(calls) == (1 if failure == "crash" else 2)
    assert client.get(urls(data)[0]).content == before
    assert CANARY not in client.get("/api/tools/assignments/incidents").text
    assert CANARY not in "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))


def test_failed_replacement_preserves_the_previous_pair(client, monkeypatch, caplog):
    from portal import routes_assignments as routes
    from portal.pdf_engine import cache, scorecard

    caplog.set_level(logging.INFO)
    did = _create_and_fill(client, "caseStudy", totalPages=6, studentName=f"{CANARY} Student",
                           rollNumber="ZQCANARY77")
    base = f"/api/tools/assignments/drafts/{did}"
    first = client.post(base + "/render-pdf", json=REQUEST)
    assert first.status_code == 200, first.text[:400]
    old = first.json()
    kept = client.get(urls(old)[0]).content

    def intact():
        assert renders_of(did) == [old["renderId"]]
        assert client.get(urls(old)[0]).content == kept
        assert not list(cache.PDF_CACHE_DIR.glob(".pending-*"))

    # Storage fills up while the snapshot of the replacement is written.
    real = Path.write_bytes

    def full(self, content):
        if self.name == "content.json":
            real(self, content[:10])
            raise OSError(errno.ENOSPC, f"No space left on device: {self}")
        return real(self, content)

    with monkeypatch.context() as m:
        m.setattr(Path, "write_bytes", full)
        failed = client.post(base + "/render-pdf", json=REQUEST)
        assert failed.status_code >= 500 and "pdf_cache" not in failed.text
    intact()

    # Work that follows rendering fails: nothing new may be published.
    def crash(*args, **kwargs):
        raise RuntimeError("scoring failed")

    with monkeypatch.context() as m:
        m.setattr(scorecard, "assess", crash)
        assert client.post(base + "/render-pdf", json=REQUEST).status_code >= 500
    intact()
    with monkeypatch.context() as m:
        m.setattr(routes, "rasterize_pdf_pages", crash)
        failed = client.post(base + "/render-pdf", json={**REQUEST, "includeInlinePages": True})
        assert failed.status_code >= 500
    intact()

    # Cancellation while the replacement is being written.
    entered, release = threading.Event(), threading.Event()
    store = routes.store_rendered_variants

    def held(**kwargs):
        entered.set()
        assert release.wait(30)
        return store(**kwargs)

    with monkeypatch.context() as m:
        m.setattr(routes, "store_rendered_variants", held)
        job = client.post(base + "/render-pdf/start", json=REQUEST).json()
        assert entered.wait(60)
        task = routes._render_jobs[job["jobId"]]["task"]
        task.get_loop().call_soon_threadsafe(task.cancel)
        threading.Timer(0.3, release.set).start()
        assert wait_job(client, base, job["jobId"])["status"] == "canceled"
        assert task.done()
    intact()
    assert client.get(urls(old)[3]).status_code == 200

    # A completed replacement supersedes it, and a stale job stops reporting ready.
    job = client.post(base + "/render-pdf/start", json={**REQUEST, "jobId": "first-tab"}).json()
    done = wait_job(client, base, job["jobId"])
    assert done["status"] == "done", done
    assert client.get(base + "/render-pdf/jobs").json()["job"]["stale"] is False
    newer = client.post(base + "/render-pdf", json=REQUEST).json()
    assert renders_of(did) == [newer["renderId"]]
    stale = client.get(f"{base}/render-pdf/jobs/first-tab").json()
    assert stale["status"] == "error" and "result" not in stale
    assert client.get(base + "/render-pdf/jobs").json()["job"]["stale"] is True

    logs = "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))
    assert "Assignment job metrics" in logs
    assert CANARY not in logs and "ZQCANARY77" not in logs


def test_missing_stored_photo_is_reported(client):
    from portal.db import db_session

    did = _create_and_fill(client, "seminar")
    base = f"/api/tools/assignments/drafts/{did}"
    photo = _make_jpeg_with_fake_exif(300, 200, (30, 90, 180))
    assert client.post(base + "/files", files={"file": ("a.jpg", photo, "image/jpeg")}).status_code == 200
    with db_session() as conn:
        stored = Path(conn.execute("SELECT stored_path FROM assignment_files WHERE draft_id=?", (did,)).fetchone()[0])
    data = stored.read_bytes()
    for damage in (lambda: stored.write_bytes(b"not an image"), stored.unlink):
        damage()
        response = client.post(base + "/render-pdf/start", json=REQUEST)
        assert response.status_code == 422, response.text[:300]
        assert "photo" in response.json()["detail"].lower()
        assert str(stored.parent) not in response.text
    stored.write_bytes(data)
    from portal import routes_assignments as routes

    assert len(routes._load_prepared_seminar_photos([{"storedPath": str(stored), "rotation": 90}])) == 1


@pytest.mark.parametrize("payload", [b"not an image", b"\xff\xd8\xff\xe0" + b"0" * 64, None],
                         ids=["text", "fake-header", "truncated"])
def test_unreadable_photo_upload_is_a_client_error(client, payload):
    if payload is None:
        whole = _make_jpeg_with_fake_exif(600, 400, (30, 90, 180))
        payload = whole[: len(whole) // 2]
    did = _create_and_fill(client, "seminar")
    base = f"/api/tools/assignments/drafts/{did}"
    response = client.post(base + "/files", files={"file": ("a.jpg", payload, "image/jpeg")})
    assert response.status_code == 400, response.text[:300]
    assert client.get(base).json()["files"] == []


@pytest.mark.parametrize("value", [12.5, "\u00b2", float("inf")])
def test_non_integer_page_counts_are_rejected(client, value):
    did = _create_and_fill(client, "caseStudy", totalPages=9)
    base = f"/api/tools/assignments/drafts/{did}"
    response = client.put(base, content=json.dumps({"totalPages": value}),
                          headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert client.get(base).json()["draft"]["totalPages"] == 9
    for ok in (10, 10.0, "11"):
        assert client.put(base, json={"totalPages": ok}).status_code == 200


def test_abandoned_damaged_manifest_is_cleaned(tmp_path, monkeypatch):
    from portal.pdf_engine import cache

    monkeypatch.setattr(cache, "PDF_CACHE_DIR", tmp_path)
    for name, age in (("old", cache.DEFAULT_TTL_SECONDS + 60), ("new", 0)):
        (tmp_path / name).mkdir()
        meta = tmp_path / name / "meta.json"
        meta.write_text("{", encoding="utf-8")
        stamp = meta.stat().st_mtime - age
        os.utime(meta, (stamp, stamp))
        os.utime(tmp_path / name, (stamp, stamp))
    cache._cleanup_expired()
    assert [p.name for p in tmp_path.iterdir()] == ["new"]
    shutil.rmtree(tmp_path / "new")


@pytest.mark.parametrize("how", ["crash", "cancel", "swallowed", "takeover", "edit"])
def test_failure_after_storage_keeps_the_previous_render(flow, monkeypatch, how):
    import asyncio
    from portal import routes_assignments as routes
    from portal.pdf_engine import checkpoints, scorecard
    from tests.test_v15_preflight_lifecycle import Gate

    old = flow.generate().json()
    url = old["variants"]["modern"]["downloadUrl"]
    kept = flow.client.get(url).content
    gate, seen = Gate(), []

    def score(*args, **kwargs):
        seen.append(len(flow.published()))
        if how == "crash":
            raise RuntimeError("scoring failed")
        if how in ("cancel", "takeover", "edit"):
            gate.hold()
        return {}

    monkeypatch.setattr(scorecard, "assess", score)
    if how == "swallowed":
        real = routes._render_impl

        async def late(*args):
            result = await real(*args)
            asyncio.current_task().cancel()
            return result
        monkeypatch.setattr(routes, "_render_impl", late)
    job = flow.start(jobId=f"late-{how}").json()["jobId"]
    if how in ("cancel", "takeover", "edit"):
        assert gate.reached.wait(20)
        assert flow.client.get(url).content == kept
        entry = routes._render_jobs[job]
        try:
            if how == "cancel":
                threading.Timer(0.05, gate.opened.set).start()
                assert flow.cancel(job).json()["status"] == "canceled"
            elif how == "takeover":
                checkpoints.Job((entry["ownerId"], entry["draftId"], job), flow.jobs[-1].key)
            else:
                assert flow.client.put(flow.base, json={"studentName": "Another Student"}).status_code == 200
        finally:
            gate.opened.set()
    result = wait_job(flow.client, flow.base, job)
    assert seen and result["status"] == ("canceled" if how in ("cancel", "swallowed") else "error"), result
    if how == "edit":
        assert result["statusCode"] == 409 and not flow.published()
        return
    assert flow.published() == [old["renderId"]]
    assert flow.client.get(url).content == kept


def test_corrupt_pdf_makes_a_finished_job_stale(flow):
    job = flow.start().json()["jobId"]
    done = wait_job(flow.client, flow.base, job)["result"]
    assert flow.poll(job)["status"] == "done"
    (flow.cache / done["renderId"] / "modern.pdf").write_bytes(b"%PDF-damaged")
    assert flow.poll(job)["statusCode"] == 409
    assert flow.client.get(flow.base + "/render-pdf/jobs").json()["job"]["stale"] is True
