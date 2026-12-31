import asyncio
import base64
import copy
import json
import logging
import re
import shutil
import sqlite3
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask

from portal.ai_provider import (
    AIProviderError,
    generate_ppt_outline_with_optional_ai,
    regenerate_single_ppt_slide_with_optional_ai,
)
from portal.auth import attach_guest_cookie_if_needed, resolve_actor
from portal.db import db_session
from portal.models import (
    PptCancelRequest, PptGenerateRequest, PptImageRequest, PptPreviewRequest,
    PptRegenerateSlideRequest, PptUpdateDeckRequest,
)
from portal.ppt_content import SlideContentError, citation, collect_sources, normalize_image, normalize_slide, text
from portal.ppt_offline import extract_sections
from portal.pptx_builder import THEMES, build_deck_pptx, build_slide_scene, preview_slide
from portal.reliability import CheckpointStore, classify, contained_path, fingerprint

router = APIRouter(prefix="/api/tools/ppt", tags=["ppt-generator"])
logger = logging.getLogger("srit-portal.ppt")

_active: dict[tuple[str, str], asyncio.Task] = {}
_LEASE_SECONDS = 120


def _safe_filename(title: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("._") or "SRIT_Presentation"
    return f"SRIT_PPT_{clean[:80]}.pptx"


@contextmanager
def _write():
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def _ensure_tables(conn):
    conn.execute(
        """CREATE TABLE IF NOT EXISTS ppt_operation_leases (
           lock_key TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
           token TEXT NOT NULL, expires_at REAL NOT NULL)"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS ppt_cancellations (
           owner_id TEXT NOT NULL, request_id TEXT NOT NULL,
           created_at REAL NOT NULL, PRIMARY KEY(owner_id, request_id))"""
    )


def _revision(row) -> str:
    return fingerprint([
        row["id"], row["owner_id"], row["source_draft_id"], row["title"],
        row["slide_count"], row["simplicity"], row["tone"], row["deck_json"],
        row["created_at"], row["updated_at"],
    ])


def _conflict():
    return HTTPException(
        status_code=409,
        detail={
            "code": "PPT_REVISION_CONFLICT",
            "message": "This presentation was changed or deleted by another operation. "
                       "Your unsaved edits are preserved. Reopen the saved presentation before trying again.",
        },
    )


def _cancelled():
    return HTTPException(
        status_code=409,
        detail={"code": "PPT_CANCELLED", "message": "Generation was cancelled. Your saved work is preserved."},
    )


def _row(conn, deck_id: str, owner_id: str):
    row = conn.execute("SELECT * FROM ppt_decks WHERE id=? AND owner_id=?", (deck_id, owner_id)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Presentation deck not found.")
    return row


def _bundle(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "sourceDraftId": row["source_draft_id"],
        "title": row["title"],
        "slideCount": int(row["slide_count"]),
        "simplicity": row["simplicity"],
        "tone": row["tone"],
        "deck": json.loads(row["deck_json"]),
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "revision": _revision(row),
    }


def _load_owned_deck(deck_id: str, owner_id: str) -> dict[str, Any]:
    with db_session() as conn:
        return _bundle(_row(conn, deck_id, owner_id))


def _check_revision(row, expected: str | None):
    if expected is not None and _revision(row) != expected:
        raise _conflict()


def _encode(deck: dict[str, Any]) -> str:
    try:
        encoded = json.dumps(deck, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="Presentation contains invalid data.") from exc
    if len(encoded.encode("utf-8")) > 16 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Presentation is too large. Use fewer or smaller images.")
    return encoded


def _next_deck(deck: dict[str, Any], previous: dict[str, Any] | None = None) -> dict[str, Any]:
    out = copy.deepcopy(deck)
    old = (previous or deck).get("version", 0)
    out["version"] = (old if isinstance(old, int) else 0) + 1
    return out


def _update(conn, row, deck: dict[str, Any], *, source_draft_id: Any = ..., replace_source: bool = False):
    deck = _next_deck(deck, json.loads(row["deck_json"]))
    now = int(time.time())
    source = source_draft_id if replace_source else row["source_draft_id"]
    cur = conn.execute(
        """UPDATE ppt_decks SET source_draft_id=?, title=?, slide_count=?, simplicity=?, tone=?,
           deck_json=?, updated_at=? WHERE id=? AND owner_id=? AND deck_json=?""",
        (source, deck["title"], len(deck["slides"]), deck["simplicity"], deck["tone"],
         _encode(deck), now, row["id"], row["owner_id"], row["deck_json"]),
    )
    if cur.rowcount != 1:
        raise _conflict()
    return _bundle(_row(conn, row["id"], row["owner_id"]))


def _validate_deck(deck: dict[str, Any]):
    try:
        slides = deck.get("slides")
        if not isinstance(slides, list) or not slides:
            raise SlideContentError("Deck must contain at least one slide.")
        for i in range(len(slides)):
            build_slide_scene(deck, i)
    except SlideContentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _acquire(owner: str, keys: list[str], token: str, request_id: str | None):
    now = time.time()
    with _write() as conn:
        _ensure_tables(conn)
        conn.execute("DELETE FROM ppt_operation_leases WHERE expires_at < ?", (now,))
        conn.execute("DELETE FROM ppt_cancellations WHERE created_at < ?", (now - 3600,))
        if request_id and conn.execute(
            "SELECT 1 FROM ppt_cancellations WHERE owner_id=? AND request_id=?", (owner, request_id)
        ).fetchone():
            raise _cancelled()
        for key in keys:
            if conn.execute("SELECT 1 FROM ppt_operation_leases WHERE lock_key=?", (key,)).fetchone():
                raise HTTPException(
                    status_code=409,
                    detail={"code": "PPT_OPERATION_IN_PROGRESS",
                            "message": "This presentation is already being generated or edited. Wait for that operation to finish."},
                )
        for key in keys:
            conn.execute(
                "INSERT INTO ppt_operation_leases(lock_key, owner_id, token, expires_at) VALUES(?,?,?,?)",
                (key, owner, token, now + _LEASE_SECONDS),
            )


def _release(token: str):
    with _write() as conn:
        conn.execute("DELETE FROM ppt_operation_leases WHERE token=?", (token,))


def _assert_commit_allowed(conn, owner: str, keys: list[str], token: str, request_id: str | None):
    if request_id and conn.execute(
        "SELECT 1 FROM ppt_cancellations WHERE owner_id=? AND request_id=?", (owner, request_id)
    ).fetchone():
        raise _cancelled()
    for key in keys:
        row = conn.execute(
            "SELECT token, expires_at FROM ppt_operation_leases WHERE lock_key=?", (key,)
        ).fetchone()
        if not row or row["token"] != token or row["expires_at"] < time.time():
            raise _conflict()


async def _run_operation(request: Request, owner: str, keys: list[str], request_id: str | None, operation):
    token = uuid.uuid4().hex
    _acquire(owner, keys, token, request_id)
    task = None
    watcher = None
    try:
        task = asyncio.create_task(operation(token))
        if request_id:
            _active[(owner, request_id)] = task

        async def watch():
            renewed = time.monotonic()
            while not task.done():
                await asyncio.sleep(.4)
                cancelled = False
                try:
                    cancelled = await request.is_disconnected()
                except (RuntimeError, OSError):
                    pass
                with db_session() as conn:
                    if request_id and conn.execute(
                        "SELECT 1 FROM ppt_cancellations WHERE owner_id=? AND request_id=?",
                        (owner, request_id),
                    ).fetchone():
                        cancelled = True
                if cancelled:
                    task.cancel()
                    return
                if time.monotonic() - renewed > 30:
                    with _write() as conn:
                        conn.execute(
                            "UPDATE ppt_operation_leases SET expires_at=? WHERE token=?",
                            (time.time() + _LEASE_SECONDS, token),
                        )
                    renewed = time.monotonic()

        watcher = asyncio.create_task(watch())
        try:
            return await task
        except asyncio.CancelledError:
            current = asyncio.current_task()
            if current is not None and current.cancelling():
                raise
            raise _cancelled()
    finally:
        if watcher is not None:
            watcher.cancel()
            try:
                await watcher
            except asyncio.CancelledError:
                pass
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        if request_id and _active.get((owner, request_id)) is task:
            _active.pop((owner, request_id), None)
        try:
            _release(token)
        except sqlite3.Error:
            logger.warning("Could not release presentation operation lease.")


def _discard(checkpoint: CheckpointStore):
    try:
        checkpoint.discard()
    except sqlite3.Error:
        logger.warning("Could not clear completed presentation checkpoint.")


def _ai_http(exc: AIProviderError):
    return HTTPException(status_code=exc.status_code, detail={"message": exc.message, "code": exc.code})


@router.get("/decks")
def list_ppt_decks(request: Request):
    actor = resolve_actor(request, create_guest=True)
    with db_session() as conn:
        rows = conn.execute(
            """SELECT id, source_draft_id, title, slide_count, simplicity, tone, created_at, updated_at
               FROM ppt_decks WHERE owner_id=? ORDER BY updated_at DESC LIMIT 30""",
            (actor.owner_id,),
        ).fetchall()
    resp = JSONResponse(
        content={"decks": [
            {
                "id": r["id"], "sourceDraftId": r["source_draft_id"], "title": r["title"],
                "slideCount": int(r["slide_count"]), "simplicity": r["simplicity"], "tone": r["tone"],
                "createdAt": r["created_at"], "updatedAt": r["updated_at"],
            } for r in rows
        ]},
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.get("/session")
def ppt_session(request: Request):
    actor = resolve_actor(request, create_guest=True)
    resp = JSONResponse(
        content={"scope": fingerprint(["ppt-browser-draft", actor.owner_id])},
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.post("/cancel")
async def cancel_ppt_operation(req: PptCancelRequest, request: Request):
    actor = resolve_actor(request, create_guest=False)
    with _write() as conn:
        _ensure_tables(conn)
        conn.execute(
            "INSERT OR REPLACE INTO ppt_cancellations(owner_id, request_id, created_at) VALUES(?,?,?)",
            (actor.owner_id, req.requestId, time.time()),
        )
        completed = conn.execute(
            "SELECT 1 FROM ppt_completed_requests WHERE owner_id=? AND request_id=?",
            (actor.owner_id, req.requestId),
        ).fetchone() if _has_completed_table(conn) else None
    task = _active.get((actor.owner_id, req.requestId))
    if task is not None and not task.done():
        task.cancel()
    return {"ok": True, "completed": bool(completed)}


def _has_completed_table(conn) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ppt_completed_requests'"
    ).fetchone())


def _record_completion(conn, owner: str, request_id: str | None, deck_id: str):
    if not request_id:
        return
    conn.execute(
        """CREATE TABLE IF NOT EXISTS ppt_completed_requests (
           owner_id TEXT NOT NULL, request_id TEXT NOT NULL,
           deck_id TEXT NOT NULL, created_at REAL NOT NULL,
           PRIMARY KEY(owner_id, request_id))"""
    )
    conn.execute("DELETE FROM ppt_completed_requests WHERE created_at < ?", (time.time() - 3600,))
    conn.execute(
        "INSERT INTO ppt_completed_requests(owner_id, request_id, deck_id, created_at) VALUES(?,?,?,?)",
        (owner, request_id, deck_id, time.time()),
    )


def _seminar_material(source_id: str, owner: str):
    from portal import db

    with db_session() as conn:
        drow = conn.execute(
            "SELECT report_type, draft_json FROM assignment_drafts WHERE id=? AND owner_id=?",
            (source_id, owner),
        ).fetchone()
        if not drow:
            raise HTTPException(status_code=404, detail="Selected Seminar draft not found.")
        files = conn.execute(
            """SELECT id, stored_path, caption, kind FROM assignment_files
               WHERE draft_id=? AND owner_id=? ORDER BY sort_order ASC""",
            (source_id, owner),
        ).fetchall()
    draft = json.loads(drow["draft_json"])
    sections = draft.get("sections") or {}
    plan = draft.get("reportPlan")
    if isinstance(plan, dict) and isinstance(plan.get("body"), list):
        extracted = {}
        for pg in plan["body"]:
            if isinstance(pg, (list, tuple)) and len(pg) >= 3 and isinstance(pg[2], list):
                heading = str(pg[0]).strip()
                paras = [str(b[1]) for b in pg[2]
                         if isinstance(b, (list, tuple)) and len(b) >= 2 and b[0] == "p"]
                if heading and paras:
                    if heading in extracted:
                        extracted[heading]["paragraphs"].extend(paras)
                    else:
                        extracted[heading] = {"paragraphs": paras}
        if extracted:
            sections = extracted

    images = []
    total_bytes = 0
    for f in files:
        if f["kind"] not in ("figure", "seminar_photo", "evidence"):
            continue
        try:
            path = contained_path(f["stored_path"], db.PRIVATE_UPLOADS_DIR)
            if not path.is_file() or path.stat().st_size > 2_000_000:
                continue
            raw = path.read_bytes()
            mime = "image/png" if raw.startswith(b"\x89PNG") else (
                "image/webp" if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" else "image/jpeg")
            caption = str(f["caption"] or "")[:180]
            image = normalize_image({
                "data": f"data:{mime};base64," + base64.b64encode(raw).decode("ascii"),
                "alt": caption or "Image from the student's seminar draft",
                "caption": caption,
                "credit": "Student's seminar draft",
            })
            total_bytes += len(image["data"])
            if total_bytes > 6_000_000:
                break
            images.append({"id": f"img_{len(images) + 1}", **image})
        except (OSError, SlideContentError, HTTPException):
            continue
        if len(images) >= 6:
            break
    return draft, sections, images


@router.post("/generate")
async def generate_ppt_deck(req: PptGenerateRequest, request: Request):
    actor = resolve_actor(request, create_guest=True)
    try:
        return await _generate(req, request, actor)
    except Exception as exc:
        # A first-time guest must retain access to checkpoints even when generation fails.
        if not actor.new_guest_cookie:
            raise
        failure = classify(exc)
        detail = exc.detail if isinstance(exc, HTTPException) else f"{failure.message} {failure.action}".strip()
        resp = JSONResponse(status_code=failure.status, content={"detail": detail})
        attach_guest_cookie_if_needed(resp, request, actor)
        return resp


async def _generate(req: PptGenerateRequest, request: Request, actor):
    owner = actor.owner_id
    initial = None
    if req.deckId:
        with db_session() as conn:
            row = conn.execute("SELECT * FROM ppt_decks WHERE id=?", (req.deckId,)).fetchone()
            if row:
                if row["owner_id"] != owner:
                    raise HTTPException(status_code=404, detail="Presentation deck not found.")
                _check_revision(row, req.revision)
                initial = _bundle(row)
            elif req.revision is not None:
                raise _conflict()

    topic = req.topic.strip()
    course_title = req.courseTitle.strip()
    presenter_name = req.presenterName.strip()
    presenter_roll = req.presenterRoll.strip().upper()
    department = req.department.strip()
    seminar_sections = None
    images = []
    references: list[Any] = list(req.references)

    if req.sourceDraftId:
        sdraft, seminar_sections, images = _seminar_material(req.sourceDraftId, owner)
        topic = topic or str(sdraft.get("title") or sdraft.get("topicInput") or "").strip()
        course_title = course_title or str(sdraft.get("courseTitle") or "").strip()
        presenter_name = presenter_name or str(sdraft.get("studentName") or "").strip()
        presenter_roll = presenter_roll or str(sdraft.get("rollNumber") or "").strip()
        department = department or str(sdraft.get("department") or "").strip()
        if isinstance(sdraft.get("references"), list):
            references.extend(sdraft["references"])

    if not topic:
        raise HTTPException(status_code=400, detail="Please enter a presentation topic or select a Seminar draft.")

    try:
        topic = text(topic, "Presentation topic", 240, True)
        course_title = text(course_title, "Course title", 200)
        presenter_name = text(presenter_name, "Presenter name", 160)
        presenter_roll = text(presenter_roll, "Presenter roll number", 80)
        department = text(department, "Department", 200)
        for ref in req.references:
            citation(ref)
    except SlideContentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    from portal.privacy import remember
    remember(presenter_name, presenter_roll)

    sources = collect_sources(req.notes, seminar_sections, references)
    if extract_sections(seminar_sections):
        sources.append({"id": "seminar", "title": "Student's seminar draft"})

    theme = req.theme or (initial["deck"].get("theme", "cobalt") if initial else "cobalt")
    content_inputs = {
        "version": 2, "topic": topic, "courseTitle": course_title,
        "slideCount": req.slideCount, "simplicity": req.simplicity, "tone": req.tone,
        "notes": req.notes, "seminar": seminar_sections, "sources": sources,
        "sourceDraftId": req.sourceDraftId, "deckId": req.deckId,
        "images": [fingerprint(im) for im in images], "theme": theme,
    }
    checkpoint = CheckpointStore(owner, "ppt", content_inputs)
    keys = [f"{owner}:generate:{fingerprint({k: v for k, v in content_inputs.items() if k != 'deckId'})}"]
    if req.deckId:
        keys.append(f"deck:{req.deckId}")
    if req.requestId:
        keys.append(f"{owner}:request:{req.requestId}")

    async def operation(token):
        try:
            slides, ai_used, notice = await generate_ppt_outline_with_optional_ai(
                topic=topic, course_title=course_title, slide_count=req.slideCount,
                simplicity=req.simplicity, tone=req.tone, seminar_sections=seminar_sections,
                notes=req.notes, checkpoint=checkpoint, sources=sources, images=images,
                theme=theme, research=True,
            )
        except AIProviderError as exc:
            raise _ai_http(exc) from exc

        if not isinstance(slides, list) or len(slides) != req.slideCount:
            raise HTTPException(status_code=502, detail="Generation returned an incorrect slide count. Your saved work is preserved.")

        progress = checkpoint.load("progress", lambda v: v if isinstance(v, dict) else None)
        final_sources = copy.deepcopy(progress.get("sources", sources)) if progress else copy.deepcopy(sources)
        from portal.ppt_generation import make_context
        context = make_context(topic=topic, course_title=course_title, notes=req.notes,
                               seminar_sections=seminar_sections, sources=final_sources)
        evidence = progress.get("evidence", context["evidence"]) if progress else context["evidence"]

        # Offline curated citations are also valid sources for subsequent slide regeneration.
        for slide in slides:
            for c in slide.get("citations") or []:
                if not any(s.get("title") == c.get("title") and s.get("url", "") == c.get("url", "")
                           for s in final_sources):
                    final_sources.append({**copy.deepcopy(c), "id": f"local_{len(final_sources) + 1}"})

        # Offline seminar drafts can include the student's own uploaded figures.
        if not ai_used and images:
            _add_offline_image(slides, images[0])

        deck_obj = {
            "title": topic, "courseTitle": course_title, "presenterName": presenter_name,
            "presenterRoll": presenter_roll, "department": department,
            "slideCount": req.slideCount, "simplicity": req.simplicity, "tone": req.tone,
            "theme": theme, "slides": slides, "sources": final_sources,
            "sourceNotes": req.notes, "chartEvidence": evidence,
        }
        _validate_deck(deck_obj)
        # Build and reopen the complete file before committing the generated deck.
        from portal.pptx_builder import _deck_scenes, _serialize
        try:
            await asyncio.to_thread(lambda: _serialize(deck_obj, _deck_scenes(deck_obj)))
        except SlideContentError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        deck_id = req.deckId or uuid.uuid4().hex[:16]
        now = int(time.time())
        with _write() as conn:
            _assert_commit_allowed(conn, owner, keys, token, req.requestId)
            row = conn.execute("SELECT * FROM ppt_decks WHERE id=?", (deck_id,)).fetchone()
            if initial is not None:
                if not row or row["owner_id"] != owner or _revision(row) != initial["revision"]:
                    raise _conflict()
                bundle = _update(conn, row, deck_obj, source_draft_id=req.sourceDraftId, replace_source=True)
            else:
                if row:
                    if row["owner_id"] != owner:
                        raise HTTPException(status_code=404, detail="Presentation deck not found.")
                    raise _conflict()
                deck_obj["version"] = 1
                conn.execute(
                    """INSERT INTO ppt_decks
                       (id, owner_id, source_draft_id, title, slide_count, simplicity, tone, deck_json, created_at, updated_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (deck_id, owner, req.sourceDraftId, topic, req.slideCount, req.simplicity,
                     req.tone, _encode(deck_obj), now, now),
                )
                bundle = _bundle(_row(conn, deck_id, owner))
            _record_completion(conn, owner, req.requestId, deck_id)
        _discard(checkpoint)
        return bundle, ai_used, notice

    bundle, ai_used, notice = await _run_operation(request, owner, keys, req.requestId, operation)
    resp = JSONResponse(content={"ok": True, "aiUsed": ai_used, "notice": notice, **bundle},
                        headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


def _add_offline_image(slides: list[dict[str, Any]], image: dict[str, Any]):
    for i in range(len(slides) - 2, 0, -1):
        s = slides[i]
        if s.get("layout") == "content":
            replacement = copy.deepcopy(s)
            replacement["layout"] = "image"
            replacement["image"] = {k: v for k, v in image.items() if k != "id"}
            try:
                build_slide_scene({"title": slides[0]["title"], "slides": [
                    replacement if j == i else slide for j, slide in enumerate(slides)
                ]}, i)
            except SlideContentError:
                continue
            slides[i] = replacement
            return


@router.get("/decks/{deck_id}")
def get_ppt_deck(deck_id: str, request: Request):
    actor = resolve_actor(request, create_guest=True)
    bundle = _load_owned_deck(deck_id, actor.owner_id)
    resp = JSONResponse(content=bundle, headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


def _manual_slides(slides: list[dict[str, Any]], previous: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not 4 <= len(slides) <= 20:
        raise HTTPException(status_code=422, detail="A presentation must contain between 4 and 20 slides.")
    previous_charts = [s.get("chart") for s in previous if isinstance(s, dict) and s.get("chart")]
    out = []
    for i, raw in enumerate(slides):
        try:
            slide = normalize_slide(raw, generated=False,
                                    default_layout="title" if i == 0 else "content")
            chart = slide.get("chart")
            if chart and chart.get("basis") == "verified" and chart not in previous_charts:
                chart["basis"] = "supplied"
                chart["source"] = "Data edited by the student"
            out.append(slide)
        except SlideContentError as exc:
            raise HTTPException(status_code=422, detail=f"Slide {i + 1}: {exc}") from exc
    return out


@router.put("/decks/{deck_id}")
def update_ppt_deck(deck_id: str, req: PptUpdateDeckRequest, request: Request):
    actor = resolve_actor(request, create_guest=False)
    with _write() as conn:
        row = _row(conn, deck_id, actor.owner_id)
        _check_revision(row, req.revision)
        deck = json.loads(row["deck_json"])
        try:
            if req.title is not None:
                deck["title"] = text(req.title, "Presentation title", 240, True)
            if req.simplicity is not None:
                deck["simplicity"] = req.simplicity
            if req.tone is not None:
                deck["tone"] = req.tone
            if req.theme is not None:
                if req.theme not in THEMES:
                    raise SlideContentError("Choose an available presentation theme.")
                deck["theme"] = req.theme
            if req.slides is not None:
                deck["slides"] = _manual_slides(req.slides, deck.get("slides") or [])
                deck["slideCount"] = len(deck["slides"])
            if req.slideCount is not None and req.slideCount != len(deck.get("slides") or []):
                raise SlideContentError("Slide count must match the slides being saved. Add or remove slides in the editor.")
        except SlideContentError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _update(conn, row, deck)


@router.post("/decks/{deck_id}/regenerate-slide")
async def regenerate_ppt_slide(deck_id: str, req: PptRegenerateSlideRequest, request: Request):
    actor = resolve_actor(request, create_guest=False)
    owner = actor.owner_id
    existing = _load_owned_deck(deck_id, owner)
    if req.revision is not None and req.revision != existing["revision"]:
        raise _conflict()
    deck = copy.deepcopy(existing["deck"])
    slides = deck.get("slides") or []
    if req.slideIndex >= len(slides):
        raise HTTPException(status_code=400, detail="Invalid slideIndex.")

    checkpoint = CheckpointStore(owner, "ppt", {
        "operation": "regenerate", "deckId": deck_id, "revision": existing["revision"],
        "slideIndex": req.slideIndex, "guidance": req.guidance,
    })
    keys = [f"deck:{deck_id}"]
    if req.requestId:
        keys.append(f"{owner}:request:{req.requestId}")

    async def operation(token):
        try:
            replacement, ai_used = await regenerate_single_ppt_slide_with_optional_ai(
                deck=deck, slide_index=req.slideIndex, guidance=req.guidance, checkpoint=checkpoint,
            )
        except AIProviderError as exc:
            raise _ai_http(exc) from exc
        if not isinstance(replacement, dict):
            raise HTTPException(status_code=502, detail="Slide regeneration failed. The original slide is unchanged.")
        updated = copy.deepcopy(deck)
        updated["slides"][req.slideIndex] = replacement
        try:
            build_slide_scene(updated, req.slideIndex)
        except SlideContentError as exc:
            raise HTTPException(status_code=422, detail=f"{exc} The original slide is unchanged.") from exc
        with _write() as conn:
            _assert_commit_allowed(conn, owner, keys, token, req.requestId)
            row = _row(conn, deck_id, owner)
            if _revision(row) != existing["revision"]:
                raise _conflict()
            bundle = _update(conn, row, updated)
            _record_completion(conn, owner, req.requestId, deck_id)
        _discard(checkpoint)
        return {"ok": True, "aiUsed": ai_used, "slideIndex": req.slideIndex,
                "slide": replacement, **bundle}

    return await _run_operation(request, owner, keys, req.requestId, operation)


@router.delete("/decks/{deck_id}")
def delete_ppt_deck(deck_id: str, request: Request, revision: str | None = None):
    actor = resolve_actor(request, create_guest=False)
    with _write() as conn:
        row = _row(conn, deck_id, actor.owner_id)
        _check_revision(row, revision)
        conn.execute("DELETE FROM ppt_decks WHERE id=? AND owner_id=?", (deck_id, actor.owner_id))
    return {"ok": True}


@router.post("/decks/{deck_id}/images")
def upload_ppt_image(deck_id: str, req: PptImageRequest, request: Request):
    actor = resolve_actor(request, create_guest=False)
    _load_owned_deck(deck_id, actor.owner_id)
    try:
        image = normalize_image(req.model_dump())
    except SlideContentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return JSONResponse(content={"image": image}, headers={"Cache-Control": "no-store"})


@router.post("/decks/{deck_id}/preview")
def preview_ppt_deck(deck_id: str, req: PptPreviewRequest, request: Request):
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_deck(deck_id, actor.owner_id)
    deck = req.deck if req.deck is not None else existing["deck"]
    _encode(deck)
    try:
        result = preview_slide(deck, req.slideIndex)
    except SlideContentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result["revision"] = existing["revision"]
    return JSONResponse(content=result, headers={"Cache-Control": "no-store"})


@router.post("/decks/{deck_id}/export/pptx")
def export_ppt_deck(deck_id: str, request: Request, revision: str | None = None):
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_deck(deck_id, actor.owner_id)
    if revision is not None and revision != existing["revision"]:
        raise _conflict()

    tmp_dir = Path(tempfile.mkdtemp(prefix="srit_pptx_exp_"))
    filename = _safe_filename(existing["title"])
    out_pptx = tmp_dir / filename
    try:
        meta = build_deck_pptx(existing["deck"], out_pptx)
        if meta.get("layoutWarnings"):
            raise SlideContentError("The exported presentation failed layout validation.")
    except SlideContentError as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    return FileResponse(
        path=str(out_pptx),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=filename,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-SRIT-Slide-Count": str(meta["slideCount"]),
            "X-SRIT-Layout-Warnings": str(len(meta["layoutWarnings"])),
            "X-SRIT-Deck-Revision": existing["revision"],
        },
        background=BackgroundTask(shutil.rmtree, tmp_dir, True),
    )
