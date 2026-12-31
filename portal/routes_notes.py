import asyncio
import hashlib
import logging
import re
import sqlite3
import threading
import time
import uuid
from collections import OrderedDict, deque
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from portal.auth import attach_guest_cookie_if_needed, resolve_actor
from portal.db import BASE_DIR, NOTES_UPLOADS_DIR, db_session
from portal.models import NoteRateRequest, NoteReportRequest
from portal.notes_validation import (
    ALLOWED_NOTE_TYPES, ActivePdfError, check_pdf_active, validate_content,
    validate_filename, validate_metadata, validate_mime,
)
from portal.reliability import (
    FailureKind, ReliabilityError, atomic_write, contained_path, exclusive, metrics,
)

logger = logging.getLogger("srit-portal.notes")
router = APIRouter(prefix="/api/tools/notes", tags=["notes-sharing"])

MAX_NOTE_SIZE = 10 * 1024 * 1024  # 10 MB
UPLOAD_CHUNK_SIZE = 64 * 1024
VALID_BRANCHES = {"CSE", "CSM", "CAD", "ECE", "EEE", "MEC", "CIVIL", "COMMON"}
VALID_SEMESTERS = {"1-1", "1-2", "2-1", "2-2", "3-1", "3-2", "4-1", "4-2", "ALL"}
PREVIEW_TYPES = {".pdf", ".png", ".jpg", ".jpeg", ".txt"}

_rate_lock = threading.Lock()
_rate_events: OrderedDict[str, deque] = OrderedDict()


def _limit(key: str, maximum: int, window: int = 3600) -> None:
    now = time.monotonic()
    with _rate_lock:
        events = _rate_events.pop(key, None)
        if events is None:
            events = deque()
        while events and now - events[0] >= window:
            events.popleft()
        _rate_events[key] = events
        while len(_rate_events) > 10000:
            _rate_events.popitem(last=False)
        if len(events) >= maximum:
            raise _too_many()
        events.append(now)


def _too_many() -> ReliabilityError:
    return ReliabilityError(
        FailureKind.RETRYABLE, "NOTES_RATE_LIMIT",
        "You have submitted too many requests.",
        "Wait a while and try again.", 429,
    )


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _safe_download_name(name: str, ext: str) -> str:
    stem = PurePosixPath(str(name or "").replace("\\", "/")).stem
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "SRIT_Note"
    return f"{clean[:80]}{ext}"


def _validate_note_file(filename: str, data: bytes) -> tuple[str, str]:
    ext = validate_filename(filename)
    if not data or len(data) > MAX_NOTE_SIZE:
        raise HTTPException(status_code=413 if data else 400, detail="File size must be between 1 byte and 10 MB.")
    mime, magic_prefixes = ALLOWED_NOTE_TYPES[ext]
    if magic_prefixes and not any(data.startswith(sig) for sig in magic_prefixes):
        raise HTTPException(status_code=400, detail="File content does not match its declared file extension.")
    validate_content(ext, data)
    return ext, mime


def _can_delete(actor, row) -> bool:
    return bool(actor.is_author or (
        actor.owner_id and actor.owner_id != "guest:anonymous"
        and actor.owner_id == row["uploader_owner_id"]
    ))


def _unsafe_path() -> ReliabilityError:
    return ReliabilityError(
        FailureKind.UNAUTHORIZED, "UNSAFE_FILE_PATH",
        "This file cannot be accessed.", "Contact the portal administrator.", 403,
    )


def _stored_path(row) -> Path:
    """Resolve current and legacy records without leaving the notes directory."""
    raw = str(row["stored_path"] or "")
    if not raw or "\x00" in raw:
        raise _unsafe_path()
    normalized = raw.replace("\\", "/")
    if ".." in normalized.split("/"):
        raise _unsafe_path()
    root = Path(NOTES_UPLOADS_DIR)
    candidates: list[Path] = []
    windows = PureWindowsPath(raw)
    # A Windows drive path cannot be interpreted as a relative path on another OS.
    foreign_windows = bool(windows.drive) and Path(raw).drive != windows.drive
    if not foreign_windows:
        path = Path(raw)
        candidates.append(path)
        if not path.is_absolute():
            candidates.append(root / path)
            candidates.append(BASE_DIR / path)

    contained: list[Path] = []
    for candidate in candidates:
        try:
            resolved = contained_path(candidate, root)
        except (ReliabilityError, OSError, ValueError, RuntimeError):
            continue
        if resolved not in contained:
            contained.append(resolved)
    for candidate in contained:
        if candidate.is_file():
            return candidate

    # Older deployments stored absolute paths. After moving the data directory,
    # recover only the generated filename belonging to this same note.
    parts = PurePosixPath(normalized).parts
    name = parts[-1] if parts else ""
    expected_prefix = str(row["id"])
    if (
        len(parts) >= 3 and tuple(p.lower() for p in parts[-3:-1]) == ("uploads", "notes")
        and PurePosixPath(name).stem == expected_prefix
        and PurePosixPath(name).suffix.lower() in ALLOWED_NOTE_TYPES
    ):
        relocated = contained_path(root / name, root)
        if relocated.is_file():
            return relocated

    if contained:
        return contained[0]
    raise _unsafe_path()


def _hash_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(UPLOAD_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _available_note(note_id: str):
    with db_session() as conn:
        row = conn.execute(
            """SELECT n.*, i.sha256 AS integrity_sha256
               FROM shared_notes n LEFT JOIN note_integrity i ON i.note_id=n.id
               WHERE n.id=? AND n.is_removed=0""",
            (note_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Note not found.")
    path = _stored_path(row)
    if not path.is_file():
        raise ReliabilityError(
            FailureKind.RECOVERABLE, "NOTE_FILE_UNAVAILABLE",
            "The file for this note is currently unavailable.",
            "Contact the uploader or choose another note.", 404,
        )
    digest, size = _hash_file(path)
    expected = row["integrity_sha256"]
    if expected and (digest != expected or size != row["file_size"]):
        metrics.count("notes.integrity_failure")
        raise ReliabilityError(
            FailureKind.RECOVERABLE, "NOTE_INTEGRITY_FAILED",
            "The stored file failed its integrity check.",
            "Contact the uploader or the portal administrator.", 409,
        )
    return row, path


def _like(value: str) -> str:
    escaped = value.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _filter_text(value: Optional[str], label: str, maximum: int) -> str:
    clean = (value or "").strip()
    if len(clean) > maximum:
        raise HTTPException(status_code=400, detail=f"{label} must be {maximum} characters or fewer.")
    if any(ord(c) < 32 for c in clean):
        raise HTTPException(status_code=400, detail=f"{label} contains unsupported characters.")
    return clean


@router.get("")
def list_notes(
    request: Request,
    q: Optional[str] = Query(default=None),
    branch: Optional[str] = Query(default=None),
    semester: Optional[str] = Query(default=None),
    subject: Optional[str] = Query(default=None),
    sort: str = Query(default="newest"),
    fileType: Optional[str] = Query(default=None),
    mine: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
):
    actor = resolve_actor(request, create_guest=False)
    q = _filter_text(q, "Search", 200)
    subject = _filter_text(subject, "Subject", 120)
    sql = """
        SELECT n.*,
               COALESCE(AVG(r.rating), 0) AS avg_rating,
               COUNT(r.rating) AS rating_count
        FROM shared_notes n
        LEFT JOIN note_ratings r ON r.note_id = n.id
        WHERE n.is_removed = 0
    """
    params: list[Any] = []
    if q:
        like = _like(q)
        sql += """ AND (n.title LIKE ? ESCAPE '\\' OR n.subject LIKE ? ESCAPE '\\'
                    OR n.description LIKE ? ESCAPE '\\' OR n.original_name LIKE ? ESCAPE '\\')"""
        params.extend([like, like, like, like])
    if branch and branch.strip().upper() != "ALL":
        b = branch.strip().upper()
        if b not in VALID_BRANCHES:
            raise HTTPException(status_code=400, detail="Invalid branch filter.")
        sql += " AND n.branch_code = ?"
        params.append(b)
    if semester and semester.strip().upper() != "ALL":
        if semester.strip() not in VALID_SEMESTERS:
            raise HTTPException(status_code=400, detail="Invalid semester filter.")
        sql += " AND n.semester = ?"
        params.append(semester.strip())
    if subject:
        sql += " AND n.subject LIKE ? ESCAPE '\\'"
        params.append(_like(subject))
    if fileType and fileType.strip().lower() != "all":
        ft = "." + fileType.strip().lower().lstrip(".")
        if ft not in ALLOWED_NOTE_TYPES:
            raise HTTPException(status_code=400, detail="Invalid file type filter.")
        extensions = [".jpg", ".jpeg"] if ft in (".jpg", ".jpeg") else [ft]
        sql += " AND (" + " OR ".join("lower(n.original_name) LIKE ?" for _ in extensions) + ")"
        params.extend("%" + e for e in extensions)
    if mine:
        if actor.owner_id == "guest:anonymous":
            sql += " AND 0"
        else:
            sql += " AND n.uploader_owner_id = ?"
            params.append(actor.owner_id)

    sql += " GROUP BY n.id"
    if sort == "rating":
        sql += " ORDER BY avg_rating DESC, rating_count DESC, n.created_at DESC, n.id DESC"
    elif sort == "downloads":
        sql += " ORDER BY n.downloads DESC, n.created_at DESC, n.id DESC"
    elif sort == "newest":
        sql += " ORDER BY n.created_at DESC, n.rowid DESC"
    else:
        raise HTTPException(status_code=400, detail="Invalid sort option.")
    sql += " LIMIT ? OFFSET ?"
    params.extend([limit + 1, offset])

    with db_session() as conn:
        rows = conn.execute(sql, params).fetchall()
        user_ratings: dict[str, int] = {}
        reported: set[str] = set()
        if actor.is_authenticated_user and actor.user_id:
            r_rows = conn.execute(
                "SELECT note_id, rating FROM note_ratings WHERE user_id = ?",
                (actor.user_id,),
            ).fetchall()
            user_ratings = {rr["note_id"]: int(rr["rating"]) for rr in r_rows}
        if actor.owner_id != "guest:anonymous":
            reported = {
                rr["note_id"] for rr in conn.execute(
                    "SELECT DISTINCT note_id FROM note_reports WHERE reporter_owner_id=?",
                    (actor.owner_id,),
                ).fetchall()
            }

    has_more = len(rows) > limit
    notes = []
    for r in rows[:limit]:
        ext = PurePosixPath(str(r["original_name"] or "").replace("\\", "/")).suffix.lower()
        can_preview = ext in PREVIEW_TYPES
        notes.append(
            {
                "id": r["id"],
                "title": r["title"],
                "subject": r["subject"],
                "branchCode": r["branch_code"],
                "semester": r["semester"],
                "description": r["description"],
                "uploaderName": r["uploader_name"],
                "originalName": r["original_name"],
                "mimeType": r["mime_type"],
                "fileSize": r["file_size"],
                "downloads": r["downloads"],
                "avgRating": round(float(r["avg_rating"]), 2) if r["rating_count"] else 0.0,
                "ratingCount": int(r["rating_count"]),
                "myRating": user_ratings.get(r["id"]),
                "reportedByMe": r["id"] in reported,
                "isOwner": actor.owner_id != "guest:anonymous" and actor.owner_id == r["uploader_owner_id"],
                "canDelete": _can_delete(actor, r),
                "canPreview": can_preview,
                "previewUrl": f"/api/tools/notes/{r['id']}/preview" if can_preview else None,
                "createdAt": r["created_at"],
                "downloadUrl": f"/api/tools/notes/{r['id']}/download",
            }
        )
    return JSONResponse(
        content={"notes": notes, "hasMore": has_more, "nextOffset": offset + len(notes)},
        headers={"Cache-Control": "no-store"},
    )


def _interrupted() -> ReliabilityError:
    return ReliabilityError(
        FailureKind.RETRYABLE, "UPLOAD_INTERRUPTED",
        "The upload was interrupted before the complete file arrived.",
        "Retry the upload. Your form details can be reused.", 408,
    )


async def _read_upload(request: Request, file: UploadFile) -> bytes:
    data = bytearray()
    try:
        if file.size is not None and file.size > MAX_NOTE_SIZE:
            raise HTTPException(status_code=413, detail="File exceeds the 10 MB maximum limit.")
        while True:
            chunk = await asyncio.wait_for(file.read(UPLOAD_CHUNK_SIZE), timeout=30)
            if not chunk:
                break
            if not isinstance(chunk, (bytes, bytearray)):
                raise _interrupted()
            if len(data) + len(chunk) > MAX_NOTE_SIZE:
                raise HTTPException(status_code=413, detail="File exceeds the 10 MB maximum limit.")
            data.extend(chunk)
            if await request.is_disconnected():
                raise _interrupted()
    except (ClientDisconnect, ConnectionError, asyncio.TimeoutError, EOFError):
        raise _interrupted() from None
    if file.size is not None and len(data) != file.size:
        raise _interrupted()
    if await request.is_disconnected():
        raise _interrupted()
    return bytes(data)


def _remove_unreferenced(path: Path) -> None:
    try:
        with db_session() as conn:
            rows = conn.execute("SELECT * FROM shared_notes").fetchall()
        for row in rows:
            if str(row["stored_path"]) == str(path):
                return
            try:
                if _stored_path(row) == path.resolve():
                    return
            except ReliabilityError:
                continue
        path.unlink(missing_ok=True)
    except Exception:
        # Preserve the file if its database state cannot be determined.
        logger.warning("Could not clean up an unconfirmed notes upload.")


def _store_note(actor, filename: str, ext: str, mime: str, data: bytes, meta: dict[str, str]):
    digest = hashlib.sha256(data).hexdigest()
    safe_name = _safe_download_name(filename, ext)
    now = int(time.time())
    root = Path(NOTES_UPLOADS_DIR)
    with exclusive("notes-storage"):
        created: Optional[Path] = None
        note_id = uuid.uuid4().hex[:16]
        try:
            with db_session() as conn:
                conn.execute("BEGIN IMMEDIATE")
                candidates = conn.execute(
                    """SELECT n.*, i.sha256 AS integrity_sha256
                       FROM shared_notes n LEFT JOIN note_integrity i ON i.note_id=n.id
                       WHERE n.uploader_owner_id=? AND n.is_removed=0 AND n.file_size=?
                         AND n.branch_code=? AND n.semester=?
                       ORDER BY n.created_at ASC""",
                    (actor.owner_id, len(data), meta["branch"], meta["semester"]),
                ).fetchall()
                for existing in candidates:
                    existing_ext = PurePosixPath(str(existing["original_name"]).replace("\\", "/")).suffix.lower()
                    same_type = existing_ext == ext or {existing_ext, ext} == {".jpg", ".jpeg"}
                    if not same_type:
                        continue
                    try:
                        existing_path = _stored_path(existing)
                    except ReliabilityError:
                        continue
                    known = existing["integrity_sha256"]
                    missing = not existing_path.is_file()
                    if not known and not missing:
                        known, _ = _hash_file(existing_path)
                    if known != digest:
                        continue
                    if missing:
                        atomic_write(existing_path, data)
                        created = existing_path
                    else:
                        actual, actual_size = _hash_file(existing_path)
                        if actual != digest or actual_size != len(data):
                            # The owner supplied the original bytes again; repair the damaged copy.
                            atomic_write(existing_path, data)
                    conn.execute(
                        "INSERT OR IGNORE INTO note_integrity(note_id, sha256) VALUES (?, ?)",
                        (existing["id"], digest),
                    )
                    note_id = existing["id"]
                    result = (200, {
                        "ok": True, "id": note_id, "originalName": existing["original_name"],
                        "duplicate": True,
                        "message": "You already shared this file. The existing note is unchanged."
                        if not missing else "Your previously shared note has been restored.",
                    })
                    break
                else:
                    recent = conn.execute(
                        "SELECT COUNT(*) AS c FROM shared_notes WHERE uploader_owner_id=? AND created_at>=?",
                        (actor.owner_id, now - 3600),
                    ).fetchone()["c"]
                    if recent >= 60:
                        raise _too_many()
                    while True:
                        dest = contained_path(root / f"{note_id}{ext}", root)
                        collision = conn.execute(
                            "SELECT 1 FROM shared_notes WHERE id=? OR stored_path=?",
                            (note_id, str(dest)),
                        ).fetchone()
                        if not collision and not dest.exists() and not dest.is_symlink():
                            break
                        note_id = uuid.uuid4().hex[:16]
                    # Mark the unique destination before writing so a failure after replacement is cleaned up.
                    created = dest
                    atomic_write(dest, data)
                    uploader_name = actor.display_name or ("Author" if actor.is_author else "SRIT Student")
                    conn.execute(
                        """
                        INSERT INTO shared_notes (
                            id, uploader_owner_id, uploader_name, title, subject, branch_code, semester,
                            description, original_name, stored_path, mime_type, file_size, downloads, is_removed, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
                        """,
                        (
                            note_id, actor.owner_id, uploader_name, meta["title"], meta["subject"],
                            meta["branch"], meta["semester"], meta["description"], safe_name,
                            str(dest), mime, len(data), now,
                        ),
                    )
                    conn.execute("INSERT INTO note_integrity(note_id, sha256) VALUES (?, ?)", (note_id, digest))
                    result = (201, {"ok": True, "id": note_id, "originalName": safe_name, "duplicate": False})
            return result
        except BaseException as exc:
            if created is not None:
                _remove_unreferenced(created)
            if isinstance(exc, (OSError, sqlite3.Error)):
                raise ReliabilityError(
                    FailureKind.RETRYABLE, "NOTE_STORAGE_FAILED",
                    "The note could not be saved because storage is temporarily unavailable.",
                    "Retry the upload. Existing notes have been preserved.", 503,
                ) from exc
            raise


@router.post("")
async def upload_note(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(...),
    subject: str = Form(...),
    branchCode: str = Form(...),
    semester: str = Form(...),
    description: str = Form(default=""),
):
    try:
        actor = resolve_actor(request, create_guest=True)
        clean_title = validate_metadata(title, "Title", 3, 160)
        clean_subject = validate_metadata(subject, "Subject", 1, 120)
        clean_description = validate_metadata(description, "Description", 0, 600, multiline=True)
        clean_branch = branchCode.strip().upper()
        clean_sem = semester.strip()
        if clean_sem.upper() == "ALL":
            clean_sem = "ALL"
        if clean_branch not in VALID_BRANCHES:
            raise HTTPException(status_code=400, detail="Invalid branch selection.")
        if clean_sem not in VALID_SEMESTERS:
            raise HTTPException(status_code=400, detail="Invalid semester selection.")
        filename = file.filename or ""
        ext = validate_filename(filename)
        validate_mime(ext, file.content_type)
        data = await _read_upload(request, file)
        ext, mime = await run_in_threadpool(_validate_note_file, filename, data)
        if await request.is_disconnected():
            raise _interrupted()
        status, content = await run_in_threadpool(
            _store_note, actor, filename, ext, mime, data,
            {
                "title": clean_title, "subject": clean_subject, "branch": clean_branch,
                "semester": clean_sem, "description": clean_description,
            },
        )
        resp = JSONResponse(status_code=status, content=content, headers={"Cache-Control": "no-store"})
        attach_guest_cookie_if_needed(resp, request, actor)
        return resp
    finally:
        try:
            await file.close()
        except Exception:
            logger.warning("Could not close a notes upload stream.")


def _file_headers(row, disposition: str) -> tuple[str, dict[str, str]]:
    ext = PurePosixPath(str(row["original_name"] or "").replace("\\", "/")).suffix.lower()
    if ext in ALLOWED_NOTE_TYPES:
        mime = ALLOWED_NOTE_TYPES[ext][0]
    else:
        mime = "application/octet-stream"
    safe_ext = ext if re.fullmatch(r"\.[a-z0-9]{1,10}", ext) else ""
    name = _safe_download_name(row["original_name"], safe_ext)
    return mime, {
        "Content-Disposition": f'{disposition}; filename="{name}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }


@router.get("/{note_id}/preview")
def preview_note(note_id: str):
    """Serve safe inline preview for PDF, image, and plain-text notes without incrementing download count."""
    with db_session() as conn:
        initial = conn.execute(
            "SELECT original_name FROM shared_notes WHERE id=? AND is_removed=0", (note_id,)
        ).fetchone()
    if not initial:
        raise HTTPException(status_code=404, detail="Note not found.")
    row, path = _available_note(note_id)
    ext = PurePosixPath(str(row["original_name"] or "").replace("\\", "/")).suffix.lower()
    if ext not in PREVIEW_TYPES:
        raise HTTPException(status_code=415, detail="Inline preview is supported for PDF, PNG, JPG, and TXT notes. Please download to view.")
    mime, headers = _file_headers(row, "inline")
    if ext == ".pdf":
        if not row["integrity_sha256"]:
            # Legacy files remain downloadable; avoid rendering active legacy PDFs inline.
            try:
                if path.stat().st_size > MAX_NOTE_SIZE:
                    raise ValueError("Legacy PDF too large for inline inspection")
                check_pdf_active(path.read_bytes())
            except ActivePdfError:
                raise HTTPException(
                    status_code=415,
                    detail="This PDF cannot be previewed safely. Download the file to view it.",
                ) from None
            except HTTPException:
                raise
            except Exception:
                raise HTTPException(
                    status_code=415,
                    detail="This PDF cannot be previewed. Download the file to view it.",
                ) from None
        headers["X-Frame-Options"] = "SAMEORIGIN"
        headers["Content-Security-Policy"] = "frame-ancestors 'self'"
    else:
        headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox; frame-ancestors 'none'"
    return FileResponse(path=path, media_type=mime, headers=headers)


_pdf_render_lock = threading.Lock()


@router.get("/{note_id}/preview/pages/{page_number}")
def preview_pdf_page(note_id: str, page_number: int):
    """Render one PDF page for narrow screens and browsers without an embedded PDF viewer."""
    import io
    import math
    from starlette.responses import Response

    # Reuse the normal preview checks, including removal, integrity, and active-content checks.
    preview_note(note_id)
    row, path = _available_note(note_id)
    ext = PurePosixPath(str(row["original_name"] or "").replace("\\", "/")).suffix.lower()
    if ext != ".pdf":
        raise HTTPException(status_code=415, detail="Page rendering is supported only for PDF notes.")
    try:
        import pypdfium2 as pdfium

        with _pdf_render_lock:
            document = pdfium.PdfDocument(str(path))
            try:
                count = len(document)
                if page_number < 1 or page_number > count:
                    raise HTTPException(status_code=404, detail="This PDF page does not exist.")
                page = document[page_number - 1]
                try:
                    width, height = page.get_size()
                    if not (math.isfinite(width) and math.isfinite(height) and width > 0 and height > 0):
                        raise ValueError("Invalid page size")
                    scale = min(2.0, 1600 / max(width, height))
                    bitmap = page.render(scale=scale)
                    try:
                        output = io.BytesIO()
                        image = bitmap.to_pil()
                        try:
                            image.save(output, format="PNG")
                        finally:
                            image.close()
                    finally:
                        bitmap.close()
                finally:
                    page.close()
            finally:
                document.close()
    except HTTPException:
        raise
    except Exception:
        raise ReliabilityError(
            FailureKind.RECOVERABLE, "PDF_PREVIEW_FAILED",
            "This PDF page could not be displayed.",
            "Retry the preview or download the file.", 415,
        ) from None
    return Response(
        content=output.getvalue(),
        media_type="image/png",
        headers={
            "X-PDF-Page-Count": str(count),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'none'; sandbox; frame-ancestors 'none'",
        },
    )


class _DownloadResponse(FileResponse):
    """Count a download only after the response has been sent successfully."""

    def __init__(self, *args, note_id: str, **kwargs):
        super().__init__(*args, **kwargs)
        self.note_id = note_id

    async def __call__(self, scope, receive, send):
        completed = False
        response_status = 500

        async def tracking_send(message):
            nonlocal completed, response_status
            await send(message)
            if message["type"] == "http.response.start":
                response_status = message["status"]
            elif message["type"] == "http.response.body" and not message.get("more_body", False):
                completed = True

        await super().__call__(scope, receive, tracking_send)
        if completed and response_status == 200 and scope.get("method", "GET") == "GET":
            def increment():
                with db_session() as conn:
                    conn.execute(
                        "UPDATE shared_notes SET downloads=downloads+1 WHERE id=? AND is_removed=0",
                        (self.note_id,),
                    )
            try:
                await run_in_threadpool(increment)
            except sqlite3.Error:
                # The student already received the file; a counter failure must not corrupt the response.
                logger.warning("Could not update a notes download counter.")


@router.get("/{note_id}/download")
def download_note(note_id: str):
    row, path = _available_note(note_id)
    mime, headers = _file_headers(row, "attachment")
    return _DownloadResponse(path=path, media_type=mime, headers=headers, note_id=note_id)


@router.post("/{note_id}/rate")
def rate_note(note_id: str, req: NoteRateRequest, request: Request):
    """Strictly one changeable 1-5 rating per authenticated user per note."""
    actor = resolve_actor(request, create_guest=False)
    if not actor.is_authenticated_user or not actor.user_id:
        raise HTTPException(
            status_code=401,
            detail="Please sign in with a Student Account to rate notes (one rating per account per note).",
        )
    now = int(time.time())
    with exclusive("notes-feedback"), db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        exists = conn.execute(
            "SELECT id, uploader_owner_id FROM shared_notes WHERE id = ? AND is_removed = 0",
            (note_id,),
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Note not found.")
        if exists["uploader_owner_id"] == actor.owner_id:
            raise HTTPException(status_code=403, detail="You cannot rate your own note.")
        previous = conn.execute(
            "SELECT rating FROM note_ratings WHERE note_id=? AND user_id=?",
            (note_id, actor.user_id),
        ).fetchone()
        if not previous or int(previous["rating"]) != req.rating:
            recent = conn.execute(
                "SELECT COUNT(*) AS c FROM note_ratings WHERE user_id=? AND updated_at>=?",
                (actor.user_id, now - 3600),
            ).fetchone()["c"]
            if recent >= 60:
                raise _too_many()
            _limit(f"rating:{actor.user_id}", 120)
            conn.execute(
                """
                INSERT INTO note_ratings (note_id, user_id, rating, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(note_id, user_id) DO UPDATE SET rating = excluded.rating, updated_at = excluded.updated_at
                """,
                (note_id, actor.user_id, req.rating, now),
            )
        agg = conn.execute(
            "SELECT AVG(rating) AS avg_r, COUNT(*) AS cnt FROM note_ratings WHERE note_id = ?",
            (note_id,),
        ).fetchone()

    return {
        "ok": True,
        "noteId": note_id,
        "myRating": req.rating,
        "avgRating": round(float(agg["avg_r"]), 2) if agg["cnt"] else 0.0,
        "ratingCount": int(agg["cnt"]),
    }


@router.post("/{note_id}/report")
def report_note(note_id: str, req: NoteReportRequest, request: Request):
    actor = resolve_actor(request, create_guest=True)
    reason = validate_metadata(req.reason, "Reason", 3, 400, multiline=True)
    now = int(time.time())
    duplicate = False
    with exclusive("notes-feedback"), db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        exists = conn.execute("SELECT id FROM shared_notes WHERE id = ? AND is_removed = 0", (note_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Note not found.")
        previous = conn.execute(
            "SELECT id FROM note_reports WHERE note_id=? AND reporter_owner_id=? LIMIT 1",
            (note_id, actor.owner_id),
        ).fetchone()
        if previous:
            duplicate = True
        else:
            recent = conn.execute(
                "SELECT COUNT(*) AS c FROM note_reports WHERE reporter_owner_id=? AND created_at>=?",
                (actor.owner_id, now - 86400),
            ).fetchone()["c"]
            if recent >= 10:
                raise _too_many()
            # Campus networks share addresses, so this limit is deliberately broader.
            _limit(f"report-ip:{_client_ip(request)}", 100)
            conn.execute(
                "INSERT INTO note_reports (note_id, reporter_owner_id, reason, created_at) VALUES (?, ?, ?, ?)",
                (note_id, actor.owner_id, reason, now),
            )
    message = (
        "You have already reported this note. Your earlier report is retained for Author review."
        if duplicate else "Report submitted for Author review."
    )
    resp = JSONResponse(content={"ok": True, "duplicate": duplicate, "message": message})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.delete("/{note_id}")
def delete_note(note_id: str, request: Request):
    actor = resolve_actor(request, create_guest=False)
    cleanup_pending = False
    with exclusive("notes-storage"):
        path = None
        with db_session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM shared_notes WHERE id = ?", (note_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Note not found.")
            if not _can_delete(actor, row):
                raise HTTPException(status_code=403, detail="You are not authorized to remove this note.")
            try:
                path = _stored_path(row)
            except ReliabilityError:
                # Hide the record without touching a file outside the notes directory.
                cleanup_pending = True
            conn.execute("UPDATE shared_notes SET is_removed = 1 WHERE id = ?", (note_id,))

        if path is not None:
            try:
                with db_session() as conn:
                    others = conn.execute(
                        "SELECT * FROM shared_notes WHERE id<>? AND is_removed=0", (note_id,)
                    ).fetchall()
                shared = False
                for other in others:
                    try:
                        if _stored_path(other) == path:
                            shared = True
                            break
                    except ReliabilityError:
                        continue
                if not shared:
                    path.unlink(missing_ok=True)
            except (OSError, sqlite3.Error):
                cleanup_pending = True
                logger.warning("A removed note's file could not be cleaned up.")
    return {"ok": True, "cleanupPending": cleanup_pending}
