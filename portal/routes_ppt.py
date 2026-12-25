import copy
import json
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask

from portal.ai_provider import (
    AIProviderError,
    build_deterministic_ppt_slides,
    generate_ppt_outline_with_optional_ai,
)
from portal.auth import attach_guest_cookie_if_needed, resolve_actor
from portal.db import db_session
from portal.models import PptGenerateRequest, PptRegenerateSlideRequest, PptUpdateDeckRequest
from portal.pptx_builder import build_deck_pptx

router = APIRouter(prefix="/api/tools/ppt", tags=["ppt-generator"])


def _safe_filename(title: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("._") or "SRIT_Presentation"
    return f"SRIT_PPT_{clean[:80]}.pptx"


def _load_owned_deck(deck_id: str, owner_id: str) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM ppt_decks WHERE id = ? AND owner_id = ?",
            (deck_id, owner_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Presentation deck not found.")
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
    }


@router.get("/decks")
def list_ppt_decks(request: Request):
    actor = resolve_actor(request, create_guest=True)
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, source_draft_id, title, slide_count, simplicity, tone, created_at, updated_at
            FROM ppt_decks WHERE owner_id = ? ORDER BY updated_at DESC LIMIT 30
            """,
            (actor.owner_id,),
        ).fetchall()
    resp = JSONResponse(
        content={
            "decks": [
                {
                    "id": r["id"],
                    "sourceDraftId": r["source_draft_id"],
                    "title": r["title"],
                    "slideCount": int(r["slide_count"]),
                    "simplicity": r["simplicity"],
                    "tone": r["tone"],
                    "createdAt": r["created_at"],
                    "updatedAt": r["updated_at"],
                }
                for r in rows
            ]
        },
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.post("/generate")
async def generate_ppt_deck(req: PptGenerateRequest, request: Request):
    actor = resolve_actor(request, create_guest=True)

    topic = req.topic.strip()
    course_title = req.courseTitle.strip()
    presenter_name = req.presenterName.strip()
    presenter_roll = req.presenterRoll.strip().upper()
    department = req.department.strip()
    seminar_sections = None

    if req.sourceDraftId:
        with db_session() as conn:
            drow = conn.execute(
                "SELECT report_type, draft_json FROM assignment_drafts WHERE id = ? AND owner_id = ?",
                (req.sourceDraftId, actor.owner_id),
            ).fetchone()
        if not drow:
            raise HTTPException(status_code=404, detail="Selected Seminar draft not found.")
        sdraft = json.loads(drow["draft_json"])
        topic = topic or str(sdraft.get("title") or sdraft.get("topicInput") or "").strip()
        course_title = course_title or str(sdraft.get("courseTitle") or "").strip()
        presenter_name = presenter_name or str(sdraft.get("studentName") or "").strip()
        presenter_roll = presenter_roll or str(sdraft.get("rollNumber") or "").strip()
        department = department or str(sdraft.get("department") or "").strip()
        seminar_sections = sdraft.get("sections") or {}
        if isinstance(sdraft.get("reportPlan"), dict) and isinstance(sdraft["reportPlan"].get("body"), list):
            extracted: dict[str, Any] = {}
            for pg in sdraft["reportPlan"]["body"]:
                if isinstance(pg, (list, tuple)) and len(pg) >= 3:
                    heading_txt = str(pg[0]).strip()
                    paras = [str(b[1]) for b in pg[2] if isinstance(b, (list, tuple)) and len(b) >= 2 and b[0] == "p"]
                    if heading_txt and paras:
                        extracted[heading_txt] = {"paragraphs": paras}
            if extracted:
                seminar_sections = extracted

    if not topic:
        raise HTTPException(status_code=400, detail="Please enter a presentation topic or select a Seminar draft.")

    try:
        slides, ai_used, notice = await generate_ppt_outline_with_optional_ai(
            topic=topic,
            course_title=course_title,
            slide_count=req.slideCount,
            simplicity=req.simplicity,
            tone=req.tone,
            seminar_sections=seminar_sections,
            notes=req.notes,
        )
    except AIProviderError as e:
        raise HTTPException(status_code=e.status_code, detail={"message": e.message, "code": e.code})

    deck_obj = {
        "title": topic,
        "courseTitle": course_title,
        "presenterName": presenter_name,
        "presenterRoll": presenter_roll,
        "department": department,
        "slideCount": req.slideCount,
        "simplicity": req.simplicity,
        "tone": req.tone,
        "theme": "cobalt",
        "slides": slides[: req.slideCount],
    }

    now = int(time.time())
    deck_id = req.deckId or uuid.uuid4().hex[:16]
    with db_session() as conn:
        exists = conn.execute("SELECT id FROM ppt_decks WHERE id = ? AND owner_id = ?", (deck_id, actor.owner_id)).fetchone()
        if exists:
            conn.execute(
                """
                UPDATE ppt_decks
                SET source_draft_id = ?, title = ?, slide_count = ?, simplicity = ?, tone = ?, deck_json = ?, updated_at = ?
                WHERE id = ? AND owner_id = ?
                """,
                (
                    req.sourceDraftId, topic, req.slideCount, req.simplicity, req.tone,
                    json.dumps(deck_obj, ensure_ascii=False), now, deck_id, actor.owner_id,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO ppt_decks (
                    id, owner_id, source_draft_id, title, slide_count, simplicity, tone, deck_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    deck_id, actor.owner_id, req.sourceDraftId, topic, req.slideCount,
                    req.simplicity, req.tone, json.dumps(deck_obj, ensure_ascii=False), now, now,
                ),
            )

    bundle = _load_owned_deck(deck_id, actor.owner_id)
    resp = JSONResponse(
        content={"ok": True, "aiUsed": ai_used, "notice": notice, **bundle},
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.get("/decks/{deck_id}")
def get_ppt_deck(deck_id: str, request: Request):
    actor = resolve_actor(request, create_guest=True)
    bundle = _load_owned_deck(deck_id, actor.owner_id)
    resp = JSONResponse(content=bundle, headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.put("/decks/{deck_id}")
def update_ppt_deck(deck_id: str, req: PptUpdateDeckRequest, request: Request):
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_deck(deck_id, actor.owner_id)
    deck = copy.deepcopy(existing["deck"])

    if req.title is not None:
        deck["title"] = req.title.strip()[:200]
    if req.simplicity is not None:
        deck["simplicity"] = req.simplicity
    if req.tone is not None:
        deck["tone"] = req.tone
    if req.theme is not None and req.theme in ("cobalt", "slate", "emerald"):
        deck["theme"] = req.theme
    if req.slides is not None:
        deck["slides"] = req.slides[:20]
        deck["slideCount"] = len(deck["slides"])
    elif req.slideCount is not None:
        deck["slideCount"] = req.slideCount

    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            UPDATE ppt_decks
            SET title = ?, slide_count = ?, simplicity = ?, tone = ?, deck_json = ?, updated_at = ?
            WHERE id = ? AND owner_id = ?
            """,
            (
                deck["title"], int(deck["slideCount"]), deck["simplicity"], deck["tone"],
                json.dumps(deck, ensure_ascii=False), now, deck_id, actor.owner_id,
            ),
        )
    return _load_owned_deck(deck_id, actor.owner_id)


@router.post("/decks/{deck_id}/regenerate-slide")
async def regenerate_ppt_slide(deck_id: str, req: PptRegenerateSlideRequest, request: Request):
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_deck(deck_id, actor.owner_id)
    deck = copy.deepcopy(existing["deck"])
    slides = deck.get("slides") or []
    if req.slideIndex < 0 or req.slideIndex >= len(slides):
        raise HTTPException(status_code=400, detail="Invalid slideIndex.")

    current_slide = slides[req.slideIndex]
    # Regenerate only the requested slide using the deck's simplicity & tone settings
    fresh_pool = build_deterministic_ppt_slides(
        topic=f"{deck['title']} — {current_slide.get('title', '')}",
        course_title=deck.get("courseTitle", ""),
        slide_count=max(4, len(slides)),
        simplicity=deck["simplicity"],
        tone=deck["tone"],
        notes=req.guidance,
    )
    replacement = copy.deepcopy(fresh_pool[min(req.slideIndex, len(fresh_pool) - 1)])
    replacement["title"] = current_slide.get("title") or replacement["title"]
    if req.guidance.strip():
        replacement.setdefault("bullets", []).append(f"Focus note: {req.guidance.strip()[:120]}")
    slides[req.slideIndex] = replacement
    deck["slides"] = slides

    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            "UPDATE ppt_decks SET deck_json = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
            (json.dumps(deck, ensure_ascii=False), now, deck_id, actor.owner_id),
        )
    return {"ok": True, "slideIndex": req.slideIndex, "slide": replacement, **_load_owned_deck(deck_id, actor.owner_id)}


@router.delete("/decks/{deck_id}")
def delete_ppt_deck(deck_id: str, request: Request):
    actor = resolve_actor(request, create_guest=False)
    _load_owned_deck(deck_id, actor.owner_id)
    with db_session() as conn:
        conn.execute("DELETE FROM ppt_decks WHERE id = ? AND owner_id = ?", (deck_id, actor.owner_id))
    return {"ok": True}


@router.post("/decks/{deck_id}/export/pptx")
def export_ppt_deck(deck_id: str, request: Request):
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_deck(deck_id, actor.owner_id)

    tmp_dir = Path(tempfile.mkdtemp(prefix="srit_pptx_exp_"))
    filename = _safe_filename(existing["title"])
    out_pptx = tmp_dir / filename
    try:
        meta = build_deck_pptx(existing["deck"], out_pptx)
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
        },
        background=BackgroundTask(shutil.rmtree, tmp_dir, True),
    )
