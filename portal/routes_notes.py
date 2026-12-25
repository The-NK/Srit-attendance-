import re
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from portal.auth import attach_guest_cookie_if_needed, resolve_actor
from portal.db import NOTES_UPLOADS_DIR, db_session
from portal.models import NoteRateRequest, NoteReportRequest

router = APIRouter(prefix="/api/tools/notes", tags=["notes-sharing"])

MAX_NOTE_SIZE = 10 * 1024 * 1024  # 10 MB
VALID_BRANCHES = {"CSE", "CSM", "CAD", "ECE", "EEE", "MEC", "CIVIL", "COMMON"}
VALID_SEMESTERS = {"1-1", "1-2", "2-1", "2-2", "3-1", "3-2", "4-1", "4-2", "ALL"}

ALLOWED_NOTE_TYPES: dict[str, tuple[str, tuple[bytes, ...]]] = {
    ".pdf": ("application/pdf", (b"%PDF-",)),
    ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", (b"PK\x03\x04",)),
    ".pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", (b"PK\x03\x04",)),
    ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".txt": ("text/plain; charset=utf-8", ()),
}


def _safe_download_name(name: str, ext: str) -> str:
    stem = Path(name).stem
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "SRIT_Note"
    return f"{clean[:80]}{ext}"


def _validate_note_file(filename: str, data: bytes) -> tuple[str, str]:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_NOTE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Allowed formats: PDF, DOCX, PPTX, PNG, JPG, TXT.",
        )
    if not data or len(data) > MAX_NOTE_SIZE:
        raise HTTPException(status_code=400, detail="File size must be between 1 byte and 10 MB.")
    mime, magic_prefixes = ALLOWED_NOTE_TYPES[ext]
    if magic_prefixes and not any(data.startswith(sig) for sig in magic_prefixes):
        raise HTTPException(status_code=400, detail="File content does not match its declared file extension.")
    if ext == ".txt":
        try:
            data[:2048].decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=400, detail="Text files must be valid UTF-8.")
    return ext, mime


@router.get("")
def list_notes(
    request: Request,
    q: Optional[str] = Query(default=None),
    branch: Optional[str] = Query(default=None),
    semester: Optional[str] = Query(default=None),
    subject: Optional[str] = Query(default=None),
    sort: str = Query(default="newest"),
):
    actor = resolve_actor(request, create_guest=False)
    sql = """
        SELECT n.*,
               COALESCE(AVG(r.rating), 0) AS avg_rating,
               COUNT(r.rating) AS rating_count
        FROM shared_notes n
        LEFT JOIN note_ratings r ON r.note_id = n.id
        WHERE n.is_removed = 0
    """
    params: list[Any] = []
    if q and q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (n.title LIKE ? OR n.subject LIKE ? OR n.description LIKE ?)"
        params.extend([like, like, like])
    if branch and branch.strip().upper() != "ALL":
        sql += " AND n.branch_code = ?"
        params.append(branch.strip().upper())
    if semester and semester.strip().upper() != "ALL":
        sql += " AND n.semester = ?"
        params.append(semester.strip())
    if subject and subject.strip():
        sql += " AND n.subject LIKE ?"
        params.append(f"%{subject.strip()}%")

    sql += " GROUP BY n.id"
    if sort == "rating":
        sql += " ORDER BY avg_rating DESC, rating_count DESC, n.created_at DESC"
    elif sort == "downloads":
        sql += " ORDER BY n.downloads DESC, n.created_at DESC"
    else:
        sql += " ORDER BY n.created_at DESC"
    sql += " LIMIT 100"

    with db_session() as conn:
        rows = conn.execute(sql, params).fetchall()
        user_ratings: dict[str, int] = {}
        if actor.is_authenticated_user and actor.user_id:
            r_rows = conn.execute(
                "SELECT note_id, rating FROM note_ratings WHERE user_id = ?",
                (actor.user_id,),
            ).fetchall()
            user_ratings = {rr["note_id"]: int(rr["rating"]) for rr in r_rows}

    notes = []
    for r in rows:
        can_delete = actor.is_author or (actor.owner_id == r["uploader_owner_id"])
        ext = Path(r["original_name"] or "").suffix.lower()
        can_preview = ext in {".pdf", ".png", ".jpg", ".jpeg", ".txt"}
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
                "canDelete": can_delete,
                "canPreview": can_preview,
                "previewUrl": f"/api/tools/notes/{r['id']}/preview" if can_preview else None,
                "createdAt": r["created_at"],
                "downloadUrl": f"/api/tools/notes/{r['id']}/download",
            }
        )
    return JSONResponse(content={"notes": notes}, headers={"Cache-Control": "no-store"})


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
    actor = resolve_actor(request, create_guest=True)
    clean_title = title.strip()[:160]
    clean_subject = subject.strip()[:120]
    clean_branch = branchCode.strip().upper()
    clean_sem = semester.strip()
    if len(clean_title) < 3:
        raise HTTPException(status_code=400, detail="Please enter a descriptive note title (at least 3 characters).")
    if not clean_subject:
        raise HTTPException(status_code=400, detail="Subject is required.")
    if clean_branch not in VALID_BRANCHES:
        raise HTTPException(status_code=400, detail=f"Invalid branch '{clean_branch}'.")
    if clean_sem not in VALID_SEMESTERS:
        raise HTTPException(status_code=400, detail="Invalid semester selection.")

    data = await file.read()
    ext, mime = _validate_note_file(file.filename or "", data)

    note_id = uuid.uuid4().hex[:16]
    safe_name = _safe_download_name(file.filename or clean_title, ext)
    dest = NOTES_UPLOADS_DIR / f"{note_id}{ext}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)

    uploader_name = actor.display_name or ("Author" if actor.is_author else "SRIT Student")
    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO shared_notes (
                id, uploader_owner_id, uploader_name, title, subject, branch_code, semester,
                description, original_name, stored_path, mime_type, file_size, downloads, is_removed, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
            """,
            (
                note_id, actor.owner_id, uploader_name, clean_title, clean_subject, clean_branch,
                clean_sem, description.strip()[:600], safe_name, str(dest), mime, len(data), now,
            ),
        )

    resp = JSONResponse(
        status_code=201,
        content={"ok": True, "id": note_id, "originalName": safe_name},
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.get("/{note_id}/preview")
def preview_note(note_id: str):
    """Serve safe inline preview for PDF, image, and plain-text notes without incrementing download count."""
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM shared_notes WHERE id = ? AND is_removed = 0",
            (note_id,),
        ).fetchone()
    if not row or not Path(row["stored_path"]).exists():
        raise HTTPException(status_code=404, detail="Note not found.")
    ext = Path(row["original_name"] or "").suffix.lower()
    if ext not in {".pdf", ".png", ".jpg", ".jpeg", ".txt"}:
        raise HTTPException(status_code=415, detail="Inline preview is supported for PDF, PNG, JPG, and TXT notes. Please download to view.")
    return FileResponse(
        path=row["stored_path"],
        media_type=row["mime_type"],
        headers={
            "Content-Disposition": f'inline; filename="{row["original_name"]}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{note_id}/download")
def download_note(note_id: str):
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM shared_notes WHERE id = ? AND is_removed = 0",
            (note_id,),
        ).fetchone()
        if not row or not Path(row["stored_path"]).exists():
            raise HTTPException(status_code=404, detail="Note not found.")
        conn.execute("UPDATE shared_notes SET downloads = downloads + 1 WHERE id = ?", (note_id,))
    return FileResponse(
        path=row["stored_path"],
        media_type=row["mime_type"],
        filename=row["original_name"],
        headers={
            "Content-Disposition": f'attachment; filename="{row["original_name"]}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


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
    with db_session() as conn:
        exists = conn.execute(
            "SELECT id FROM shared_notes WHERE id = ? AND is_removed = 0",
            (note_id,),
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Note not found.")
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
    now = int(time.time())
    with db_session() as conn:
        exists = conn.execute("SELECT id FROM shared_notes WHERE id = ? AND is_removed = 0", (note_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Note not found.")
        conn.execute(
            "INSERT INTO note_reports (note_id, reporter_owner_id, reason, created_at) VALUES (?, ?, ?, ?)",
            (note_id, actor.owner_id, req.reason.strip()[:400], now),
        )
    resp = JSONResponse(content={"ok": True, "message": "Report submitted for Author review."})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.delete("/{note_id}")
def delete_note(note_id: str, request: Request):
    actor = resolve_actor(request, create_guest=False)
    with db_session() as conn:
        row = conn.execute("SELECT * FROM shared_notes WHERE id = ?", (note_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Note not found.")
        if not actor.is_author and row["uploader_owner_id"] != actor.owner_id:
            raise HTTPException(status_code=403, detail="You are not authorized to remove this note.")
        conn.execute("UPDATE shared_notes SET is_removed = 1 WHERE id = ?", (note_id,))
    try:
        Path(row["stored_path"]).unlink(missing_ok=True)
    except OSError:
        pass
    return {"ok": True}
