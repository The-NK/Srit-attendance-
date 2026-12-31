import asyncio
import io
import sqlite3
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, TextStringObject
from portal import db, routes_notes as notes

URL = "/api/tools/notes"


@pytest.fixture(autouse=True)
def reset_limits(monkeypatch):
    monkeypatch.setenv("ENABLE_NOTES_SHARING", "true")
    notes._rate_events.clear()
    yield
    notes._rate_events.clear()


def pdf(active=False):
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    if active:
        writer._root_object[NameObject("/OpenAction")] = DictionaryObject({
            NameObject("/S"): NameObject("/JavaScript"),
            NameObject("/JS"): TextStringObject("app.alert('x')"),
        })
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def image(fmt="PNG"):
    out = io.BytesIO()
    Image.new("RGB", (12, 12), "white").save(out, format=fmt)
    return out.getvalue()


def office(ext=".docx", extra=None):
    out = io.BytesIO()
    if ext == ".docx":
        from docx import Document
        doc = Document()
        doc.add_paragraph("Study notes")
        doc.save(out)
    else:
        from pptx import Presentation
        doc = Presentation()
        doc.slides.add_slide(doc.slide_layouts[5])
        doc.save(out)
    if not extra:
        return out.getvalue()
    result = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(out.getvalue())) as src, zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            dst.writestr(info.filename, src.read(info.filename))
        for name, content in extra.items():
            dst.writestr(name, content)
    return result.getvalue()


def upload(client, content=None, name="notes.txt", mime="text/plain", **meta):
    if content is None:
        content = f"Study notes {uuid.uuid4().hex}".encode()
    data = {
        "title": f"Shared notes {uuid.uuid4().hex[:8]}",
        "subject": "Operating Systems",
        "branchCode": "CSE",
        "semester": "3-1",
        "description": "Revision material",
    }
    data.update(meta)
    return client.post(URL, files={"file": (name, content, mime)}, data=data)


def row(note_id):
    with db.db_session() as conn:
        return conn.execute("SELECT * FROM shared_notes WHERE id=?", (note_id,)).fetchone()


def stored_files():
    root = Path(notes.NOTES_UPLOADS_DIR)
    return {p.name for p in root.iterdir()} if root.exists() else set()


def register(client):
    email = f"{uuid.uuid4().hex}@example.com"
    r = client.post("/api/tools/auth/register", json={
        "email": email, "password": "fictional-password-123", "displayName": "Test Student",
    })
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("kind", ["pdf", "png", "jpg", "docx", "pptx", "txt"])
def test_supported_files_round_trip(client, kind):
    if kind == "pdf":
        content = pdf()
    elif kind in ("png", "jpg"):
        content = image("PNG" if kind == "png" else "JPEG")
    elif kind in ("docx", "pptx"):
        content = office("." + kind)
    else:
        content = "తెలుగు study notes".encode()
    mime = notes.ALLOWED_NOTE_TYPES["." + kind][0]
    r = upload(client, content, f"lesson.{kind}", mime)
    assert r.status_code == 201, r.text
    nid = r.json()["id"]
    downloaded = client.get(f"{URL}/{nid}/download")
    assert downloaded.status_code == 200
    assert downloaded.content == content
    with db.db_session() as conn:
        assert conn.execute("SELECT sha256 FROM note_integrity WHERE note_id=?", (nid,)).fetchone()


@pytest.mark.parametrize("name,content,mime,status", [
    ("../escape.txt", b"hello", "text/plain", 400),
    ("..\\escape.txt", b"hello", "text/plain", 400),
    ("lesson.exe.pdf", b"%PDF-1.4", "application/pdf", 400),
    ("lesson.txt", b"hello", "text/html", 415),
    ("lesson.txt", b"a" * 3000 + b"\xff", "text/plain", 400),
    ("lesson.txt", b"hello\x00world", "text/plain", 400),
    ("lesson.txt", b"", "text/plain", 400),
    ("lesson.pdf", b"%PDF-1.4\ntruncated", "application/pdf", 400),
    ("lesson.png", b"\x89PNG\r\n\x1a\nbroken", "image/png", 400),
    ("lesson.docx", b"PK\x03\x04broken", "application/octet-stream", 400),
    ("lesson.html", b"<html></html>", "text/html", 400),
])
def test_invalid_uploads_leave_no_files(client, name, content, mime, status):
    before = stored_files()
    r = upload(client, content, name, mime)
    assert r.status_code == status, r.text
    assert stored_files() == before


def test_active_pdf_macros_and_archive_bombs_rejected(client, monkeypatch):
    before = stored_files()
    assert upload(client, pdf(active=True), "active.pdf", "application/pdf").status_code == 400
    macro = office(extra={"word/vbaProject.bin": b"macro"})
    assert upload(client, macro, "macro.docx", "application/octet-stream").status_code == 400
    traversal = office(extra={"../outside.xml": b"<x/>"})
    assert upload(client, traversal, "bad.docx", "application/octet-stream").status_code == 400
    bomb = office(extra={"word/media/large.bin.dat": b"0" * (2 * 1024 * 1024)})
    assert upload(client, bomb, "bomb.docx", "application/octet-stream").status_code == 400
    wrong = office(".pptx")
    assert upload(client, wrong, "wrong.docx", "application/octet-stream").status_code == 400
    monkeypatch.setattr(notes, "MAX_NOTE_SIZE", 32)
    assert upload(client, b"x" * 33).status_code == 413
    assert stored_files() == before


@pytest.mark.parametrize("meta", [
    {"title": "x" * 161},
    {"title": "   "},
    {"subject": "x" * 121},
    {"description": "x" * 601},
    {"branchCode": "INVALID"},
    {"semester": "9-9"},
    {"title": "Bad\x00title"},
])
def test_invalid_metadata(client, meta):
    assert upload(client, **meta).status_code == 400


def test_duplicate_upload_is_owner_scoped_and_restores_missing_file(client, second_client):
    content = uuid.uuid4().hex.encode()
    first = upload(client, content)
    assert first.status_code == 201
    nid = first.json()["id"]
    duplicate = upload(client, content)
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == nid
    assert duplicate.json()["duplicate"] is True

    other = upload(second_client, content)
    assert other.status_code == 201
    assert other.json()["id"] != nid

    path = Path(row(nid)["stored_path"])
    path.unlink()
    restored = upload(client, content)
    assert restored.status_code == 200
    assert restored.json()["id"] == nid
    assert path.read_bytes() == content


@pytest.mark.parametrize("failure", ["storage", "database"])
def test_storage_and_database_failures_preserve_existing_data(client, monkeypatch, failure):
    existing = upload(client).json()["id"]
    existing_path = Path(row(existing)["stored_path"])
    original = existing_path.read_bytes()
    before = stored_files()

    if failure == "storage":
        real = notes.atomic_write

        def fail(path, data):
            real(path, data)
            raise OSError("injected storage failure")

        monkeypatch.setattr(notes, "atomic_write", fail)
    else:
        real_session = notes.db_session

        @contextmanager
        def fail():
            with real_session() as conn:
                class Wrapper:
                    def execute(self, sql, *args):
                        if "INSERT INTO note_integrity" in sql:
                            raise sqlite3.OperationalError("injected database failure")
                        return conn.execute(sql, *args)

                    def __getattr__(self, name):
                        return getattr(conn, name)

                yield Wrapper()

        monkeypatch.setattr(notes, "db_session", fail)

    content = uuid.uuid4().hex.encode()
    r = upload(client, content)
    assert r.status_code == 503, r.text
    assert "injected" not in r.text
    assert stored_files() == before
    assert existing_path.read_bytes() == original


def test_retry_after_failed_write(client, monkeypatch):
    real = notes.atomic_write

    def fail(path, data):
        raise OSError("disk full")

    content = uuid.uuid4().hex.encode()
    monkeypatch.setattr(notes, "atomic_write", fail)
    assert upload(client, content).status_code == 503
    monkeypatch.setattr(notes, "atomic_write", real)
    assert upload(client, content).status_code == 201


class FakeRequest:
    def __init__(self, disconnected=False):
        self.disconnected = disconnected

    async def is_disconnected(self):
        return self.disconnected


def test_bounded_reads_and_interrupted_transfers():
    class Reader:
        def __init__(self, chunks, size=None):
            self.chunks = list(chunks)
            self.size = size
            self.requested = []

        async def read(self, size=-1):
            self.requested.append(size)
            if not self.chunks:
                return b""
            item = self.chunks.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    reader = Reader([b"abc", b"def"], size=6)
    assert asyncio.run(notes._read_upload(FakeRequest(), reader)) == b"abcdef"
    assert all(size == notes.UPLOAD_CHUNK_SIZE for size in reader.requested)

    for broken, request in [
        (Reader([b"abc", ConnectionError("lost")]), FakeRequest()),
        (Reader([b"abc"], size=10), FakeRequest()),
        (Reader([b"abc"]), FakeRequest(disconnected=True)),
    ]:
        with pytest.raises(notes.ReliabilityError) as exc:
            asyncio.run(notes._read_upload(request, broken))
        assert exc.value.status_code == 408


def test_search_filter_pagination_and_literal_wildcards(client):
    token = uuid.uuid4().hex
    a = upload(client, title=f"{token} 100% complete").json()["id"]
    b = upload(client, pdf(), "filter.pdf", "application/pdf", title=f"{token} second").json()["id"]
    result = client.get(URL, params={"q": token, "limit": 1}).json()
    assert len(result["notes"]) == 1 and result["hasMore"]
    second = client.get(URL, params={"q": token, "limit": 1, "offset": result["nextOffset"]}).json()
    assert {result["notes"][0]["id"], second["notes"][0]["id"]} == {a, b}
    literal = client.get(URL, params={"q": f"{token} 100%"}).json()["notes"]
    assert [n["id"] for n in literal] == [a]
    filtered = client.get(URL, params={"q": token, "fileType": "pdf", "mine": "true"}).json()["notes"]
    assert [n["id"] for n in filtered] == [b]
    assert client.get(URL, params={"branch": "invalid"}).status_code == 400
    assert client.get(URL, params={"sort": "invalid"}).status_code == 400


def test_preview_headers_are_scoped_to_pdf(client, second_client, monkeypatch):
    monkeypatch.setenv("ENABLE_AI_ASSISTANT", "true")
    p = upload(client, pdf(), "preview.pdf", "application/pdf").json()["id"]
    t = upload(client).json()["id"]
    preview = second_client.get(f"{URL}/{p}/preview")
    assert preview.status_code == 200
    assert preview.headers["x-frame-options"] == "SAMEORIGIN"
    assert preview.headers["content-security-policy"] == "frame-ancestors 'self'"
    assert row(p)["downloads"] == 0
    for path in [f"{URL}/{t}/preview", f"{URL}/{p}/download", "/tools/notes", "/tools/assistant", "/"]:
        response = second_client.get(path)
        assert response.status_code == 200, path
        assert response.headers["x-frame-options"] == "DENY"
    client.delete(f"{URL}/{p}")
    removed = client.get(f"{URL}/{p}/preview")
    assert removed.status_code == 404
    assert removed.headers["x-frame-options"] == "DENY"


def test_legacy_files_shared_paths_and_traversal(client, second_client, tmp_path):
    a = upload(client, b"legacy content " + uuid.uuid4().hex.encode()).json()["id"]
    b = upload(client).json()["id"]
    path = Path(row(a)["stored_path"])
    content = path.read_bytes()
    with db.db_session() as conn:
        conn.execute("DELETE FROM note_integrity WHERE note_id=?", (a,))
        conn.execute("UPDATE shared_notes SET stored_path=? WHERE id=?", (path.name, a))
        conn.execute("UPDATE shared_notes SET stored_path=? WHERE id=?", (str(path), b))
        conn.execute("DELETE FROM note_integrity WHERE note_id=?", (b,))

    assert second_client.get(f"{URL}/{a}/download").content == content
    assert second_client.delete(f"{URL}/{a}").status_code == 403
    assert client.delete(f"{URL}/{a}").status_code == 200
    assert path.exists()
    assert second_client.get(f"{URL}/{a}/download").status_code == 404
    assert second_client.get(f"{URL}/{b}/download").content == content

    outside = tmp_path / "outside.txt"
    outside.write_text("private", encoding="utf-8")
    with db.db_session() as conn:
        conn.execute("UPDATE shared_notes SET stored_path=? WHERE id=?", (str(outside), b))
    assert client.get(f"{URL}/{b}/download").status_code == 403
    assert client.get(f"{URL}/{b}/preview").status_code == 403
    assert client.delete(f"{URL}/{b}").status_code == 200
    assert outside.read_text(encoding="utf-8") == "private"


def test_relocated_legacy_file_and_integrity_failure(client, tmp_path):
    nid = upload(client).json()["id"]
    path = Path(row(nid)["stored_path"])
    old = tmp_path / "old" / "uploads" / "notes" / path.name
    with db.db_session() as conn:
        conn.execute("UPDATE shared_notes SET stored_path=? WHERE id=?", (str(old), nid))
    assert client.get(f"{URL}/{nid}/preview").status_code == 200
    path.write_bytes(b"corrupted")
    response = client.get(f"{URL}/{nid}/download")
    assert response.status_code == 409
    assert row(nid)["downloads"] == 0


def test_rating_and_reporting_abuse_controls(client, second_client):
    nid = upload(client).json()["id"]
    register(second_client)
    for invalid in [0, 6, True, 2.5, "5"]:
        assert second_client.post(f"{URL}/{nid}/rate", json={"rating": invalid}).status_code == 422
    assert second_client.post(f"{URL}/{nid}/rate", json={"rating": 4}).status_code == 200
    assert second_client.post(f"{URL}/{nid}/rate", json={"rating": 4}).json()["ratingCount"] == 1

    own = upload(second_client).json()["id"]
    assert second_client.post(f"{URL}/{own}/rate", json={"rating": 5}).status_code == 403

    first = client.post(f"{URL}/{nid}/report", json={"reason": "Incorrect material"})
    again = client.post(f"{URL}/{nid}/report", json={"reason": "Incorrect material"})
    assert first.status_code == again.status_code == 200
    assert again.json()["duplicate"] is True
    assert client.post(f"{URL}/{nid}/report", json={"reason": "    "}).status_code == 400
    with db.db_session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM note_reports WHERE note_id=?", (nid,)).fetchone()[0] == 1

    ids = [upload(second_client).json()["id"] for _ in range(10)]
    statuses = [client.post(f"{URL}/{i}/report", json={"reason": "Please review"}).status_code for i in ids]
    assert statuses == [200] * 9 + [429]
    assert row(nid)["is_removed"] == 0

    with db.db_session() as conn:
        conn.execute("UPDATE shared_notes SET is_removed=1 WHERE id=?", (nid,))
    assert second_client.post(f"{URL}/{nid}/rate", json={"rating": 3}).status_code == 404
    assert client.post(f"{URL}/{nid}/report", json={"reason": "Another report"}).status_code == 404


def test_rendered_pdf_pages_preserve_access_and_download_counts(client, second_client):
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=400)
    writer.add_blank_page(width=400, height=300)
    out = io.BytesIO()
    writer.write(out)
    nid = upload(client, out.getvalue(), "pages.pdf", "application/pdf").json()["id"]

    for page in (1, 2):
        response = second_client.get(f"{URL}/{nid}/preview/pages/{page}")
        assert response.status_code == 200, response.text
        assert response.headers["content-type"] == "image/png"
        assert response.headers["x-pdf-page-count"] == "2"
        with Image.open(io.BytesIO(response.content)) as rendered:
            assert rendered.format == "PNG"
            assert max(rendered.size) <= 1600
    assert second_client.get(f"{URL}/{nid}/preview/pages/3").status_code == 404
    assert row(nid)["downloads"] == 0

    text_id = upload(client).json()["id"]
    assert client.get(f"{URL}/{text_id}/preview/pages/1").status_code == 415
    assert client.delete(f"{URL}/{nid}").status_code == 200
    assert second_client.get(f"{URL}/{nid}/preview/pages/1").status_code == 404
