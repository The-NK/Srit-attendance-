import asyncio
import base64
import copy
import datetime
import io
import json
import logging
import math
import re
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from PIL import Image, ImageOps

from portal.ai_provider import get_ai_provider_status
from portal.auth import (
    attach_guest_cookie_if_needed,
    authenticate_user,
    clear_guest_cookie,
    clear_user_cookie,
    register_user,
    require_author,
    resolve_actor,
    set_user_cookie,
)
from portal import incidents
from portal.pdf_engine import checkpoints
from portal.pdf_engine.provenance import ModelMeasurement, UnsupportedMeasurement, UnsupportedQuantity
from portal.pdf_engine.semantic_v9 import PerformanceEvidenceError, check_performance
from portal.db import ASSETS_DIR, PRIVATE_UPLOADS_DIR, db_session
from portal.diagram_renderer import sanitize_and_save_photo
from portal.models import (
    CourseOfferingPayload,
    CreateDraftRequest,
    LoginRequest,
    RegisterRequest,
    RenderPdfRequest,
    StudentProfilePayload,
    TemplateDraftUpdate,
    TemplatePublishRequest,
    TemplateRollbackRequest,
    VALID_PDF_STYLES,
    format_date_ddmmyyyy,
    reject_template_tampering,
    validate_academic_year,
    validate_branch_code,
    validate_pdf_style,
    validate_roll_number_preserve_zeros,
)
from portal.pdf_engine.cache import (
    compute_draft_revision_hash,
    get_or_rasterize_page_png,
    invalidate_draft_renders,
    load_verified_render,
    store_rendered_variants,
)
from portal.pdf_engine import worked_examples
from portal.pdf_engine.layout_recovery import classify_layout, only_sparse, repair_layout
from portal.pdf_engine.planner import build_plan_async, repair_density_async, repair_length_async, sanitize_edited_plan
from portal.pdf_engine.quality_gate import audit_pdf_bytes, ensure_sentence
from portal.pdf_engine.report import (
    DEFAULT_STYLE,
    FieldOverflow,
    KIND_FILES,
    STYLES,
    pdf_lock,
    rasterize_pdf_pages,
    render as render_pdf_bytes,
    seed as canonical_seed,
)
from portal.templates_repo import (
    TEMPLATE_ID,
    compute_template_diff,
    get_latest_published_template,
    get_sorted_department_missions,
    get_sorted_institution_missions,
    get_template_draft,
    list_course_offerings,
    list_template_revisions,
    publish_template_draft,
    rollback_template,
    save_template_asset,
    save_template_draft,
    upsert_course_offering,
)

from contextlib import asynccontextmanager
from portal.report_runtime import run_render
from portal import host_limits
import itertools


@asynccontextmanager
async def _ai_lifespan(app):
    from portal.ai_provider import refresh_models
    discovery = asyncio.create_task(refresh_models())
    try:
        yield
    finally:
        discovery.cancel()
        await asyncio.gather(discovery, return_exceptions=True)


router = APIRouter(lifespan=_ai_lifespan, prefix="/api/tools", tags=["assignments-and-identity"])

MAX_PHOTO_BYTES = 8 * 1024 * 1024  # 8 MB per photo
MAX_TOTAL_PHOTO_BYTES = 11 * 1024 * 1024  # 11 MB combined
MAX_PHOTOS_PER_DRAFT = 8

# Locked leadership/template keys that must NEVER be accepted from student submissions or legacy drafts
IGNORED_LOCKED_KEYS = {
    "principalName",
    "chairpersonName",
    "secretaryName",
    "principal",
    "chair",
    "chairperson",
    "secretary",
    "acknowledgement",
    "topicChapterTitle",
    "hodDesignation",
}


def _safe_filename(name: str, fallback: str = "SRIT_Report") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")
    return (cleaned or fallback)[:75]


def _pdf_filename(title: str, style: str) -> str:
    safe_title = _safe_filename(title, "Report")
    style_cap = style[:1].upper() + style[1:]
    return f"SRIT_{safe_title}_{style_cap}.pdf"


def _default_pages_for_report(report_type: str) -> int:
    if report_type == "mini":
        return 17
    return 9


def _page_limits(report_type: str, content_source: str) -> tuple[int, int]:
    if report_type == "mini":
        return (12, 17) if content_source == "sample" else (12, 24)
    if report_type == "caseStudy":
        return (6, 11) if content_source == "sample" else (6, 18)
    return (9, 9)


def _reference_hods(tpl: dict[str, Any]) -> dict[str, str]:
    ref = tpl.get("mini", {}).get("referenceHods")
    if isinstance(ref, dict):
        return ref
    return canonical_seed["mini"].get("referenceHods", {})


def _reference_hod_designations(tpl: dict[str, Any]) -> dict[str, str]:
    ref = tpl.get("mini", {}).get("referenceHodDesignations")
    if isinstance(ref, dict):
        return ref
    return canonical_seed["mini"].get("referenceHodDesignations", {})


def _default_draft_body(report_type: str, template: dict[str, Any], pdf_style: str = DEFAULT_STYLE) -> dict[str, Any]:
    rubric = None
    if report_type == "caseStudy":
        rubric = copy.deepcopy(template["caseStudy"]["rubric"])
    elif report_type == "seminar":
        rubric = copy.deepcopy(template["seminar"]["rubric"])

    ai_ready = bool(get_ai_provider_status().get("configured"))
    return {
        "reportType": report_type,
        "pdfStyle": pdf_style if pdf_style in STYLES else DEFAULT_STYLE,
        "inputMode": "topic",
        "contentSource": "ai" if ai_ready else "sample",
        "topicInput": "",
        "title": "",
        "titleSuggestion": "",
        "totalPages": _default_pages_for_report(report_type),
        "branchCode": None,  # ALWAYS null on new or duplicated report
        "customBranch": "",
        "customSpecialization": "",
        "customDepartment": "",
        "customVision": "",
        "customMission": "",
        "academicYear": None,  # ALWAYS null on new or duplicated report
        "studentName": "",
        "rollNumber": "",
        "yearOfStudy": "",
        "semester": "",
        "section": "",
        "classLine": "",
        "department": "",
        "courseTitle": "",
        "courseCode": "",
        "courseType": "Theory",
        "regulation": "SRIT R23",
        "assessmentLabel": "CAA",
        "guideName": "",
        "guideQualifications": "",
        "guideDesignation": "",
        "coordinatorName": "",
        "hodName": "",
        "date": "",
        "place": template["institution"].get("location", "Ananthapuramu"),
        "presentationDate": "",
        "durationValue": "",
        "durationUnit": "Minutes",
        "duration": "",
        "mode": "Offline",
        "sdgs": [],
        "notes": "",
        "rubric": rubric,
        "references": [],
        "reportPlan": None,
        "unresolvedQuestions": [],
    }


def _migrate_draft_body(draft_data: dict[str, Any], report_type: str, template: dict[str, Any]) -> dict[str, Any]:
    """Safely upgrade legacy drafts without losing student work, while stripping stale locked fields."""
    out = copy.deepcopy(draft_data) if isinstance(draft_data, dict) else {}
    for locked_key in IGNORED_LOCKED_KEYS:
        out.pop(locked_key, None)
    if out.get("pdfStyle") not in STYLES:
        out["pdfStyle"] = DEFAULT_STYLE
    if out.get("inputMode") not in ("topic", "title"):
        out["inputMode"] = "title" if str(out.get("title") or "").strip() else "topic"
    if out.get("contentSource") not in ("ai", "sample"):
        out["contentSource"] = "ai" if get_ai_provider_status().get("configured") else "sample"
    if not str(out.get("topicInput") or "").strip() and str(out.get("title") or "").strip():
        out["topicInput"] = str(out.get("title")).strip()
    if not isinstance(out.get("totalPages"), int):
        try:
            out["totalPages"] = int(out.get("totalPages") or _default_pages_for_report(report_type))
        except (TypeError, ValueError):
            out["totalPages"] = _default_pages_for_report(report_type)
    if report_type in ("caseStudy", "seminar") and not out.get("rubric"):
        out["rubric"] = copy.deepcopy(template[report_type]["rubric"])
    if not out.get("classLine"):
        parts = [str(out.get(k) or "").strip() for k in ("yearOfStudy", "semester", "section")]
        joined = ", ".join(x for x in parts if x)
        if joined:
            out["classLine"] = joined
    out.setdefault("customBranch", "")
    out.setdefault("customSpecialization", "")
    out.setdefault("customDepartment", "")
    out.setdefault("customVision", "")
    out.setdefault("customMission", "")
    out.setdefault("titleSuggestion", "")
    out.setdefault("reportPlan", None)
    out.setdefault("unresolvedQuestions", [])
    out.setdefault("references", [])
    out.setdefault("sdgs", [])
    return out


def _load_owned_draft(draft_id: str, owner_id: str) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM assignment_drafts WHERE id = ? AND owner_id = ?",
            (draft_id, owner_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Draft not found.")
        files = conn.execute(
            "SELECT * FROM assignment_files WHERE draft_id = ? AND owner_id = ? ORDER BY sort_order ASC, created_at ASC",
            (draft_id, owner_id),
        ).fetchall()

    pinned_template = json.loads(row["pinned_template_json"])
    raw_draft = json.loads(row["draft_json"])
    draft_data = _migrate_draft_body(raw_draft, row["report_type"], pinned_template)
    latest_rev, latest_tpl = get_latest_published_template()
    template_diff = (
        compute_template_diff(pinned_template, latest_tpl)
        if int(row["template_revision"]) < latest_rev
        else []
    )
    files_list = [
        {
            "id": f["id"],
            "kind": f["kind"],
            "originalName": f["original_name"],
            "storedPath": f["stored_path"],
            "mimeType": f["mime_type"],
            "width": f["width"],
            "height": f["height"],
            "rotation": f["rotation"],
            "caption": f["caption"],
            "isGeotagged": bool(f["is_geotagged"]),
            "sortOrder": f["sort_order"],
            "url": f"/api/tools/assignments/drafts/{row['id']}/files/{f['id']}",
        }
        for f in files
    ]
    rev_hash = compute_draft_revision_hash(
        report_type=row["report_type"],
        draft_data=draft_data,
        template_revision=int(row["template_revision"]),
        files=files_list,
    )
    return {
        "id": row["id"],
        "reportType": row["report_type"],
        "branchCode": row["branch_code"],
        "academicYear": row["academic_year"],
        "templateId": row["template_id"],
        "templateRevision": int(row["template_revision"]),
        "latestTemplateRevision": latest_rev,
        "hasTemplateUpdate": int(row["template_revision"]) < latest_rev and bool(template_diff),
        "templateDiff": template_diff,
        "pinnedTemplate": pinned_template,
        "draft": draft_data,
        "revisionHash": rev_hash,
        "files": files_list,
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def _strip_internal_file_paths(draft_bundle: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(draft_bundle)
    for f in out.get("files", []):
        f.pop("storedPath", None)
    return out


# ==================== IDENTITY & OPTIONAL PROFILE ====================


@router.get("/me")
def get_portal_me(request: Request):
    actor = resolve_actor(request, create_guest=True)
    profile = None
    with db_session() as conn:
        row = conn.execute("SELECT * FROM student_profiles WHERE owner_id = ?", (actor.owner_id,)).fetchone()
        if row:
            profile = {
                "name": row["name"],
                "rollNumber": row["roll_number"],
                "branchCode": row["branch_code"],
                "yearOfStudy": row["year_of_study"],
                "semester": row["semester"],
                "section": row["section"],
                "consentToReuse": bool(row["consent_to_reuse"]),
            }
    resp = JSONResponse(
        content={
            "isAuthenticatedUser": actor.is_authenticated_user,
            "isAuthor": actor.is_author,
            "user": (
                {"id": actor.user_id, "email": actor.email, "displayName": actor.display_name}
                if actor.is_authenticated_user
                else None
            ),
            "profile": profile,
            "ai": get_ai_provider_status(),
            "pdfEngine": "reportlab-a4",
            "sessionExpired": bool(getattr(request.state, "student_session_expired", False)),
        },
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.get("/assignments/config")
def get_assignments_config():
    rev, tpl = get_latest_published_template()
    ai_status = get_ai_provider_status()
    return JSONResponse(
        content={
            "templateRevision": rev,
            "workedExamples": worked_examples.TOPICS,
            "defaultStyle": DEFAULT_STYLE,
            "styles": STYLES,
            "ai": ai_status,
            "aiConfigured": bool(ai_status.get("configured")),
            "branches": tpl["branches"],
            "referenceHods": _reference_hods(tpl),
            "referenceHodDesignations": _reference_hod_designations(tpl),
            "rubric": {
                "caseStudy": tpl["caseStudy"]["rubric"],
                "seminar": tpl["seminar"]["rubric"],
            },
            "pageRanges": {
                "mini": {"min": 12, "max": 24, "exampleMin": 12, "exampleMax": 17, "default": 17},
                "caseStudy": {"min": 6, "max": 18, "exampleMin": 6, "exampleMax": 11, "default": 9},
                "seminar": {"fixed": 9, "default": 9},
            },
        },
        headers={"Cache-Control": "no-store"},
    )


@router.post("/auth/register")
def portal_register(req: RegisterRequest, request: Request):
    user = register_user(req.email, req.password, req.displayName)
    resp = JSONResponse(content={"ok": True, "user": user}, headers={"Cache-Control": "no-store"})
    set_user_cookie(resp, request, user["id"])
    return resp


@router.post("/auth/login")
def portal_login(req: LoginRequest, request: Request):
    user = authenticate_user(req.email, req.password)
    resp = JSONResponse(content={"ok": True, "user": user}, headers={"Cache-Control": "no-store"})
    set_user_cookie(resp, request, user["id"])
    return resp


@router.post("/auth/logout")
def portal_logout(request: Request):
    from portal.auth import revoke_user_session

    revoke_user_session(request)
    resp = JSONResponse(content={"ok": True}, headers={"Cache-Control": "no-store"})
    clear_user_cookie(resp, request)
    return resp


@router.post("/guest/clear")
def clear_guest_data(request: Request):
    """Clear all server-side private guest drafts, uploads, PDF caches, assistant chats, and PPT decks."""
    actor = resolve_actor(request, create_guest=False)
    if actor.owner_id.startswith("guest:") and actor.owner_id != "guest:anonymous":
        with db_session() as conn:
            draft_rows = conn.execute(
                "SELECT id FROM assignment_drafts WHERE owner_id = ?",
                (actor.owner_id,),
            ).fetchall()
            for dr in draft_rows:
                invalidate_draft_renders(actor.owner_id, dr["id"])
                checkpoints.remove_draft(actor.owner_id, dr["id"])
            files = conn.execute(
                "SELECT stored_path FROM assignment_files WHERE owner_id = ?",
                (actor.owner_id,),
            ).fetchall()
            for f in files:
                try:
                    Path(f["stored_path"]).unlink(missing_ok=True)
                except OSError:
                    pass
            conn.execute("DELETE FROM assignment_drafts WHERE owner_id = ?", (actor.owner_id,))
            conn.execute("DELETE FROM student_profiles WHERE owner_id = ?", (actor.owner_id,))
            conn.execute("DELETE FROM assistant_messages WHERE owner_id = ?", (actor.owner_id,))
            conn.execute(
                "UPDATE assistant_clear_versions SET version = version + 1 WHERE owner_id = ?",
                (actor.owner_id,),
            )
            conn.execute("DELETE FROM ppt_decks WHERE owner_id = ?", (actor.owner_id,))
            conn.execute("DELETE FROM tool_checkpoints WHERE owner_id = ?", (actor.owner_id,))
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ppt_operation_leases'").fetchone():
                conn.execute("DELETE FROM ppt_operation_leases WHERE owner_id = ?", (actor.owner_id,))
        incidents.forget(actor.owner_id)
    resp = JSONResponse(content={"ok": True, "cleared": True}, headers={"Cache-Control": "no-store"})
    clear_guest_cookie(resp, request)
    return resp


@router.post("/profile")
def save_student_profile(req: StudentProfilePayload, request: Request):
    actor = resolve_actor(request, create_guest=True)
    if not req.consentToReuse:
        raise HTTPException(
            status_code=400,
            detail="Explicit consent is required to save and reuse your optional profile.",
        )
    roll = validate_roll_number_preserve_zeros(req.rollNumber, required=False)
    _, tpl = get_latest_published_template()
    bcode = validate_branch_code(req.branchCode, tpl, required=False) if req.branchCode.strip() else ""
    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO student_profiles (owner_id, name, roll_number, branch_code, year_of_study, semester, section, consent_to_reuse, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT(owner_id) DO UPDATE SET
                name=excluded.name, roll_number=excluded.roll_number, branch_code=excluded.branch_code,
                year_of_study=excluded.year_of_study, semester=excluded.semester, section=excluded.section,
                consent_to_reuse=1, updated_at=excluded.updated_at
            """,
            (
                actor.owner_id,
                req.name.strip()[:100],
                roll,
                bcode or "",
                req.yearOfStudy.strip()[:30],
                req.semester.strip()[:30],
                req.section.strip()[:20],
                now,
            ),
        )
    resp = JSONResponse(
        content={
            "ok": True,
            "profile": {
                "name": req.name.strip()[:100],
                "rollNumber": roll,
                "branchCode": bcode or "",
                "yearOfStudy": req.yearOfStudy.strip()[:30],
                "semester": req.semester.strip()[:30],
                "section": req.section.strip()[:20],
                "consentToReuse": True,
            },
        },
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.delete("/profile")
def delete_student_profile(request: Request):
    actor = resolve_actor(request, create_guest=False)
    with db_session() as conn:
        conn.execute("DELETE FROM student_profiles WHERE owner_id = ?", (actor.owner_id,))
    return {"ok": True}


# ==================== TEMPLATE REGISTRY & AUTHOR TEMPLATE EDITOR ====================


@router.get("/templates/current")
def get_current_template():
    rev, data = get_latest_published_template()
    return JSONResponse(
        content={"revision": rev, "template": data},
        headers={"Cache-Control": "no-store"},
    )


@router.get("/templates/branch/{branch_code}")
def get_branch_preview(branch_code: str, revision: Optional[int] = Query(default=None)):
    """Read-only server-owned branch record + institution block for immediate preview below Branch selector."""
    pub_rev, tpl = get_latest_published_template()
    if revision is not None:
        from portal.templates_repo import get_template_by_revision

        loaded = get_template_by_revision(revision)
        if loaded:
            tpl = loaded
            pub_rev = revision
    code = validate_branch_code(branch_code, tpl, required=True)
    assert code is not None
    branch_rec = tpl["branches"].get(code)
    if branch_rec is None:
        raise HTTPException(status_code=404, detail="No institutional template is available for this custom branch.")
    return JSONResponse(
        content={
            "revision": pub_rev,
            "branchCode": code,
            "branch": branch_rec,
            "referenceHod": _reference_hods(tpl).get(code, ""),
            "departmentMissions": [
                {"key": raw_k, "label": disp, "text": txt}
                for raw_k, disp, txt in get_sorted_department_missions(branch_rec)
            ],
            "institution": {
                "name": tpl["institution"]["name"],
                "vision": tpl["institution"]["vision"],
                "missions": [
                    {"key": mk, "text": mt}
                    for mk, mt in get_sorted_institution_missions(tpl["institution"])
                ],
            },
        },
        headers={"Cache-Control": "no-store"},
    )


@router.get("/course-offerings")
def get_course_offerings(branchCode: Optional[str] = None, academicYear: Optional[str] = None):
    return {"offerings": list_course_offerings(branch_code=branchCode, academic_year=academicYear)}


@router.post("/admin/course-offerings")
def admin_save_course_offering(req: CourseOfferingPayload, request: Request):
    require_author(request)
    _, tpl = get_latest_published_template()
    validate_branch_code(req.branchCode, tpl, required=True)
    saved = upsert_course_offering(req)
    return {"ok": True, "offering": saved}


@router.get("/admin/templates")
def admin_get_templates(request: Request):
    require_author(request)
    rev, pub = get_latest_published_template()
    return {
        "publishedRevision": rev,
        "published": pub,
        "draft": get_template_draft(),
        "revisions": list_template_revisions(),
    }


@router.post("/admin/templates/draft")
def admin_save_template_draft(req: TemplateDraftUpdate, request: Request):
    require_author(request)
    saved = save_template_draft(req.data, note=req.note, actor_label="author")
    return {"ok": True, **saved}


@router.post("/admin/templates/publish")
def admin_publish_template(req: TemplatePublishRequest, request: Request):
    require_author(request)
    pub = publish_template_draft(note=req.note, actor_label="author")
    return {"ok": True, **pub}


@router.post("/admin/templates/rollback")
def admin_rollback_template(req: TemplateRollbackRequest, request: Request):
    require_author(request)
    rolled = rollback_template(req.targetRevision, actor_label="author")
    return {"ok": True, **rolled}


@router.post("/admin/templates/assets")
async def admin_upload_template_asset(
    request: Request,
    kind: str = Form(...),
    file: UploadFile = File(...),
):
    require_author(request)
    if kind not in ("logo", "letterhead"):
        raise HTTPException(status_code=400, detail="Asset kind must be 'logo' or 'letterhead'.")
    raw = await file.read()
    if not raw or len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Asset image must be between 1 byte and 5 MB.")
    dest = ASSETS_DIR / f"{kind}_{uuid.uuid4().hex[:10]}.jpg"
    try:
        sanitize_and_save_photo(raw, dest)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    asset_id = save_template_asset(kind, file.filename or dest.name, "image/jpeg", str(dest), "author")
    return {"ok": True, "assetId": asset_id, "kind": kind}


# ==================== ASSIGNMENT DRAFTS CRUD ====================


@router.get("/assignments/drafts")
def list_assignment_drafts(request: Request):
    actor = resolve_actor(request, create_guest=True)
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, report_type, branch_code, academic_year, template_revision, title, draft_json, created_at, updated_at
            FROM assignment_drafts WHERE owner_id = ? ORDER BY updated_at DESC LIMIT 50
            """,
            (actor.owner_id,),
        ).fetchall()
    drafts_out = []
    for r in rows:
        try:
            dj = json.loads(r["draft_json"])
        except Exception:
            dj = {}
        drafts_out.append(
            {
                "id": r["id"],
                "reportType": r["report_type"],
                "branchCode": r["branch_code"],
                "academicYear": r["academic_year"],
                "templateRevision": r["template_revision"],
                "title": r["title"] or dj.get("topicInput") or "",
                "pdfStyle": dj.get("pdfStyle") if dj.get("pdfStyle") in STYLES else DEFAULT_STYLE,
                "totalPages": dj.get("totalPages") or _default_pages_for_report(r["report_type"]),
                "createdAt": r["created_at"],
                "updatedAt": r["updated_at"],
            }
        )
    resp = JSONResponse(content={"drafts": drafts_out}, headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.post("/assignments/drafts")
def create_assignment_draft(req: CreateDraftRequest, request: Request):
    actor = resolve_actor(request, create_guest=True)
    pdf_style = validate_pdf_style(req.pdfStyle, default=DEFAULT_STYLE)
    rev, tpl = get_latest_published_template()
    draft_body = _default_draft_body(req.reportType, tpl, pdf_style=pdf_style)

    if req.duplicateFromId:
        src = _load_owned_draft(req.duplicateFromId, actor.owner_id)
        if src["reportType"] != req.reportType:
            raise HTTPException(status_code=400, detail="Cannot duplicate across different report types.")
        draft_body = copy.deepcopy(src["draft"])
        # CRITICAL CONTRACT: Every new or duplicated report has NO selected academic year
        draft_body["academicYear"] = None
        if req.reportType == "mini":
            draft_body["branchCode"] = None
            draft_body["customBranch"] = ""
            draft_body["customSpecialization"] = ""
            draft_body["customDepartment"] = ""
            draft_body["customVision"] = ""
            draft_body["customMission"] = ""
            draft_body["department"] = ""
            draft_body["coordinatorName"] = ""
            draft_body["hodName"] = ""

    draft_id = uuid.uuid4().hex[:16]
    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO assignment_drafts (
                id, owner_id, report_type, branch_code, academic_year,
                template_id, template_revision, pinned_template_json, draft_json, title, created_at, updated_at
            ) VALUES (?, ?, ?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                draft_id,
                actor.owner_id,
                req.reportType,
                TEMPLATE_ID,
                rev,
                json.dumps(tpl, ensure_ascii=False),
                json.dumps(draft_body, ensure_ascii=False),
                draft_body.get("title") or draft_body.get("topicInput") or "",
                now,
                now,
            ),
        )

    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    resp = JSONResponse(content=bundle, status_code=201, headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.get("/assignments/drafts/{draft_id}")
def get_assignment_draft(draft_id: str, request: Request):
    actor = resolve_actor(request, create_guest=True)
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    resp = JSONResponse(content=bundle, headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.put("/assignments/drafts/{draft_id}")
async def update_assignment_draft(draft_id: str, request: Request):
    actor = resolve_actor(request, create_guest=True)
    raw = await request.json()
    if not isinstance(raw, dict):
        raise HTTPException(status_code=400, detail="Draft payload must be a JSON object.")
    reject_template_tampering(raw)

    existing = _load_owned_draft(draft_id, actor.owner_id)
    report_type = existing["reportType"]
    pinned_tpl = existing["pinnedTemplate"]
    incoming = raw.get("draft") if isinstance(raw.get("draft"), dict) else raw

    merged = copy.deepcopy(existing["draft"])
    for locked_key in IGNORED_LOCKED_KEYS:
        merged.pop(locked_key, None)

    allowed_fields = {
        "pdfStyle",
        "inputMode",
        "contentSource",
        "topicInput",
        "title",
        "titleSuggestion",
        "totalPages",
        "branchCode",
        "customBranch",
        "customSpecialization",
        "customDepartment",
        "customVision",
        "customMission",
        "academicYear",
        "studentName",
        "rollNumber",
        "yearOfStudy",
        "semester",
        "section",
        "classLine",
        "department",
        "courseTitle",
        "courseCode",
        "courseType",
        "regulation",
        "assessmentLabel",
        "guideName",
        "guideQualifications",
        "guideDesignation",
        "coordinatorName",
        "hodName",
        "date",
        "place",
        "presentationDate",
        "durationValue",
        "durationUnit",
        "duration",
        "mode",
        "sdgs",
        "notes",
        "rubric",
        "references",
        "reportPlan",
        "sections",
        "unresolvedQuestions",
    }

    prev_branch = merged.get("branchCode")
    non_style_changed = False

    for k in allowed_fields:
        if k in incoming:
            if k == "pdfStyle":
                merged["pdfStyle"] = validate_pdf_style(incoming["pdfStyle"])
            else:
                if merged.get(k) != incoming[k]:
                    non_style_changed = True
                merged[k] = incoming[k]

    # Validate inputMode & contentSource
    if merged.get("inputMode") not in ("topic", "title"):
        raise HTTPException(status_code=422, detail="Choose 'topic' or 'title' input mode.")
    if merged.get("contentSource") not in ("ai", "sample"):
        raise HTTPException(status_code=422, detail="Choose 'ai' or 'sample' content source.")

    # Validate totalPages integer control
    if "totalPages" in incoming:
        tp_raw = incoming["totalPages"]
        if isinstance(tp_raw, bool) or (isinstance(tp_raw, str) and not tp_raw.strip().isdigit()):
            raise HTTPException(status_code=422, detail="Choose a whole number of pages.")
        try:
            tp_int = int(tp_raw)
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(status_code=422, detail="Choose a whole number of pages.")
        if isinstance(tp_raw, float) and tp_raw != tp_int:
            raise HTTPException(status_code=422, detail="Choose a whole number of pages.")
        if report_type == "mini" and not (12 <= tp_int <= 24):
            raise HTTPException(status_code=422, detail="Mini Project total PDF pages must be between 12 and 24.")
        if report_type == "caseStudy" and not (6 <= tp_int <= 18):
            raise HTTPException(status_code=422, detail="Case Study total PDF pages must be between 6 and 18.")
        merged["totalPages"] = 9 if report_type == "seminar" else tp_int

    # Keep title and topicInput synchronized in title mode
    if merged.get("inputMode") == "title" and "topicInput" in incoming and "title" not in incoming:
        merged["title"] = str(merged.get("topicInput") or "").strip()
    elif "title" in incoming and "topicInput" not in incoming and not merged.get("topicInput"):
        merged["topicInput"] = str(merged.get("title") or "").strip()

    # Validate academicYear if non-empty
    if merged.get("academicYear"):
        merged["academicYear"] = validate_academic_year(merged["academicYear"], required=True)
    else:
        merged["academicYear"] = None

    # Validate roll number if non-empty (preserving leading zeroes!)
    if merged.get("rollNumber"):
        merged["rollNumber"] = validate_roll_number_preserve_zeros(merged["rollNumber"], required=False)

    # Validate branchCode against pinned template (or CUSTOM)
    if merged.get("branchCode"):
        validated_branch = validate_branch_code(merged["branchCode"], pinned_tpl, required=False)
        merged["branchCode"] = validated_branch
        if validated_branch != prev_branch and validated_branch:
            all_ref_hods = _reference_hods(pinned_tpl)
            other_ref_hods = {
                v.casefold()
                for kb, v in all_ref_hods.items()
                if kb != validated_branch and v
            }
            if validated_branch == "CUSTOM":
                if "customDepartment" not in incoming or incoming.get("customDepartment") == existing["draft"].get("customDepartment"):
                    merged["customDepartment"] = ""
                merged["department"] = str(merged.get("customDepartment") or "").strip()
                if report_type == "mini":
                    if "coordinatorName" not in incoming or incoming.get("coordinatorName") == existing["draft"].get("coordinatorName"):
                        merged["coordinatorName"] = ""
                    if (
                        "hodName" not in incoming
                        or incoming.get("hodName") == existing["draft"].get("hodName")
                        or str(merged.get("hodName") or "").strip().casefold() in other_ref_hods
                    ):
                        merged["hodName"] = ""
            else:
                official_dept = pinned_tpl["branches"][validated_branch]["department"]
                merged["department"] = official_dept
                if "customDepartment" not in incoming or incoming.get("customDepartment") == existing["draft"].get("customDepartment"):
                    merged["customDepartment"] = official_dept
                if report_type == "mini":
                    # Populate approved reference HOD only if this branch has one; ALWAYS clear other branches' reference HODs
                    if "coordinatorName" not in incoming or incoming.get("coordinatorName") == existing["draft"].get("coordinatorName"):
                        merged["coordinatorName"] = ""
                    if (
                        "hodName" not in incoming
                        or incoming.get("hodName") == existing["draft"].get("hodName")
                        or str(merged.get("hodName") or "").strip().casefold() in other_ref_hods
                    ):
                        merged["hodName"] = all_ref_hods.get(validated_branch, "")
    else:
        merged["branchCode"] = None

    # Normalize dates without inventing missing dates
    if merged.get("date"):
        merged["date"] = format_date_ddmmyyyy(merged["date"])
    if merged.get("presentationDate"):
        merged["presentationDate"] = format_date_ddmmyyyy(merged["presentationDate"])

    # Enforce blank awarded scores on any rubric edit (faculty-only!)
    if isinstance(merged.get("rubric"), list):
        sanitized_rubric = []
        for row in merged["rubric"][:5]:
            if isinstance(row, list) and len(row) >= 2:
                max_m = int(row[1]) if str(row[1]).isdigit() else 2
                sanitized_rubric.append([str(row[0]).strip()[:62], max(1, min(100, max_m)), None])
        if sanitized_rubric:
            merged["rubric"] = sanitized_rubric

    now = int(time.time())
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute(
            "SELECT draft_json, report_type, pinned_template_json FROM assignment_drafts WHERE id = ? AND owner_id = ?",
            (draft_id, actor.owner_id),
        ).fetchone()
        if not current:
            raise HTTPException(status_code=404, detail="Draft not found.")
        latest = _migrate_draft_body(
            json.loads(current["draft_json"]), current["report_type"],
            json.loads(current["pinned_template_json"]),
        )
        if latest != existing["draft"]:
            # Apply only this request's changes to the newest saved draft.
            changes = {
                k: merged[k] for k in merged
                if k not in existing["draft"] or merged[k] != existing["draft"][k]
            }
            latest.update(changes)
            merged = latest
        conn.execute(
            """
            UPDATE assignment_drafts
            SET branch_code = ?, academic_year = ?, draft_json = ?, title = ?, updated_at = ?
            WHERE id = ? AND owner_id = ?
            """,
            (
                merged.get("branchCode"),
                merged.get("academicYear"),
                json.dumps(merged, ensure_ascii=False),
                str(merged.get("title") or merged.get("topicInput") or "").strip()[:240],
                now,
                draft_id,
                actor.owner_id,
            ),
        )

    if non_style_changed:
        invalidate_draft_renders(actor.owner_id, draft_id)

    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    resp = JSONResponse(content=bundle, headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.post("/assignments/drafts/{draft_id}/upgrade-template")
def upgrade_draft_template(draft_id: str, request: Request):
    """Explicitly upgrade an older draft to the latest published template revision after viewing the diff."""
    actor = resolve_actor(request, create_guest=True)
    _load_owned_draft(draft_id, actor.owner_id)
    latest_rev, latest_tpl = get_latest_published_template()
    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            UPDATE assignment_drafts
            SET template_revision = ?, pinned_template_json = ?, updated_at = ?
            WHERE id = ? AND owner_id = ?
            """,
            (latest_rev, json.dumps(latest_tpl, ensure_ascii=False), now, draft_id, actor.owner_id),
        )
    invalidate_draft_renders(actor.owner_id, draft_id)
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    resp = JSONResponse(content=bundle, headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.delete("/assignments/drafts/{draft_id}")
def delete_assignment_draft(draft_id: str, request: Request):
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_draft(draft_id, actor.owner_id)
    invalidate_draft_renders(actor.owner_id, draft_id)
    checkpoints.remove_draft(actor.owner_id, draft_id)
    for f in existing.get("files", []):
        try:
            Path(f["storedPath"]).unlink(missing_ok=True)
        except OSError:
            pass
    with db_session() as conn:
        conn.execute("DELETE FROM assignment_drafts WHERE id = ? AND owner_id = ?", (draft_id, actor.owner_id))
    return {"ok": True}


# ==================== PRIVATE PHOTO / FILE UPLOADS (EXIF/GPS STRIPPED) ====================


@router.post("/assignments/drafts/{draft_id}/files")
async def upload_assignment_photo(
    draft_id: str,
    request: Request,
    file: UploadFile = File(...),
    kind: str = Form(default="seminar_photo"),
    caption: str = Form(default=""),
    isGeotagged: bool = Form(default=False),
    rotation: int = Form(default=0),
):
    actor = resolve_actor(request, create_guest=True)
    existing = _load_owned_draft(draft_id, actor.owner_id)
    if kind not in ("seminar_photo", "figure", "evidence"):
        raise HTTPException(status_code=400, detail="Invalid file kind.")
    if len(existing["files"]) >= MAX_PHOTOS_PER_DRAFT:
        raise HTTPException(status_code=400, detail=f"Use up to {MAX_PHOTOS_PER_DRAFT} photos per report.")

    raw = await file.read()
    if not raw or len(raw) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=400, detail="Image must be between 1 byte and 8 MB.")

    existing_bytes = sum(
        Path(f["storedPath"]).stat().st_size
        for f in existing["files"]
        if f.get("storedPath") and Path(f["storedPath"]).exists()
    )
    if existing_bytes + len(raw) > MAX_TOTAL_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="Use smaller images, up to 11 MB combined.")

    file_id = uuid.uuid4().hex[:14]
    dest = PRIVATE_UPLOADS_DIR / draft_id / f"{file_id}.jpg"
    try:
        w, h, mime = sanitize_and_save_photo(raw, dest, rotation=rotation)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    sort_order = len(existing["files"])
    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO assignment_files (
                id, draft_id, owner_id, kind, original_name, stored_path, mime_type,
                width, height, rotation, caption, is_geotagged, sort_order, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                file_id,
                draft_id,
                actor.owner_id,
                kind,
                _safe_filename(file.filename or "photo.jpg") + ".jpg",
                str(dest),
                mime,
                w,
                h,
                0,
                caption.strip()[:180],
                int(bool(isGeotagged)),
                sort_order,
                now,
            ),
        )

    invalidate_draft_renders(actor.owner_id, draft_id)
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    created_file = next((f for f in bundle["files"] if f["id"] == file_id), None)
    resp = JSONResponse(
        content={"ok": True, "fileId": file_id, "file": created_file, "files": bundle["files"], "revisionHash": bundle["revisionHash"]},
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.get("/assignments/drafts/{draft_id}/files/{file_id}")
def get_assignment_file(draft_id: str, file_id: str, request: Request):
    """Serve private assignment upload strictly to its verified owner (never public)."""
    actor = resolve_actor(request, create_guest=False)
    with db_session() as conn:
        row = conn.execute(
            "SELECT stored_path, mime_type FROM assignment_files WHERE id = ? AND draft_id = ? AND owner_id = ?",
            (file_id, draft_id, actor.owner_id),
        ).fetchone()
    if not row or not Path(row["stored_path"]).exists():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(row["stored_path"], media_type=row["mime_type"], headers={"Cache-Control": "private, no-store"})


@router.patch("/assignments/drafts/{draft_id}/files/{file_id}")
async def update_assignment_file(draft_id: str, file_id: str, request: Request):
    actor = resolve_actor(request, create_guest=False)
    body = await request.json()
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM assignment_files WHERE id = ? AND draft_id = ? AND owner_id = ?",
            (file_id, draft_id, actor.owner_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="File not found.")
        rotation = int(body.get("rotation", row["rotation"])) % 360
        caption = str(body.get("caption", row["caption"])).strip()[:180]
        is_geo = int(bool(body.get("isGeotagged", bool(row["is_geotagged"]))))
        sort_order = int(body.get("sortOrder", row["sort_order"]))
        conn.execute(
            """
            UPDATE assignment_files SET rotation = ?, caption = ?, is_geotagged = ?, sort_order = ?
            WHERE id = ? AND draft_id = ? AND owner_id = ?
            """,
            (rotation, caption, is_geo, sort_order, file_id, draft_id, actor.owner_id),
        )
    invalidate_draft_renders(actor.owner_id, draft_id)
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    return {"ok": True, "files": bundle["files"], "revisionHash": bundle["revisionHash"]}


@router.post("/assignments/drafts/{draft_id}/files/reorder")
async def reorder_assignment_files(draft_id: str, request: Request):
    actor = resolve_actor(request, create_guest=False)
    body = await request.json()
    order = body.get("fileIds") or []
    if not isinstance(order, list):
        raise HTTPException(status_code=400, detail="fileIds must be a list.")
    _load_owned_draft(draft_id, actor.owner_id)
    with db_session() as conn:
        for idx, fid in enumerate(order):
            conn.execute(
                "UPDATE assignment_files SET sort_order = ? WHERE id = ? AND draft_id = ? AND owner_id = ?",
                (idx, str(fid), draft_id, actor.owner_id),
            )
    invalidate_draft_renders(actor.owner_id, draft_id)
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    return {"ok": True, "files": bundle["files"], "revisionHash": bundle["revisionHash"]}


@router.delete("/assignments/drafts/{draft_id}/files/{file_id}")
def delete_assignment_file(draft_id: str, file_id: str, request: Request):
    actor = resolve_actor(request, create_guest=False)
    with db_session() as conn:
        row = conn.execute(
            "SELECT stored_path FROM assignment_files WHERE id = ? AND draft_id = ? AND owner_id = ?",
            (file_id, draft_id, actor.owner_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="File not found.")
        conn.execute("DELETE FROM assignment_files WHERE id = ? AND draft_id = ? AND owner_id = ?", (file_id, draft_id, actor.owner_id))
    try:
        Path(row["stored_path"]).unlink(missing_ok=True)
    except OSError:
        pass
    invalidate_draft_renders(actor.owner_id, draft_id)
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    return {"ok": True, "files": bundle["files"], "revisionHash": bundle["revisionHash"]}


# ==================== REAL A4 PDF GENERATION, PREVIEW & IMMUTABLE DOWNLOAD ====================


def _load_prepared_seminar_photos(files: list[dict[str, Any]]) -> list[bytes]:
    photos: list[bytes] = []
    for f in files[:MAX_PHOTOS_PER_DRAFT]:
        spath = f.get("storedPath")
        lost = "An uploaded photo is missing or damaged. Remove it and upload it again."
        if not spath or not Path(spath).exists():
            raise ValueError(lost)
        raw = Path(spath).read_bytes()
        rot = int(f.get("rotation") or 0) % 360
        photos.append(_prepare_photo(raw, rot, lost))
    return photos


@host_limits.one_decode
def _prepare_photo(raw: bytes, rot: int, lost: str) -> bytes:
    try:
        with Image.open(io.BytesIO(raw)) as pic:
            pic = ImageOps.exif_transpose(pic).convert("RGB")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValueError(lost) from None
    if rot:
        pic = pic.rotate(-rot, expand=True)
    pic.thumbnail((1800, 1800))
    buf = io.BytesIO()
    pic.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def _prepare_render_input(existing: dict[str, Any], style_override: Optional[str]) -> dict[str, Any]:
    kind = existing["reportType"]
    tpl = existing["pinnedTemplate"]
    draft = existing["draft"]

    style = validate_pdf_style(style_override if style_override is not None else draft.get("pdfStyle"), default=DEFAULT_STYLE)
    source = str(draft.get("contentSource") or "ai").strip()
    if source not in ("ai", "sample"):
        raise ValueError("Choose AI generation or the Trigonometry example.")
    mode_input = str(draft.get("inputMode") or "topic").strip()
    if mode_input not in ("topic", "title"):
        raise ValueError("Choose 'I have a topic' or 'I have a title'.")

    topic_or_title = str(draft.get("topicInput") or draft.get("title") or "").strip()
    if not topic_or_title:
        raise ValueError("Enter a topic or exact title before generating the PDF.")
    if len(topic_or_title) > 135 or re.search(r"[\x00-\x1f]", topic_or_title):
        raise ValueError("Keep the topic or title under 135 characters with no control characters.")
    worked = source == "sample" and worked_examples.matches(kind, topic_or_title)
    if (
        source == "sample"
        and not worked
        and not re.search(r"trig(?:o)?nometry|trigonometric|tower height", topic_or_title, re.I)
    ):
        from portal.ai_provider import get_ai_provider_status

        if not get_ai_provider_status()["configured"]:
            raise ValueError(
                "AI generation is currently unavailable. Choose trigonometry or a listed worked example, "
                "or try this subject again when AI generation is available."
            )
        raise ValueError(
            "Choose trigonometry or a listed worked example. For another subject, switch Content source to Generate with AI."
        )

    branch_code = str(draft.get("branchCode") or "").strip().upper()
    custom_branch = str(draft.get("customBranch") or "").strip()
    custom_spec = str(draft.get("customSpecialization") or "").strip()
    custom_dept_raw = str(draft.get("customDepartment") or "").strip()
    custom_vision = str(draft.get("customVision") or "").strip()
    custom_mission = str(draft.get("customMission") or "").strip()

    if branch_code == "CUSTOM":
        if not (custom_branch or custom_dept_raw):
            raise ValueError("Enter your branch or department name.")
        if not custom_branch:
            custom_branch = re.sub(r"^Department\s+of\s+", "", custom_dept_raw, flags=re.I).strip()
            m_sp = re.search(r"\(([^)]+)\)\s*$", custom_branch)
            if m_sp and not custom_spec:
                custom_spec = m_sp.group(1).strip()
                custom_branch = custom_branch[: m_sp.start()].strip()
        if not custom_dept_raw:
            custom_dept = ("Department of " + custom_branch + (f" ({custom_spec})" if custom_spec else "")).strip()
        elif not re.match(r"^Department\s+of\s+", custom_dept_raw, flags=re.I):
            custom_dept = "Department of " + custom_dept_raw
        else:
            custom_dept = custom_dept_raw
    elif branch_code in tpl["branches"]:
        official_dept = tpl["branches"][branch_code]["department"]
        if custom_dept_raw and custom_dept_raw != official_dept:
            if not re.match(r"^Department\s+of\s+", custom_dept_raw, flags=re.I):
                custom_dept = "Department of " + custom_dept_raw
            else:
                custom_dept = custom_dept_raw
        else:
            # Leave empty when identical to official seed so Original cover keeps full branch+specialization lines
            custom_dept = ""
        custom_vision = ""
        custom_mission = ""
    else:
        raise ValueError("Select a branch.")

    for cf_name, cf_val in [
        ("customBranch", custom_branch),
        ("customSpecialization", custom_spec),
        ("customDepartment", custom_dept),
    ]:
        if len(cf_val) > 135 or re.search(r"[\x00-\x1f]", cf_val):
            raise ValueError(f"Invalid value for {cf_name}.")
    for cm_name, cm_val in [("customVision", custom_vision), ("customMission", custom_mission)]:
        if len(cm_val) > 480:
            raise ValueError(f"Keep {cm_name} within 480 characters.")

    year = str(draft.get("academicYear") or "").strip()
    if not re.fullmatch(r"[0-9]{4}-[0-9]{4}", year) or int(year[-4:]) != int(year[:4]) + 1:
        raise ValueError("Select a consecutive academic year (e.g. 2026-2027).")

    student = str(draft.get("studentName") or "").strip()
    if not student or len(re.findall(r"[A-Za-z]", student)) < 2:
        raise ValueError("Complete the student name field with a valid name.")
    roll = str(draft.get("rollNumber") or "").strip().upper()
    if not roll or not re.fullmatch(r"[0-9A-Za-z-]{3,24}", roll):
        raise ValueError("Check your roll number (3–24 letters, digits, or hyphens).")

    lo, hi = _page_limits(kind, source)
    if worked:
        lo = hi = worked_examples.TOPICS[kind][1]
    pages = 9 if kind == "seminar" else int(draft.get("totalPages") or _default_pages_for_report(kind))
    if not (lo <= pages <= hi):
        raise ValueError(f"Choose a total of {lo} to {hi} pages.")

    guide = str(draft.get("guideName") or "").strip()
    guide_desig = str(draft.get("guideDesignation") or "").strip()
    coord = str(draft.get("coordinatorName") or "").strip()
    hod = str(draft.get("hodName") or "").strip()
    hod_desig = ""

    if kind == "mini":
        if not guide:
            raise ValueError("Complete the guide name field.")
        if not hod:
            raise ValueError("Complete the HOD name field.")
        # Prevent another branch's auto-filled reference HOD (e.g. CAD's Dr. C. Sasikala)
        # from leaking onto ECE/MEC/CIVIL/EEE/CSE/CSM/CUSTOM reports after a branch switch.
        all_ref_hods = _reference_hods(tpl)
        other_ref_hods = {
            v.casefold()
            for kb, v in all_ref_hods.items()
            if kb != branch_code and v
        }
        if hod.casefold() in other_ref_hods:
            raise ValueError(
                "The HOD name still matches another branch's default. "
                "Please enter the HOD name for your selected department."
            )
        # Guard against accidentally truncated HOD names like "Dr. C. Sas" or single initials
        hod_clean = re.sub(r"^(?:Dr|Prof|Mr|Ms|Mrs|Smt|Sri)\.?\s+", "", hod, flags=re.I).strip()
        hod_parts = [pt for pt in re.split(r"[\s.]+", hod_clean) if pt]
        if len(hod_clean) < 4 or (
            len(hod_parts) >= 2
            and len(hod_parts[-1]) <= 3
            and hod_parts[-1].lower() not in ("rao", "roy", "das", "dey", "sen", "ali", "dev", "pal", "raj", "lal", "ram")
        ):
            raise ValueError('Please enter the complete HOD name (it looks cut off, e.g., "Dr. C. Sas").')
        # Keep coordinator separate in saved draft; fall back to guide at render time when blank
        # and prevent stale demo coordinator values from leaking into real student certificates.
        if not coord or (coord == "Example Coordinator" and guide != "Example Guide"):
            coord = guide
        ref_hod = all_ref_hods.get(branch_code, "") if branch_code in tpl["branches"] else ""
        if ref_hod and hod == ref_hod:
            hod_desig = _reference_hod_designations(tpl).get(branch_code, "")

    class_line = str(draft.get("classLine") or "").strip()
    if not class_line:
        class_line = ", ".join(
            str(draft.get(k) or "").strip()
            for k in ("yearOfStudy", "semester", "section")
            if str(draft.get(k) or "").strip()
        )
    course = str(draft.get("courseTitle") or "").strip()
    course_code = str(draft.get("courseCode") or "").strip()
    course_type = str(draft.get("courseType") or "Theory").strip()
    regulation = str(draft.get("regulation") or "SRIT R23").strip()

    if kind in ("caseStudy", "seminar"):
        for val, label in [
            (course, "course title"),
            (course_code, "course code"),
            (coord, "course coordinator"),
            (class_line, "class, semester, section"),
            (regulation, "regulation"),
            (course_type, "course type"),
        ]:
            if not val:
                raise ValueError(f"Complete the {label} field.")

    pres_date = ""
    duration_str = ""
    mode = str(draft.get("mode") or "Offline").strip()
    sdgs_str = ""
    photos: list[bytes] = []
    raw_sdgs = draft.get("sdgs")
    if isinstance(raw_sdgs, list):
        sdg_tokens = [str(s).strip() for s in raw_sdgs if str(s).strip()]
    else:
        sdg_tokens = [s.strip() for s in str(raw_sdgs or "").split(",") if s.strip()]
    if sdg_tokens and all(re.fullmatch(r"(?:SDG\s*)?(?:[1-9]|1[0-7])", tok, re.I) for tok in sdg_tokens):
        sdgs_str = ", ".join(sdg_tokens)

    if kind == "seminar":
        if not guide:
            raise ValueError("Complete the guide name field.")
        raw_pdate = str(draft.get("presentationDate") or "").strip()
        if not raw_pdate:
            raise ValueError("Complete the presentation date field.")
        pres_date = format_date_ddmmyyyy(raw_pdate)
        m_pyr = re.search(r"(\d{4})$", pres_date)
        if m_pyr and not (2000 <= int(m_pyr.group(1)) <= 2100):
            raise ValueError("Enter a valid presentation date year (2000–2100).")

        dur_raw = str(draft.get("durationValue") or draft.get("duration") or "").strip()
        dur_match = re.search(r"\d+", dur_raw)
        if not dur_match or not (0 < int(dur_match.group(0)) <= 1440):
            raise ValueError("Enter presentation duration in minutes (1–1440).")
        duration_str = f"{int(dur_match.group(0))} minutes"

        if mode not in ("Online", "Offline"):
            raise ValueError("Presentation mode must be Offline or Online.")

        if not sdg_tokens or not all(re.fullmatch(r"(?:SDG\s*)?(?:[1-9]|1[0-7])", tok, re.I) for tok in sdg_tokens):
            raise ValueError("Enter SDGs 1 to 17 separated by commas.")
        photos = _load_prepared_seminar_photos(existing.get("files", []))

    raw_date = str(draft.get("date") or "").strip()
    date_str = format_date_ddmmyyyy(raw_date) if raw_date else ""
    if date_str:
        m_dyr = re.search(r"(\d{4})$", date_str)
        if m_dyr and not (2000 <= int(m_dyr.group(1)) <= 2100):
            raise ValueError("Enter a valid submission date year (2000–2100).")
    place = str(draft.get("place") or tpl["institution"].get("location", "Ananthapuramu")).strip()

    rubric = None
    if kind in ("caseStudy", "seminar"):
        raw_rubric = draft.get("rubric") or tpl[kind]["rubric"]
        if not isinstance(raw_rubric, list) or len(raw_rubric) != 5:
            raise ValueError("Use five evaluation criteria.")
        rubric = []
        for item in raw_rubric:
            lbl = str(item[0]).strip()
            mk = int(item[1])
            if not (0 < len(lbl) <= 62 and 1 <= mk <= 100):
                raise ValueError("Invalid evaluation rubric criterion or marks.")
            rubric.append([lbl, mk, None])

    notes = str(draft.get("notes") or "").strip()
    if len(notes) > 2200:
        raise ValueError("Keep supporting notes within 2200 characters.")
    for fld_name, fld_val in [
        ("student", student),
        ("guide", guide),
        ("designation", guide_desig),
        ("coordinator", coord),
        ("hod", hod),
        ("place", place),
        ("course", course),
        ("courseCode", course_code),
        ("classLine", class_line),
    ]:
        if len(fld_val) > 135 or re.search(r"[\x00-\x1f]", fld_val):
            raise ValueError(f"Invalid value for {fld_name}.")

    return {
        "kind": kind,
        "style": style,
        "source": source,
        "modeInput": mode_input,
        "input": topic_or_title,
        "branch": branch_code,
        "customBranch": custom_branch,
        "customSpecialization": custom_spec,
        "customDepartment": custom_dept,
        "customVision": custom_vision,
        "customMission": custom_mission,
        "year": year,
        "student": student,
        "studentName": student,
        "roll": roll,
        "rollNumber": roll,
        "guide": guide,
        "designation": guide_desig,
        "coordinator": coord,
        "hod": hod,
        "hodDesignation": hod_desig,
        "assessment": str(draft.get("assessmentLabel") or "CAA").strip()[:30] or "CAA",
        "place": place,
        "date": date_str,
        "pages": pages,
        "course": course,
        "courseTitle": course,
        "courseCode": course_code,
        "courseType": course_type,
        "classLine": class_line,
        "regulation": regulation,
        "presentationDate": pres_date,
        "duration": duration_str,
        "mode": mode,
        "sdgs": sdgs_str,
        "rubric": rubric,
        "photos": photos,
        "notes": notes,
        "userRefs": draft.get("references") or [],
    }


# In-memory owner-scoped async render job registry (prevents Render 100s HTTP proxy timeouts & streams real stage progress)
_render_jobs: dict[str, dict[str, Any]] = {}
RENDER_JOB_TTL_SECONDS = 900  # 15 minutes
RENDER_JOB_MAX_ITEMS = 120
RENDER_JOBS_ACTIVE = host_limits.ACTIVE_JOBS
RENDER_JOBS_QUEUED = host_limits.QUEUED_JOBS
RENDER_QUEUE_WAIT = host_limits.QUEUE_WAIT
_QUEUED_STAGE = "Queued. Waiting for other reports to finish…"
RENDER_JOB_INLINE_BYTES = host_limits.INLINE_BYTES


def _job_active(job) -> bool:
    task = job.get("task")
    if task is not None:
        return not task.done()
    return job.get("status") == "running"


def _prune_render_jobs() -> None:
    now = time.time()
    expired = [
        jid for jid, job in _render_jobs.items()
        if now - float(job.get("updatedAt", now)) > RENDER_JOB_TTL_SECONDS and not _job_active(job)
    ]
    for jid in expired:
        _render_jobs.pop(jid, None)
    if len(_render_jobs) > RENDER_JOB_MAX_ITEMS:
        oldest = sorted(_render_jobs.items(), key=lambda kv: float(kv[1].get("updatedAt", 0)))
        for jid, job in oldest[: len(_render_jobs) - RENDER_JOB_MAX_ITEMS]:
            if not _job_active(job):
                _render_jobs.pop(jid, None)
    for jid in host_limits.excess(_render_jobs, RENDER_JOB_INLINE_BYTES):
        if not _job_active(_render_jobs[jid]):
            _render_jobs.pop(jid, None)


def _render_work():
    """(photo weights of running generations, generations waiting in arrival order)."""
    work = [j for j in list(_render_jobs.values()) if _job_active(j)]
    work += [e for e in list(_direct_renders.values()) if not e["task"].done()]
    waiting = sorted((w for w in work if w.get("turn")), key=lambda w: w["turn"])
    return [w.get("weight", 0) for w in work if not w.get("turn")], waiting


_render_turns = itertools.count(1)


def _admit_render(existing) -> dict:
    """Admit new work, or give it a place in the bounded queue. Refuse only when that is full."""
    active, waiting = _render_work()
    weight = host_limits.photo_bytes(existing.get("files"))
    if not waiting and host_limits.admits(active, weight, RENDER_JOBS_ACTIVE):
        return {"weight": weight, "turn": 0}
    if len(waiting) >= RENDER_JOBS_QUEUED:
        raise HTTPException(status_code=503, detail="Several reports are being generated. Please retry shortly.")
    return {"weight": weight, "turn": next(_render_turns)}


async def _await_turn(entry) -> None:
    """Hold queued work before its pipeline, and so before any provider call."""
    if not entry["turn"]:
        return
    loop = asyncio.get_running_loop()
    deadline = loop.time() + RENDER_QUEUE_WAIT
    while True:
        active, waiting = _render_work()
        if waiting and waiting[0] is entry and host_limits.admits(active, entry["weight"], RENDER_JOBS_ACTIVE):
            entry["turn"] = 0
            return
        if loop.time() >= deadline:
            raise HTTPException(status_code=503, detail="Several reports are being generated. Please retry shortly.")
        await asyncio.sleep(0.2)


class _QualityAuditError(ValueError):
    """Internal error carrying per-style audit failures so the bounded repair loop can inspect every sparse page."""

    def __init__(
        self,
        failures: list[tuple[str, str]],
        fills: Optional[dict[int, list[float]]] = None,
        coverage: Optional[dict[int, float]] = None,
    ) -> None:
        self.failures = failures
        self.fills = fills or {}
        self.coverage = coverage or {}
        st, err = failures[0]
        super().__init__(f"Quality check failed ({st}): {err}")


def _render_binaries_sync(
    d: dict[str, Any],
    plan: dict[str, Any],
    styles_to_render: list[str],
    pinned_tpl: dict[str, Any],
) -> tuple[dict[str, bytes], dict[str, Any], dict[str, dict[str, Any]], bool]:
    # Repair punctuation in older saved plans before looking up the PDF by plan hash.
    for blocks in [plan.get("abstract", []), *(page[2] for page in plan["body"])]:
        for idx, block in enumerate(blocks):
            if block[0] == "fig" and isinstance(block[2], str):
                caption = ensure_sentence(block[2])
                if caption != block[2]:
                    blocks[idx] = ("fig", block[1], caption, *block[3:])
    from .pdf_engine import evidence as evidence_contract

    subject_contract = evidence_contract.trusted(plan.get("evidenceContract"))
    if subject_contract and (
        subject_contract.get("topic") != d.get("input", "") or subject_contract.get("kind") != d["kind"]
    ):
        subject_contract = None
    if d["source"] == "ai":
        from .pdf_engine.provenance import verify_claims

        from .pdf_engine.academic import example, audit

        topic = d.get("input", "")
        from .pdf_engine.subject_review import validate_example

        # Older saved reports can still use the server's established equations.
        if subject_contract is None:
            subject_contract = evidence_contract.build_contract(d)
        token = evidence_contract.active.set(subject_contract)
        from .pdf_engine.provenance import extended_checks

        # Saved reports retain the quantity checks under which they were generated.
        quantity_token = extended_checks.set(plan.get("quantityPolicy") == 2)
        try:
            check_performance(plan)
            verify_claims(plan, d.get("notes", ""), example(topic) or validate_example(plan))
            audit(topic, plan)
            issues = evidence_contract.integrity_issues(plan, d)
            if issues:
                raise ValueError(issues[0])
        finally:
            extended_checks.reset(quantity_token)
            evidence_contract.active.reset(token)
    if subject_contract is None:
        plan.pop("evidenceContract", None)
    plan["evidenceLedger"] = evidence_contract.build_ledger(
        plan, d, subject_contract or evidence_contract.build_contract(d)
    )

    def checked_pdf(style):
        data = {**d, "style": style}
        try:
            binary = checkpoints.render(render_pdf_bytes, data, plan, template=pinned_tpl)
            if isinstance(binary, bytes) and binary.startswith(b"%PDF-") and binary.rstrip().endswith(b"%%EOF"):
                return binary
        except (checkpoints.InvalidRender, TimeoutError):
            pass
        # An interrupted or truncated local export gets one uncached rebuild.
        # Do not retry the provider or redo the other styles.
        incidents.repair("render-rebuild")
        binary = render_pdf_bytes(data, plan, template=pinned_tpl)
        if not (isinstance(binary, bytes) and binary.startswith(b"%PDF-") and binary.rstrip().endswith(b"%%EOF")):
            raise checkpoints.InvalidRender("Could not build a complete PDF for this style.")
        return binary

    with pdf_lock:
        binaries = {st: checked_pdf(st) for st in styles_to_render}
    photo_pages = math.ceil(len(d.get("photos", [])) / 2) if d["kind"] == "seminar" else 0
    exp_pages = d["pages"] if d["kind"] != "seminar" else 9 + photo_pages
    strict = True
    qa_by_style: dict[str, dict[str, Any]] = {}
    failures: list[tuple[str, str]] = []
    for st, pdf_bytes in binaries.items():
        qa = audit_pdf_bytes(
            pdf_bytes,
            expected_pages=exp_pages,
            kind=d["kind"],
            style=st,
            plan=plan,
            photo_pages=photo_pages,
            strict_fill=strict,
        )
        qa["academicReview"] = "unverified"
        qa["scoreScope"] = "automated checks only"
        qa_by_style[st] = qa
        if not qa.get("ok") or qa.get("errors"):
            for err in qa.get("errors") or ["Quality gate rejected the rendered PDF."]:
                failures.append((st, err))
    if failures:
        fills: dict[int, list[float]] = {}
        coverage: dict[int, float] = {}
        for qa in qa_by_style.values():
            for page, pct in (qa.get("fill") or {}).items():
                fills.setdefault(int(page), []).append(float(pct) / 100)
            for row in qa.get("page_metrics") or []:
                page = int(row["page"])
                band = float(row["band_coverage_pct"]) / 100
                coverage[page] = min(coverage.get(page, band), band)
        raise _QualityAuditError(failures, fills, coverage)
    primary_qa = qa_by_style.get(d["style"]) or next(iter(qa_by_style.values()))
    return binaries, primary_qa, qa_by_style, strict


def _checkpoint_key(existing, req):
    inputs = _prepare_render_input(existing, req.style)
    # Every request renders all three styles, so the selected style does not change the work.
    inputs = {k: v for k, v in inputs.items() if k != "style"}
    return checkpoints.digest(checkpoints.pack((
        inputs, existing["pinnedTemplate"], req.action,
        existing["draft"].get("reportPlan") if req.action == "rerender" else None,
    )))


def _request_fingerprint(existing, req):
    return checkpoints.digest((
        existing["revisionHash"], req.action, req.includeAll, req.includeInlinePages,
        None if req.includeAll else (req.style or existing["draft"].get("pdfStyle")),
    ))


_direct_renders: dict[tuple[str, str], dict[str, Any]] = {}


def _length_repairable(message: str) -> bool:
    """Render failures that a bounded length repair can resolve."""
    return any(token in message.lower() for token in ("too long", "overflow", "shorten the opening summary"))


async def _recover_generated_layout(d, plan, failures, overflow_attempts, allow_fit=True):
    """Repair duplicated pages and refit clipped or overflowing generated layout."""
    outcome = repair_layout(plan, d["kind"], failures, d["pages"])
    if outcome["changed"]:
        return True
    if not allow_fit:
        return False
    for page in outcome["overflow_pages"][:2]:
        message = f"Content on page {page} is too long. Shorten it and regenerate."
        use_ai = overflow_attempts.get(message, 0) < 2 and sum(overflow_attempts.values()) < 6
        if await repair_length_async(
            d["kind"], plan, message, allow_sentence_fallback=True, allow_ai=use_ai,
        ):
            if use_ai:
                overflow_attempts[message] = overflow_attempts.get(message, 0) + 1
            return True
    return False


_STUDENT_SAFE_REWRITES = (
    (re.compile(r"Please regenerate\.?", re.I), "Resume to continue from the saved work."),
    (re.compile(r"Regenerate this section\.?", re.I), "Resume to continue from the saved work."),
    (re.compile(r"Check every value and unit\.?", re.I), "A generated chart value could not be verified."),
    (re.compile(r"supply independently verified evidence\.?", re.I), "A generated performance claim could not be verified."),
    (re.compile(r"Shorten the code example[^.]*\.?", re.I), "The generated code example needs another check."),
    (re.compile(r"revise the figure caption[^.]*\.?", re.I), "A generated figure caption could not be verified against its source."),
    (re.compile(r"Provide a complete(?:, shorter)? (?:phrase|equation)[^.]*\.?", re.I),
     "A generated phrase or equation could not be verified."),
    (re.compile(r"Duplicated sentence on pages[^.]*\.?", re.I),
     "A generated page repeated earlier wording."),
    (re.compile(r"Contents entry[^.]*\.?", re.I),
     "A generated contents entry could not be matched to its page."),
    (re.compile(r"text outside the printable area[^.]*\.?", re.I),
     "Generated text did not stay inside the printable page."),
    (re.compile(r"overlapping text[^.]*\.?", re.I),
     "Generated text overlapped on the page."),
)


def _student_safe_academic_detail(text: str) -> str:
    """Keep the failure visible without asking the student to edit generator-written content."""
    cleaned = str(text or "")
    for pattern, replacement in _STUDENT_SAFE_REWRITES:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned[:1500]


def _internal_render_error(exc: Exception) -> HTTPException:
    import logging
    from .reliability import classify, new_reference

    reference = getattr(exc, "safe_reference", None) or incidents.current_reference() or new_reference()
    logging.getLogger(__name__).error(
        "Assignment rendering failed reference=%s type=%s", reference, type(exc).__name__
    )
    failure = classify(exc)
    status = failure.status if failure.status in (429, 502, 503, 504) else 500
    message = failure.message if status != 500 else "Could not render PDF."
    error = HTTPException(
        status_code=status,
        detail=f"{message} Retry to continue from your saved work. Reference: {reference}.",
    )
    error.safe_reference = reference
    return error


def _safe_job_error(exc: HTTPException) -> tuple[str, dict]:
    from .reliability import classify, new_reference, unsafe_detail

    failure = classify(exc)
    reference = getattr(exc, "safe_reference", None) or new_reference()
    detail = exc.detail
    if isinstance(detail, dict):
        detail = detail.get("message") or failure.message
    if exc.status_code >= 500:
        # Internal errors created above already contain a safe reference.
        if getattr(exc, "safe_reference", None):
            message = str(detail)
            reference = exc.safe_reference
            if reference not in message:
                message = f"{failure.message} {failure.action} Reference: {reference}."
        else:
            message = f"{failure.message} {failure.action} Reference: {reference}."
    elif not isinstance(detail, str) or unsafe_detail(detail):
        message = f"The submitted request could not be processed. Reference: {reference}."
    else:
        message = _student_safe_academic_detail(detail)[:1500]
        if getattr(exc, "safe_reference", None) and reference not in message:
            message = f"{message} Reference: {reference}."
    logging.getLogger(__name__).warning(
        "Assignment job failed reference=%s status=%s code=%s", reference, exc.status_code,
        incidents.safe_code(failure.code),
    )
    details = {**failure.as_dict(), "message": message, "reference": reference}
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", str(failure.code)):
        details["code"] = f"HTTP_{exc.status_code}"
    if failure.code == "RECOVERY_EXHAUSTED":
        details.update(reference=getattr(exc, "safe_reference", reference), resumable=False)
        if getattr(exc, "fresh_start", False):
            details["freshStart"] = True
    return message, details


async def _execute_render_pipeline(owner_id, draft_id, req, progress_cb=None, job_id=None):
    from . import ai_provider, job_metrics

    metrics = job_metrics.start()
    timeline = incidents.begin(owner_id, getattr(req, "action", "other"), "background" if job_id else "direct")
    outcome, preflight, error = "failed", {}, None
    try:
        try:
            report = ai_provider.preflight_capabilities()
            preflight = {name: row.get("state") for name, row in report["capabilities"].items()}
            incidents.capabilities(report, ai_provider.get_ai_provider_status().get("providerChain"))
        except Exception:
            pass  # Diagnostics only; keep whatever was read.
        result = await _run_render_pipeline(owner_id, draft_id, req, progress_cb, job_id)
        outcome = "done"
        return result
    except asyncio.CancelledError:
        outcome = "cancelled"
        raise
    except HTTPException as exc:
        error = exc
        outcome = getattr(getattr(exc, "failure", None), "code", "") or str(exc.status_code)
        raise
    except Exception as exc:
        error = exc
        raise
    finally:
        reference = incidents.finish(timeline, metrics, error, cancelled=outcome == "cancelled")
        try:
            logging.getLogger(__name__).info("Assignment job metrics %s", json.dumps({
                "outcome": outcome, "preflight": preflight, "storage": checkpoints.durability(),
                **({"reference": reference} if reference else {}), **incidents.loggable(metrics.snapshot()),
            }, sort_keys=True))
            if getattr(metrics, "pages", None):
                from . import stage_budget

                logging.getLogger(__name__).info("Assignment stage budget %s", json.dumps(
                    stage_budget.assess(incidents.loggable(metrics.snapshot()), metrics.pages), sort_keys=True))
        except Exception:
            pass
        job_metrics.stop()


async def _run_render_pipeline(owner_id, draft_id, req, progress_cb=None, job_id=None):
    existing = _load_owned_draft(draft_id, owner_id)
    default_id = checkpoints.digest((owner_id, draft_id))[:32]
    selected_id = job_id or req.jobId or default_id
    identity = (owner_id, draft_id, selected_id)
    try:
        key = _checkpoint_key(existing, req)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    budget = _recovery_budget(owner_id, draft_id, req, existing)
    reference = budget.exhausted() if budget else None
    fresh = bool(reference and req.freshStart and budget.take_fresh_start())
    if reference and not fresh:
        incidents.exhausted(budget, blocked=True)
        raise _exhausted_error(reference, budget.can_start_fresh())
    from .pdf_engine.publication import delivery

    with delivery(), checkpoints.scope(identity, key, req.force or fresh):
        result = await _render_with_stage_recovery(
            owner_id, draft_id, req, progress_cb, existing, budget=budget,
        )
        if budget:
            budget.clear()
            incidents.checkpoint("cleared")
        # A completed default generation starts fresh next time. Interrupted work
        # retains its checkpoints for either direct or background resumption.
        if selected_id == default_id:
            job = checkpoints.current.get()
            try:
                job.complete()
            except OSError:
                pass
        return result


_GENERATOR_RECOVERY_CODES = {
    "GENERATED_CODE_REPAIR_INCOMPLETE",
    "ACADEMIC_VERIFICATION_INCOMPLETE",
    "ACADEMIC_REVIEW_TIMEOUT",
    "PDF_EXPORT_INCOMPLETE",
}
_MAX_GENERATOR_RECOVERIES = 2
_CLAIM_CODES = {"PERFORMANCE_EVIDENCE_REQUIRED", "MEASUREMENT_EVIDENCE_REQUIRED"}
_BUDGETED_CODES = _CLAIM_CODES | {"GENERATED_CODE_REPAIR_INCOMPLETE", "ACADEMIC_VERIFICATION_INCOMPLETE",
                                  "PROVIDER_RESPONSE_INVALID"}


def _recovery_budget(owner_id, draft_id, req, existing):
    from .pdf_engine.recovery_budget import Budget

    if req.action == "rerender":
        return None
    try:
        d = _prepare_render_input(existing, req.style)
    except (ValueError, HTTPException):
        return None
    return Budget(owner_id, draft_id, d) if d.get("source") == "ai" else None


def _exhausted_error(reference, fresh=False):
    from .reliability import FailureKind, ReliabilityError

    if fresh:
        error = ReliabilityError(
            FailureKind.BLOCKED, "RECOVERY_EXHAUSTED",
            "The saved progress for this report can’t be repaired. Your form is kept.",
            f"Start fresh to generate the report again from the beginning. Reference: {reference}.", 422,
        )
        error.safe_reference, error.fresh_start = reference, True
        return error
    error = ReliabilityError(
        FailureKind.BLOCKED, "RECOVERY_EXHAUSTED",
        "We couldn’t verify this report after several attempts. Your draft is saved.",
        f"Trying the same inputs again would repeat that result. Reference: {reference}.", 422,
    )
    error.safe_reference = reference
    return error


def _discard_assembled(job, reason="regeneration", replan=False):
    """Preserve research and objectives, but regenerate assembled content that failed validation."""
    with job.lock:
        before = len(job.data)
        for key in list(job.data):
            if key == "validated_plan" or key.startswith((
                "call:", "sections[", "checked-outline:", "render_pdf:", "independent-review-",
            )) or (replan and key.startswith(("academic-plan-", "substance-", "analysis-"))):
                job.data.pop(key, None)
        job.save()
        incidents.checkpoint("invalidated", "validated_plan", before - len(job.data), reason)


async def _render_with_stage_recovery(owner_id, draft_id, req, progress_cb, existing, budget=None):
    """Retry a generator-stage failure from saved checkpoints, without repeating finished work."""
    from . import job_metrics
    from .pdf_engine import recovery_budget, recovery_engine
    from .reliability import ReliabilityError

    recoveries = 0
    limit = min(_MAX_GENERATOR_RECOVERIES, recovery_engine.MAX_RECOVERIES)
    shared = recovery_engine.shared_limits(((existing or {}).get("draft") or {}).get("totalPages"))
    failed = set()
    defect_sets = []
    run = uuid.uuid4().hex[:12]
    log = logging.getLogger(__name__)
    while True:
        job = checkpoints.current.get()
        before = recovery_budget.progress_state(job) if budget else ""
        incidents.attempt()
        with recovery_engine.attempt(shared) as observed, job_metrics.stage("pipeline-pass"):
            try:
                current = _load_owned_draft(draft_id, owner_id) if recoveries else existing
                result = await _render_impl(owner_id, draft_id, req, progress_cb, current)
                recovery_engine.check_cancelled()
                return result
            except ReliabilityError as exc:
                failure = exc
        recovery_engine.check_cancelled()
        if isinstance(job, checkpoints.Job) and not job.active():
            incidents.supersede()
            raise HTTPException(status_code=409, detail="A newer generation replaced this one.") from failure
        room = recoveries < limit and not recovery_engine.expired(shared)
        code = getattr(getattr(failure, "failure", None), "code", "")
        retry = code in _GENERATOR_RECOVERY_CODES
        kind, upstream = recovery_engine.classify(code, failure, observed)
        strategy = "resume-from-checkpoint"

        def observe(progressed=None, seen=None):
            incidents.failure(code, failure, kind, upstream, budget, progressed, seen,
                              backoff=max(0.0, recovery_engine.MAX_SHARED_BACKOFF - shared["backoff"]),
                              limit=limit, state=observed)
        if kind in recovery_engine.EXTERNAL and code in _GENERATOR_RECOVERY_CODES | _BUDGETED_CODES:
            # The service failed, so the academic budget and saved content stay untouched.
            log.info("Generator interrupted class=%s code=%s", kind, incidents.safe_code(upstream))
            observe()
            strategy = "wait-for-service"
            if not room or not recovery_engine.should_retry(kind, recoveries, False):
                outage = ValueError(upstream)
                outage.provider_failure, outage.provider_code = True, upstream
                raise _service_error(outage) from failure
            retry = True
        else:
            progressed = bool(budget) and before != recovery_budget.progress_state(job)
            stalled = code == "ACADEMIC_REVIEW_TIMEOUT" and not progressed
            budgeted = budget and kind in recovery_engine.BUDGETED and (code in _BUDGETED_CODES or stalled)
            if not budgeted:
                observe(progressed if budget else None)
            if budgeted:
                content = recovery_budget.content_state(job)
                sig = recovery_budget.signature(code, failure)
                seen, exhausted = budget.record(sig, content, kind, token=f"{run}:{recoveries}")
                log.info("Generator failure class=%s code=%s seen=%s exhausted=%s", kind, code, seen, exhausted)
                observe(progressed, seen)
                defects = recovery_budget.defects_of(failure)
                if recovery_budget.unrepairable(failure):
                    # The defect is in content no repair may change: rebuild it once, then stop.
                    if job is not None and room and budget.take_regeneration():
                        _discard_assembled(job, replan=True)
                        retry, strategy = True, "regenerate-content"
                        defects = None
                    elif job is not None and recoveries < limit and not room and budget.can_regenerate():
                        raise failure  # Only time ran out; Resume may still regenerate.
                    else:
                        fresh = budget.stop(sig)
                        incidents.exhausted(budget)
                        raise _exhausted_error(budget.exhausted() or incidents.current_reference() or "",
                                               fresh) from failure
                elif exhausted:
                    incidents.exhausted(budget)
                    raise _exhausted_error(budget.exhausted() or incidents.current_reference() or "") from failure
                if defects is None:
                    defect_sets.clear()
                    budget.forget_cycles()
                elif code in _CLAIM_CODES:
                    if job is not None and room and budget.take_regeneration():
                        # Replaying the rejected plan cannot succeed. Rebuild only the assembled content once.
                        _discard_assembled(job)
                        retry = True
                        strategy = "regenerate-content"
                elif retry:
                    repeated = bool(content) and (sig, content) in failed and not progressed
                    if kind == recovery_engine.ACADEMIC:
                        shape = None if defects else recovery_budget.sketch(failure)
                        repeated = repeated or budget.cycled(defects, content, sig, shape, run)
                        budget.remember(defects, content, sig, shape, run)
                    if defects:
                        from .pdf_engine.recurrence import futile

                        # A full pass of repairs left the same defects; another pass would repeat it.
                        repeated = repeated or futile(defects, defect_sets)
                        defect_sets.append(defects)
                    retry = recovery_engine.should_retry(kind, recoveries, repeated)
                failed.add((sig, content))
        if not retry or not room:
            raise failure
        recoveries += 1
        incidents.retry(kind, strategy)
        logging.getLogger(__name__).info(
            "Recovering generator stage code=%s attempt=%s", incidents.safe_code(code), recoveries,
        )
        if callable(progress_cb):
            progress_cb(
                f"Recovering the interrupted generation stage ({recoveries}/{limit})…",
                20,
            )


async def _execute_direct_render(owner_id, draft_id, req):
    existing = _load_owned_draft(draft_id, owner_id)
    fingerprint = _request_fingerprint(existing, req)
    key = (owner_id, draft_id)
    loop = asyncio.get_running_loop()
    active = _direct_renders.get(key)
    if active and not active["task"].done():
        if active["fingerprint"] == fingerprint and active["loop"] is loop and not active["task"].cancelling():
            return copy.deepcopy(await _wait_direct(active))
        raise HTTPException(
            status_code=409,
            detail="Another report is being generated for this draft. Wait for it to finish or cancel it.",
        )
    for job in _render_jobs.values():
        if (job.get("ownerId"), job.get("draftId")) == key and job.get("status") == "running":
            task = job.get("task")
            if job.get("fingerprint") == fingerprint and task and task.get_loop() is loop:
                await asyncio.shield(task)
                if job["status"] == "done":
                    return copy.deepcopy(job["result"])
                incidents.share((job.get("error") or {}).get("reference"))
                raise HTTPException(status_code=job.get("statusCode") or 409,
                                    detail=job.get("detail") or "Generation was canceled.")
            raise HTTPException(
                status_code=409,
                detail="Another report is being generated for this draft. Wait for it to finish or cancel it.",
            )

    entry = dict(fingerprint=fingerprint, loop=loop, waiters=0, **_admit_render(existing))

    async def queued():
        await _await_turn(entry)
        return await _execute_render_pipeline(owner_id, draft_id, req)

    task = entry["task"] = asyncio.create_task(
        queued() if entry["turn"] else _execute_render_pipeline(owner_id, draft_id, req))
    _direct_renders[key] = entry

    def finished(done):
        if _direct_renders.get(key) is entry:
            _direct_renders.pop(key, None)
        if not done.cancelled():
            done.exception()

    task.add_done_callback(finished)
    return await _wait_direct(entry)


async def _wait_direct(entry):
    task = entry["task"]
    entry["waiters"] += 1
    try:
        return await asyncio.shield(task)
    except Exception as exc:
        # A caller that joined another request's render reports the same incident.
        incidents.share(getattr(exc, "safe_reference", None))
        raise
    except asyncio.CancelledError:
        # Stop the work only when every caller has disconnected.
        if entry["waiters"] == 1 and not task.done():
            task.cancel()
        raise
    finally:
        entry["waiters"] -= 1


def _service_error(exc):
    """Preserve validated work even when a verifier wraps an upstream failure."""
    from .pdf_engine.recovery_engine import provider_code
    from .reliability import FailureKind, ReliabilityError

    code = provider_code(exc)
    if code:
        category, detail, status = {
            "AI_RATE_LIMIT": ("PROVIDER_LIMIT", "The generation service is rate limited.", 429),
            "AI_BUDGET_EXCEEDED": ("PROVIDER_LIMIT", "The generation service reached its usage limit.", 429),
            "AI_TIMEOUT": ("PROVIDER_TIMEOUT", "The generation service timed out.", 504),
            "AI_INVALID_SCHEMA": ("PROVIDER_RESPONSE_INVALID", "The service returned incomplete content.", 502),
            "AI_EMPTY": ("PROVIDER_RESPONSE_INVALID", "The service returned incomplete content.", 502),
        }.get(code, ("PROVIDER_UNAVAILABLE", "The generation service is unavailable.", 503))
        return ReliabilityError(
            FailureKind.RETRYABLE, category, detail,
            "Your progress is saved. Resume when the service is available.", status,
        )
    return None


def _unrecoverable_error():
    from .pdf_engine.verified_analysis import Unrecoverable

    return Unrecoverable


def _restore_saved_analysis(job, saved_plan, d):
    """Repair verified analysis that an older engine altered in saved work."""
    from .pdf_engine import independent_review

    pending_key = independent_review.PENDING_REVIEW
    pending = job.get(pending_key)
    if isinstance(pending, dict) and isinstance(pending.get("plan"), dict):
        independent_review.restore_saved_analysis(pending["plan"], d, job)
    if independent_review.restore_saved_analysis(saved_plan, d):
        job.put("validated_plan", saved_plan)
        incidents.checkpoint("repaired", "validated_plan")


async def _repair_generated_claims(d, plan):
    """A resumed or reflowed AI plan must pass the same checks as a fresh one."""
    from .pdf_engine import academic, evidence, planner, subject_review
    from .pdf_engine.analysis_chain import validate_plan_tables
    from .pdf_engine.claim_recovery import verify_generated
    from .pdf_engine.provenance import extended_checks, verify_claims
    from .pdf_engine.semantic_v9 import validate_semantics

    contract = evidence.trusted(plan.get("evidenceContract"))
    if not contract or contract.get("topic") != d["input"] or contract.get("kind") != d["kind"]:
        return None
    candidate = copy.deepcopy(plan)
    candidate.pop("independentReview", None)
    token = evidence.active.set(contract)
    policy = extended_checks.set(candidate.get("quantityPolicy") == 2)
    try:
        teaching = academic.example(d["input"]) or subject_review.validate_example(candidate)
        notes = d.get("notes", "")
        await verify_generated(candidate, notes, teaching, evidence.references(candidate), "", planner._cached_call)
        from .pdf_engine.performance_recovery import recover_generated_performance

        if recover_generated_performance(candidate, notes):
            verify_claims(candidate, notes, teaching)
        candidate = planner.validate_and_polish_plan(d["kind"], candidate)
        planner.check_topic_relevance(candidate["title"], candidate)
        planner.validate_plan_v4_guards(candidate, d["kind"])
        validate_plan_tables(candidate, (candidate.get("academicPlan") or {}).get("analysis"))
        verify_claims(candidate, notes, teaching)
        validate_semantics(candidate)
        academic.audit(d["input"], candidate)
        issues = evidence.integrity_issues(candidate, d)
        if issues:
            raise ValueError(issues[0])
        return candidate
    finally:
        extended_checks.reset(policy)
        evidence.active.reset(token)


async def _commit_claim_repair(job, d, plan):
    """Commit a claim repair of the base plan, applying the same checks to a pending review draft."""
    held = job.review_history() if isinstance(job, checkpoints.Job) else None
    draft = None
    if held is not None:
        try:
            draft = await _repair_generated_claims(d, held["plan"])
        except ValueError as exc:
            if _service_error(exc):
                raise
    job.commit_repair(plan, draft=draft)


async def _render_impl(
    owner_id: str,
    draft_id: str,
    req: RenderPdfRequest,
    progress_cb: Any,
    existing: dict,
) -> dict[str, Any]:
    stage_started = time.monotonic()
    stage_marks = []

    def _emit(stage: str, pct: int) -> None:
        stage_marks.append((incidents.phase_of(stage, pct) or "other", round(time.monotonic() - stage_started, 3)))
        incidents.progress(stage, pct)
        if callable(progress_cb):
            try:
                progress_cb(stage, pct)
            except Exception:
                pass

    pinned_tpl = existing["pinnedTemplate"]
    draft = existing["draft"]
    original_draft = copy.deepcopy(draft)

    try:
        d = _prepare_render_input(existing, req.style)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except HTTPException as e:
        raise HTTPException(status_code=422, detail=e.detail)

    primary_style = d["style"]
    styles_to_render = list(STYLES)

    try:
        # A style change or student edit may reuse the existing plan. A different
        # subject or content source must never silently reuse its prose and figures.
        context = {key: d[key] for key in ("source", "input", "kind", "pages")}
        if req.action == "rerender" and isinstance(draft.get("reportPlan"), dict):
            origin = draft["reportPlan"].get("generatedFor")
            if origin and not isinstance(origin, dict):
                raise ValueError("Invalid report origin. Generate a new report.")
            if origin and origin != context:
                corrected = {**origin, "input": draft["reportPlan"].get("titleSuggestion")}
                if corrected != context:
                    raise ValueError(
                        "The topic, source or page count changed. Generate a new report before updating PDFs."
                    )
            _emit("Preparing edited content for PDF rendering…", 40)
            plan = sanitize_edited_plan(d["kind"], draft["reportPlan"])
            if d["modeInput"] == "title":
                plan["title"] = d["input"]
            elif str(draft.get("title") or "").strip():
                plan["title"] = str(draft.get("title")).strip()
            if len(plan["title"]) > 135:
                raise ValueError("Shorten the title to 135 characters.")
            if d["source"] == "sample":
                from .pdf_engine.planner import build_offline_example
                from .pdf_engine.provenance import verify_example_edits

                verify_example_edits(plan, build_offline_example(d))
            used_ai = False
        else:
            job = checkpoints.current.get()
            if job is not None and d["source"] == "ai":
                saved_plan = job.get("validated_plan")
                from .pdf_engine.publication import required, reviewable

                if isinstance(saved_plan, dict) and not saved_plan.get("academicPlan") and required() \
                        and not reviewable(saved_plan):
                    # Saved while the V15 pipeline was off; it has no evidence to review against.
                    _discard_assembled(job, "stale-plan")
                    saved_plan = None
                if isinstance(saved_plan, dict) and saved_plan.get("academicPlan"):
                    from .pdf_engine.analysis_chain import validate_plan_tables
                    from .pdf_engine import evidence as saved_evidence, research_expansion

                    # Outside the block below, so that an outage does not discard the saved draft.
                    stale_adoption = ""
                    held = saved_evidence.trusted(saved_plan.get("evidenceContract"))
                    if held and held.get("researchExpansion") != research_expansion.VERSION and any(
                        key.startswith("verified-research-v15:") and research_expansion.applicable(job.get(key))
                        for key in list(job.data)
                    ) and not research_expansion.saved_issue(held, job.get("independent-review-unresolved-v15")) \
                            and get_ai_provider_status().get("configured"):
                        from .pdf_engine.planner import provider_call as adoption_call

                        verdict = await checkpoints.stage(
                            "adoption-screen-v2:" + checkpoints.digest((d["input"], held.get("researchLedger"),
                                                                        held.get("analysisSpec"))),
                            research_expansion.adoption_issue, saved_plan, held, d, adoption_call,
                        )
                        stale_adoption = verdict.get("issue", "")
                        if verdict.get("rejected"):
                            job.put("rejected-sources", verdict["rejected"])
                    try:
                        from .pdf_engine import evidence as saved_evidence

                        saved_contract = saved_evidence.trusted(saved_plan.get("evidenceContract"))
                        if not saved_contract:
                            raise ValueError("The saved evidence signature is no longer valid.")
                        _restore_saved_analysis(job, saved_plan, d)
                        validate_plan_tables(saved_plan, saved_plan["academicPlan"].get("analysis"))
                        from .pdf_engine.academic_plan import (
                            classification_issue, saved_plan_issue, screening_issue, stale_analysis_issue,
                        )

                        from .pdf_engine.planner import repeated_chapter_title, saved_text_issue

                        if saved_text_issue(saved_plan):
                            raise ValueError(saved_text_issue(saved_plan))
                        repeated_title = repeated_chapter_title(saved_plan.get("body"))
                        if repeated_title:
                            raise ValueError(f"Two chapters of the saved plan are titled {repeated_title}.")
                        stale_issue = stale_analysis_issue(saved_plan["academicPlan"], saved_contract) or saved_plan_issue(
                            saved_plan["academicPlan"], d["input"],
                            saved_plan["academicPlan"].get("disciplines") or [],
                        ) or screening_issue(saved_plan["academicPlan"])
                        current_disciplines, current_basis = saved_evidence.classify(
                            d["input"], str(d.get("course") or ""), str(d.get("branch") or ""),
                            str(d.get("notes") or ""),
                        )
                        if not stale_issue:
                            stale_issue = classification_issue(saved_plan["academicPlan"], current_disciplines)
                        if stale_issue and stale_issue == classification_issue(
                            saved_plan["academicPlan"], current_disciplines,
                        ):
                            from .pdf_engine.academic_plan import drop_experimental_framing

                            corrected = drop_experimental_framing(saved_plan, current_disciplines, current_basis)
                            pending = job.get("independent-review-unresolved-v15")
                            pending_plan = None
                            if isinstance(pending, dict) and isinstance(pending.get("plan"), dict):
                                pending_plan = drop_experimental_framing(
                                    pending["plan"], current_disciplines, current_basis,
                                )
                            else:
                                pending = None
                            if corrected is not None and (pending is None or pending_plan is not None):
                                job.put("validated_plan", corrected)
                                if pending is not None:
                                    job.put("independent-review-unresolved-v15", dict(pending, plan=pending_plan))
                                stale_issue = ""
                        if not stale_issue:
                            from .pdf_engine.research_expansion import saved_issue

                            stale_issue = stale_adoption or saved_issue(
                                saved_contract, job.get("independent-review-unresolved-v15"))
                        if stale_issue:
                            raise ValueError(stale_issue)
                        saved_code = saved_plan["academicPlan"].get("code")
                        if saved_code:
                            from .pdf_engine.academic_plan import code_issue as saved_code_issue

                            code_issue = saved_code_issue(
                                saved_code["source"], saved_plan["academicPlan"].get("analysis"),
                            )
                            if code_issue:
                                raise ValueError(code_issue)
                    except _unrecoverable_error() as stuck:
                        from .pdf_engine.academic_plan import RecoverableAcademicError as _Stuck

                        error = _Stuck("The saved report cannot be repaired. " + str(stuck))
                        error.defects, error.unrepairable = ["verified-analysis"], True
                        raise error from stuck
                    except ValueError:
                        # Discard only the invalid assembled plan; retain earlier verified stages.
                        with job.lock:
                            job.data.pop("validated_plan", None)
                            job.data.pop("independent-review-unresolved-v15", None)
                            job.save()
                        incidents.checkpoint("invalidated", "validated_plan", 1, "stale-plan")
            plan = await checkpoints.stage("validated_plan", build_plan_async, d, progress_cb=_emit)
            used_ai = d["source"] == "ai"
            if used_ai:
                # A resumed job can contain a plan validated before the sign check or unit-table alignment.
                # The saved stage returns a fresh copy, so the plan that is rendered is the one aligned here.
                from .pdf_engine.analysis_chain import align_unit_rows
                from .pdf_engine.quality_gate import restore_generated_signs

                restore_generated_signs(plan)
                align_unit_rows(plan, (plan.get("academicPlan") or {}).get("analysis"))
                from .pdf_engine.research_ledger import refresh_incomplete_authors, restore_reference_links

                plan = restore_reference_links(await refresh_incomplete_authors(plan))
                from .pdf_engine import paragraph_repair, research_expansion

                adopt = job is not None and research_expansion.enabled() and any(
                    key.startswith("verified-research-v15:") and research_expansion.applicable(job.get(key))
                    for key in list(job.data)
                )
                from .pdf_engine import reliability as review_policy

                if adopt:
                    plan = review_policy.adopt(paragraph_repair.adopt(plan))
                pending = job.get("independent-review-unresolved-v15") if job is not None else None
                if isinstance(pending, dict) and isinstance(pending.get("plan"), dict):
                    pending["plan"] = restore_reference_links(
                        await refresh_incomplete_authors(pending["plan"])
                    )
                    if adopt:
                        pending["plan"] = review_policy.adopt(paragraph_repair.adopt(pending["plan"]))
                    job.put("independent-review-unresolved-v15", pending)

        plan["generatedFor"] = context
        if used_ai:
            from .pdf_engine.content_recovery import ensure_figure_references
            from .pdf_engine.performance_recovery import recover_generated_performance

            ensure_figure_references(plan)
            # A resumed checkpoint can still hold a plan rejected for a generated claim.
            # Heal that saved plan before rendering so Resume does not replay it unchanged.
            try:
                check_performance(plan)
            except PerformanceEvidenceError:
                if recover_generated_performance(plan, d.get("notes", "")):
                    if job is not None:
                        job.commit_repair(plan, keep_draft=True)
        _emit("Step 4/4: Typesetting & auditing Modern, SRIT Classic & SRIT Original A4 PDFs…", 86)
        binaries: dict[str, bytes] = {}
        primary_qa: dict[str, Any] = {"pages": 0, "warnings": [], "fill": {}, "page_metrics": []}
        qa_by_style: dict[str, dict[str, Any]] = {}
        strict_audit = False
        overflow_attempts: dict[str, int] = {}
        density_repairs = 0
        layout_repairs = 0
        sparse_attempts: dict[int, int] = {}
        _sparse_pat = re.compile(r"Page (\d+): sparse(?: or imbalanced)? body")

        claim_repair = 0
        rejected_claims = set()
        for attempt in range(12):
            try:
                binaries, primary_qa, qa_by_style, strict_audit = await run_render(
                    _render_binaries_sync, d, plan, styles_to_render, pinned_tpl,
                    progress=lambda message: _emit(message, 86),
                )
                break
            except _QualityAuditError as qerr:
                if not used_ai or attempt == 11:
                    raise
                if layout_repairs < 4 and not only_sparse(qerr.failures):
                    _emit(f"Step 4/4: Repairing generated page layout (pass {layout_repairs + 1})…", min(94, 88 + attempt))
                    incidents.repair("layout", qerr)
                    if await _recover_generated_layout(d, plan, qerr.failures, overflow_attempts):
                        layout_repairs += 1
                        if job is not None:
                            job.commit_repair(plan, keep_draft=True)
                        continue
                sparse_pages: set[int] = set()
                all_sparse = True
                for _st, msg in qerr.failures:
                    m_sp = _sparse_pat.search(msg)
                    if m_sp:
                        sparse_pages.add(int(m_sp.group(1)))
                    else:
                        all_sparse = False
                pending_sparse = {pg for pg in sparse_pages if sparse_attempts.get(pg, 0) < 2}
                if all_sparse and pending_sparse and density_repairs < 3:
                    batch_pages = sorted(pending_sparse)[:4]
                    _emit(f"Step 4/4: Deepening sparse page(s) (pass {density_repairs + 1})…", min(94, 88 + attempt))
                    incidents.repair("density", qerr)
                    repaired = await repair_density_async(d["kind"], plan, batch_pages, d["pages"])
                    density_repairs += 1
                    for pg in batch_pages:
                        sparse_attempts[pg] = sparse_attempts.get(pg, 0) + 1
                    if repaired:
                        continue
                    # If the LLM's first expansion violated a guard (e.g. introduced a number), retry once if budget remains
                    retry_pages = [pg for pg in batch_pages if sparse_attempts.get(pg, 0) < 2]
                    if retry_pages and density_repairs < 3:
                        _emit(f"Step 4/4: Deepening sparse page(s) (pass {density_repairs + 1})…", min(94, 89 + attempt))
                        repaired = await repair_density_async(d["kind"], plan, retry_pages, d["pages"])
                        density_repairs += 1
                        for pg in retry_pages:
                            sparse_attempts[pg] = sparse_attempts.get(pg, 0) + 1
                        if repaired:
                            continue
                raise
            except (UnsupportedMeasurement, UnsupportedQuantity, ModelMeasurement, PerformanceEvidenceError) as claim_error:
                fingerprint = checkpoints.digest((type(claim_error).__name__, plan))
                if not used_ai or claim_repair >= 2 or attempt == 11 or fingerprint in rejected_claims:
                    raise
                claim_repair += 1
                rejected_claims.add(fingerprint)
                _emit("Checking measurement sources and revising unsupported claims…", 87)
                incidents.repair("claim", claim_error)
                repaired = await _repair_generated_claims(d, plan)
                if repaired is None or checkpoints.digest(repaired) == checkpoints.digest(plan) or (
                    checkpoints.digest((type(claim_error).__name__, repaired)) in rejected_claims
                ):
                    raise
                plan = repaired
                if job is not None:
                    await _commit_claim_repair(job, d, plan)
                continue
            except FieldOverflow:
                # Field layout already retried locally. Prose edits cannot fix it.
                raise
            except ValueError as err:
                if not used_ai or attempt == 11:
                    raise
                err_msg = str(err)
                if "page count mismatch" in err_msg.lower():
                    if layout_repairs < 4 and await _recover_generated_layout(d, plan, [err_msg], overflow_attempts):
                        layout_repairs += 1
                        if job is not None:
                            job.commit_repair(plan, keep_draft=True)
                        continue
                    raise
                if not _length_repairable(err_msg):
                    raise
                _emit(f"Step 4/4: Tightening page fit (pass {attempt + 1})…", min(94, 88 + attempt))
                incidents.repair("page-fit", err)
                # Earlier dense pages must not consume every later page's repair.
                use_ai_here = overflow_attempts.get(err_msg, 0) < 2 and sum(overflow_attempts.values()) < 6
                repaired = await repair_length_async(
                    d["kind"],
                    plan,
                    err_msg,
                    allow_sentence_fallback=True,
                    allow_ai=use_ai_here,
                    prose_ratio=getattr(err, "prose_ratio", 0.85),
                )
                if use_ai_here:
                    overflow_attempts[err_msg] = overflow_attempts.get(err_msg, 0) + 1
                fit_page = re.search(r"\bpage (\d{1,3})\b", err_msg, re.I)
                logging.getLogger(__name__).info(
                    "Page-fit pass %d: %s ai=%s repaired=%s", attempt + 1,
                    f"page {fit_page[1]}" if fit_page else "opening summary" if "opening summary" in err_msg.lower()
                    else "overflow", use_ai_here, bool(repaired),
                )
                if not repaired:
                    raise
        # V10 bounded density polish: if AI output already passed >=76% across all styles
        # but has ordinary non-final body pages below 85%, run one safe upgrade pass with rollback.
        if used_ai and density_repairs < 3 and binaries:
            under_85: set[int] = set()
            for st_qa in qa_by_style.values():
                for pg_num in st_qa.get("underutilizedPages") or []:
                    if sparse_attempts.get(int(pg_num), 0) < 1:
                        under_85.add(int(pg_num))
            if under_85:
                plan_snapshot = copy.deepcopy(plan)
                batch_u85 = sorted(under_85)[:4]
                style_fills: dict[int, list[float]] = {}
                for st_qa in qa_by_style.values():
                    for pg_key, pct in (st_qa.get("fill") or {}).items():
                        style_fills.setdefault(int(pg_key), []).append(float(pct) / 100)
                _emit("Step 4/4: Polishing body pages toward 88–95% utilization…", 94)
                repaired_u85 = await repair_density_async(
                    d["kind"], plan, batch_u85, d["pages"],
                    fills={pg: (min(v), max(v)) for pg, v in style_fills.items() if pg in batch_u85},
                )
                density_repairs += 1
                if repaired_u85:
                    try:
                        new_bins, new_pqa, new_qa_by_style, new_strict = await run_render(
                            _render_binaries_sync, d, plan, styles_to_render, pinned_tpl
                        )
                        old_count = sum(len(q.get("underutilizedPages") or []) for q in qa_by_style.values())
                        new_count = sum(len(q.get("underutilizedPages") or []) for q in new_qa_by_style.values())
                        if new_count <= old_count:
                            binaries, primary_qa, qa_by_style, strict_audit = new_bins, new_pqa, new_qa_by_style, new_strict
                        else:
                            plan = plan_snapshot
                    except (ValueError, _QualityAuditError):
                        plan = plan_snapshot
                else:
                    plan = plan_snapshot
    except HTTPException:
        raise
    except ValueError as e:
        from .pdf_engine.academic_plan import CodeRepairIncomplete, RecoverableAcademicError

        service_error = _service_error(e)
        if service_error:
            raise service_error from e
        if isinstance(e, checkpoints.InvalidRender):
            from .reliability import FailureKind, ReliabilityError

            raise ReliabilityError(
                FailureKind.RETRYABLE, "PDF_EXPORT_INCOMPLETE",
                "The PDF renderer did not produce a complete file.",
                "Your work is saved. Resume to rebuild the affected file.", 503,
            ) from e
        if isinstance(e, CodeRepairIncomplete):
            from .reliability import FailureKind, ReliabilityError

            raise ReliabilityError(
                FailureKind.RECOVERABLE, "GENERATED_CODE_REPAIR_INCOMPLETE",
                str(e), "Resume to request a shorter example.", 503,
            ) from e
        edited = req.action == "rerender" or d.get("source") != "ai"
        if isinstance(e, PerformanceEvidenceError):
            from .reliability import FailureKind, ReliabilityError

            raise ReliabilityError(
                FailureKind.INVALID_INPUT, "PERFORMANCE_EVIDENCE_REQUIRED",
                "The report still contains an unverified performance claim. Your draft is saved.",
                (
                    "Check the edited claim and cite its source, or describe how you would test it."
                    if edited else
                    "The generated claim was withheld. Your form needs no changes."
                ),
                422,
            ) from e
        if isinstance(e, (UnsupportedMeasurement, ModelMeasurement)) and d["source"] == "ai" and req.action != "rerender":
            from .reliability import FailureKind, ReliabilityError

            raise ReliabilityError(
                FailureKind.INVALID_INPUT, "MEASUREMENT_EVIDENCE_REQUIRED",
                "The report still contains an unverified measurement. Your draft is saved.",
                "The generated claim was withheld. Your form needs no changes.",
                422,
            ) from e
        if isinstance(e, FieldOverflow):
            from .reliability import FailureKind, ReliabilityError

            raise ReliabilityError(
                FailureKind.INVALID_INPUT, "TEMPLATE_FIELD_OVERFLOW",
                str(e), "Shorten that field to fit the institutional template.", 422,
            ) from e
        if isinstance(e, RecoverableAcademicError):
            from .reliability import FailureKind, ReliabilityError

            raise ReliabilityError(
                FailureKind.RECOVERABLE, "ACADEMIC_VERIFICATION_INCOMPLETE",
                _student_safe_academic_detail(str(e)), "Retry to continue from your saved work.", 503,
            ) from e
        from .pdf_engine import academic_plan

        if d["source"] == "ai" and req.action != "rerender" and academic_plan.enabled():
            from .reliability import FailureKind, ReliabilityError

            failed_job = checkpoints.current.get()
            if failed_job is not None:
                _discard_assembled(failed_job, "stale-plan")
            raise ReliabilityError(
                FailureKind.RECOVERABLE, "ACADEMIC_VERIFICATION_INCOMPLETE",
                "The generated report did not pass verification. Your completed research is saved. "
                + _student_safe_academic_detail(str(e)),
                "Retry to continue from your saved work.", 503,
            ) from e
        raise HTTPException(status_code=422, detail=str(e))
    except asyncio.CancelledError:
        raise
    except Exception as e:
        service_error = _service_error(e)
        if service_error:
            raise service_error from e
        raise _internal_render_error(e)

    from .pdf_engine import publication, recovery_engine

    academic_review = {"status": "unreviewed"}
    from .pdf_engine import independent_review
    from .pdf_engine import evidence as review_evidence

    review_contract = review_evidence.trusted(plan.get("evidenceContract")) or {}
    if used_ai and publication.required() and review_contract.get("academicVersion") != 15:
        from .reliability import FailureKind, ReliabilityError

        unreviewable = checkpoints.current.get()
        if unreviewable is not None:
            _discard_assembled(unreviewable, "stale-plan")
        raise ReliabilityError(
            FailureKind.RECOVERABLE, "ACADEMIC_VERIFICATION_INCOMPLETE",
            "The generated report has no verified evidence to review. Your completed research is saved.",
            "Retry to continue from your saved work.", 503,
        )
    if used_ai and review_contract.get("academicVersion") == 15:
        from .pdf_engine.planner import provider_call
        from .pdf_engine.content_recovery import prepare_generated_plan

        _emit("Independently reviewing academic content and source evidence…", 94)
        rendered = {}
        review_deadline = time.monotonic() + recovery_engine.REVIEW_DEADLINE

        from . import job_metrics

        metrics_now = job_metrics.current()
        if metrics_now is not None:
            metrics_now.pages = len(plan.get("body") or []) + (int(plan.get("bodyStart", 9)) if d["kind"] == "mini" else 2)

        @job_metrics.timed("independent-review")
        async def run_review(candidate):
            left = max(0.0, review_deadline - time.monotonic())
            with recovery_engine.deadline(recovery_engine.clock() + left):
                return await asyncio.wait_for(
                    independent_review.enforce(
                        candidate, d, provider_call, rerender=rerender_reviewed, grounded=True,
                    ),
                    timeout=left,
                )

        @job_metrics.timed("review-render")
        async def rerender_reviewed(candidate):
            # Keep the last successfully rendered candidate separate until review completes.
            review_claim_repair = False
            for layout_attempt in range(3):
                try:
                    output = await run_render(
                        _render_binaries_sync, d, candidate, styles_to_render, pinned_tpl,
                    )
                    rendered[independent_review.content_digest(candidate)] = output
                    return candidate
                except (UnsupportedMeasurement, UnsupportedQuantity, ModelMeasurement, PerformanceEvidenceError):
                    if review_claim_repair:
                        raise
                    review_claim_repair = True
                    repaired = await _repair_generated_claims(d, candidate)
                    if repaired is None or repaired == candidate:
                        raise
                    candidate.clear()
                    candidate.update(repaired)
                    review_job = checkpoints.current.get()
                    if review_job is not None:
                        review_job.commit_repair(candidate, fit=True)
                    continue
                except _QualityAuditError as exc:
                    if not only_sparse(exc.failures):
                        if layout_attempt < 2 and await _recover_generated_layout(
                            d, candidate, exc.failures, {}, allow_fit=False,
                        ):
                            review_job = checkpoints.current.get()
                            if review_job is not None:
                                review_job.commit_repair(candidate, fit=True)
                            continue
                        if any(classify_layout(message) != "sparse" for _, message in exc.failures):
                            raise ValueError(str(exc)) from exc
                    pages = []
                    for _, message in exc.failures:
                        match = _sparse_pat.search(message)
                        if not match:
                            raise ValueError(str(exc)) from exc
                        pages.append(int(match[1]))
                    # Reviewed content is lengthened only from its evidence, by the review step.
                    raise independent_review.SparseLayout(str(exc), {
                        pg: (min(exc.fills[pg]), max(exc.fills[pg])) if exc.fills.get(pg) else (0.75, 0.75)
                        for pg in set(pages)
                    }, {
                        pg: exc.coverage[pg] for pg in set(pages) if pg in exc.coverage
                    }) from exc
                except FieldOverflow:
                    raise
                except ValueError as exc:
                    if layout_attempt == 2 or not _length_repairable(str(exc)):
                        raise
                    if review_contract.get("entailment") and re.fullmatch(
                            r"Content on page (\d+) is too long\. Shorten it and regenerate\.", str(exc)) and not (
                            d["kind"] == "mini" and "page 6 " in str(exc)):
                        raise  # The review step trims whole sentences so checked wording stays intact.
                    if not await repair_length_async(d["kind"], candidate, str(exc)):
                        raise
            raise ValueError("The repaired report could not be rendered.")

        async def repaired_or_raise(candidate, error, base=False):
            repaired = await _repair_generated_claims(d, candidate)
            if repaired is None or repaired == candidate:
                raise error
            if job is not None and base:
                await _commit_claim_repair(job, d, repaired)
            elif job is not None:
                job.commit_repair(repaired)
            return repaired

        claim_errors = (UnsupportedMeasurement, UnsupportedQuantity, ModelMeasurement, PerformanceEvidenceError)
        try:
            job = checkpoints.current.get()
            if prepare_generated_plan(plan, d):
                try:
                    binaries, primary_qa, qa_by_style, strict_audit = await run_render(
                        _render_binaries_sync, d, plan, styles_to_render, pinned_tpl,
                    )
                except claim_errors as error:
                    plan = await repaired_or_raise(plan, error, base=True)
                    binaries, primary_qa, qa_by_style, strict_audit = await run_render(
                        _render_binaries_sync, d, plan, styles_to_render, pinned_tpl,
                    )
            if not get_ai_provider_status().get("configured"):
                unavailable = ValueError("Independent academic review requires the configured AI service. Retry when it is available.")
                unavailable.provider_failure, unavailable.provider_code = True, "AI_KEY_MISSING"
                raise unavailable
            original_review_hash = independent_review.content_digest(plan)
            review_input = independent_review.review_input(plan, job)
            if review_input is not plan:
                # A saved review draft can predate the current performance checks.
                from .pdf_engine.performance_recovery import recover_generated_performance

                if recover_generated_performance(review_input, d.get("notes", "")) and job is not None:
                    job.commit_repair(review_input)
            plan, academic_review = await run_review(review_input)
            final_hash = independent_review.content_digest(plan)
            if final_hash in rendered:
                binaries, primary_qa, qa_by_style, strict_audit = rendered[final_hash]
            elif final_hash != original_review_hash:
                try:
                    binaries, primary_qa, qa_by_style, strict_audit = await run_render(
                        _render_binaries_sync, d, plan, styles_to_render, pinned_tpl,
                    )
                except claim_errors as error:
                    plan = await repaired_or_raise(plan, error)
                    binaries, primary_qa, qa_by_style, strict_audit = await run_render(
                        _render_binaries_sync, d, plan, styles_to_render, pinned_tpl,
                    )
                    # The earlier verdict covered different text, so review the repaired content.
                    repaired_hash = independent_review.content_digest(plan)
                    plan, academic_review = await run_review(plan)
                    final_hash = independent_review.content_digest(plan)
                    if final_hash in rendered:
                        binaries, primary_qa, qa_by_style, strict_audit = rendered[final_hash]
                    elif final_hash != repaired_hash:
                        binaries, primary_qa, qa_by_style, strict_audit = await run_render(
                            _render_binaries_sync, d, plan, styles_to_render, pinned_tpl,
                        )
            if not publication.approves(academic_review, final_hash):
                raise ValueError("The academic review does not cover the content to be published.")
            independent_review.record_passed(job, final_hash, plan, original_review_hash)
            publication.seal(plan, academic_review, owner_id, draft_id)
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError:
            from .reliability import FailureKind, ReliabilityError

            raise ReliabilityError(
                FailureKind.RECOVERABLE, "ACADEMIC_REVIEW_TIMEOUT",
                "Independent academic review did not finish in this stage. Completed review sections are saved.",
                "The same generation job continues from those saved sections.", 503,
            ) from None
        except HTTPException:
            raise
        except ValueError as exc:
            from .reliability import FailureKind, ReliabilityError

            service_error = _service_error(exc)
            if service_error:
                raise service_error from exc
            if isinstance(exc, PerformanceEvidenceError):
                raise ReliabilityError(
                    FailureKind.INVALID_INPUT, "PERFORMANCE_EVIDENCE_REQUIRED",
                    "The report still contains an unverified performance claim. Your draft is saved.",
                    "The generated claim was withheld. Your form needs no changes.",
                    422,
                ) from exc
            if isinstance(exc, (UnsupportedMeasurement, ModelMeasurement)):
                raise ReliabilityError(
                    FailureKind.INVALID_INPUT, "MEASUREMENT_EVIDENCE_REQUIRED",
                    "The report still contains an unverified measurement. Your draft is saved.",
                    "The generated claim was withheld. Your form needs no changes.",
                    422,
                ) from exc
            raise ReliabilityError(
                FailureKind.RECOVERABLE, "ACADEMIC_VERIFICATION_INCOMPLETE",
                _student_safe_academic_detail(str(exc)), "Retry to continue from your saved work.", 503,
            ) from exc
        except Exception as exc:
            service_error = _service_error(exc)
            if service_error:
                raise service_error from exc
            raise
    elif not used_ai and review_contract.get("academicVersion") == 15:
        previous_review = plan.get("independentReview") or {}
        if (
            publication.sealed(plan, owner_id, draft_id)
            and previous_review.get("status") == "passed"
            and previous_review.get("contentHash") == independent_review.content_digest(plan)
        ):
            academic_review = previous_review
        else:
            plan.pop("independentReview", None)
            academic_review = {
                "status": "unreviewed",
                "reason": "The report content changed after its independent review.",
            }
    elif used_ai and get_ai_provider_status().get("configured"):
        from .pdf_engine.subject_review import review
        from .pdf_engine.planner import _cached_call

        _emit("Checking evidence and technical depth…", 94)
        partial_review = {}
        try:
            academic_review = await asyncio.wait_for(
                review(plan, _cached_call, ledger=partial_review), timeout=120
            )
        except (ValueError, asyncio.TimeoutError) as exc:
            from .pdf_engine.subject_review import inventory

            reason = "Review time limit reached." if isinstance(exc, asyncio.TimeoutError) else str(exc)
            logging.getLogger(__name__).warning("Academic review incomplete: %s", type(exc).__name__)
            incidents.note("failure", verdict="incomplete", stage="review")
            academic_review = {
                "status": "incomplete",
                "reason": reason,
                "reviewedBlocks": len(partial_review),
                "totalBlocks": len(inventory(plan)[0]),
                "flagged": sum(item["level"] < 2 for item in partial_review.values()),
                "ledger": partial_review,
            }
    if not used_ai and review_contract.get("academicVersion") != 15:
        plan.pop("independentReview", None)
    _emit("Step 4/4: Saving draft & preparing preview pages…", 95)

    # Reviewed content is published only with a validated Word document for every style.
    paired = {}
    if publication.required() and review_contract.get("academicVersion") == 15:
        from .pdf_engine import paired_export
        from .reliability import FailureKind, ReliabilityError

        try:
            binaries, paired["documents"] = await run_render(
                paired_export.pair, {"input": d, "plan": plan, "template": pinned_tpl}, binaries)
        except HTTPException:
            raise
        except Exception as exc:
            logging.getLogger(__name__).error("Word export failed before publication type=%s", type(exc).__name__)
            raise ReliabilityError(
                FailureKind.RETRYABLE, "WORD_EXPORT_FAILED",
                "The Word document could not be completed, so the report was not published.",
                "Your work is saved. Resume to rebuild the files.", 503,
            ) from None

    qa_warnings: list[str] = []
    for w in list(plan.get("qaWarnings") or []):
        if w and w not in qa_warnings:
            qa_warnings.append(w)
    for st, st_qa in qa_by_style.items():
        for w in list(st_qa.get("warnings") or []):
            tagged = f"{st}: {w}" if len(qa_by_style) > 1 else w
            if tagged and tagged not in qa_warnings:
                qa_warnings.append(tagged)
    if d.get("year") and re.fullmatch(r"\d{4}-\d{4}", str(d["year"]).strip()):
        y1, y2 = (int(x) for x in str(d["year"]).split("-"))
        for dt_key, dt_label in (("date", "Submission date"), ("presentationDate", "Presentation date")):
            dt_val = str(d.get(dt_key) or "").strip()
            if not dt_val:
                continue
            m_dy = re.search(r"(\d{4})$", dt_val)
            if m_dy:
                dy = int(m_dy.group(1))
                if dy < y1 or dy > y2:
                    qa_warnings.append(f"{dt_label} ({dt_val}) is outside academic year {d['year']}.")

    # Persist generated/sanitized plan & title back into the student's draft
    updated_draft = copy.deepcopy(original_draft)
    updated_draft["pdfStyle"] = primary_style
    updated_draft["title"] = plan["title"]
    updated_draft["titleSuggestion"] = str(plan.get("titleSuggestion") or "")
    updated_draft["reportPlan"] = plan
    updated_draft["unresolvedQuestions"] = list(plan.get("unresolvedQuestions") or [])

    current_task = asyncio.current_task()
    if current_task and getattr(current_task, "cancelling", lambda: 0)():
        raise asyncio.CancelledError()

    publisher = checkpoints.current.get()
    if isinstance(publisher, checkpoints.Job) and not publisher.active():
        incidents.supersede()
        raise HTTPException(status_code=409, detail="A newer generation replaced this one.")

    now = int(time.time())
    conflict = False
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM assignment_drafts WHERE id = ? AND owner_id = ?",
            (draft_id, owner_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Draft not found.")
        latest = _migrate_draft_body(json.loads(row["draft_json"]), row["report_type"],
                                     json.loads(row["pinned_template_json"]))
        files = conn.execute(
            "SELECT * FROM assignment_files WHERE draft_id = ? AND owner_id = ? ORDER BY sort_order ASC, created_at ASC",
            (draft_id, owner_id),
        ).fetchall()
        file_sig = lambda items: [
            (f.get("id"), f.get("sortOrder"), f.get("rotation"), f.get("caption"), bool(f.get("isGeotagged")))
            for f in items
        ]
        latest_files = [
            dict(id=f["id"], sortOrder=f["sort_order"], rotation=f["rotation"],
                 caption=f["caption"], isGeotagged=bool(f["is_geotagged"]))
            for f in files
        ]
        changed = {
            k for k in set(latest) | set(original_draft)
            if latest.get(k) != original_draft.get(k)
        }
        external_change = (
            int(row["template_revision"]) != int(existing["templateRevision"])
            or json.loads(row["pinned_template_json"]) != pinned_tpl
            or file_sig(latest_files) != file_sig(existing.get("files", []))
        )
        if changed or external_change:
            merged = copy.deepcopy(latest)
            if not external_change and changed <= {"pdfStyle"}:
                updated_draft = copy.deepcopy(updated_draft)
                updated_draft["pdfStyle"] = latest.get("pdfStyle", primary_style)
            else:
                conflict = True
                content_inputs = {
                    "topicInput", "inputMode", "contentSource", "totalPages", "notes",
                    "references", "reportPlan", "title",
                }
                # Keep completed work when only unrelated details changed.
                if not (changed & content_inputs):
                    for field in ("reportPlan", "titleSuggestion", "unresolvedQuestions"):
                        merged[field] = copy.deepcopy(updated_draft[field])
                    if not str(latest.get("title") or "").strip():
                        merged["title"] = plan["title"]
                updated_draft = merged
        saved_title = str(updated_draft.get("title") or updated_draft.get("topicInput") or "")[:240]
        if not conflict:
            publication.announce(compute_draft_revision_hash(
                report_type=existing["reportType"], draft_data=updated_draft,
                template_revision=existing["templateRevision"], files=existing.get("files", []),
            ))
        conn.execute(
            """
            UPDATE assignment_drafts
            SET draft_json = ?, title = ?, updated_at = ?
            WHERE id = ? AND owner_id = ?
            """,
            (
                json.dumps(updated_draft, ensure_ascii=False),
                saved_title,
                now,
                draft_id,
                owner_id,
            ),
        )

    if conflict:
        incidents.supersede()
        raise HTTPException(
            status_code=409,
            detail="The draft was edited during generation. Your newer edits were preserved. Update or generate the PDF again to preview the current draft.",
        )

    reloaded = _load_owned_draft(draft_id, owner_id)
    rev_hash = reloaded["revisionHash"]
    expected_revision = compute_draft_revision_hash(
        report_type=existing["reportType"], draft_data=updated_draft,
        template_revision=existing["templateRevision"], files=existing.get("files", []),
    )
    if rev_hash != expected_revision:
        incidents.supersede()
        raise HTTPException(status_code=409, detail="The draft changed before export. Your newer edits are saved.")

    expected_total = d["pages"] if d["kind"] != "seminar" else 9 + math.ceil(len(d.get("photos", [])) / 2)
    try:
        cache_meta = await publication.publish(
            store_rendered_variants, publisher, expected_pages=expected_total,
            owner_id=owner_id,
            draft_id=draft_id,
            revision_hash=rev_hash,
            template_revision=reloaded["templateRevision"],
            report_title=plan["title"],
            binaries=binaries,
            snapshot={"input": d, "plan": plan, "template": pinned_tpl},
            **paired,
        )
    except publication.Withdrawn:
        incidents.supersede()
        raise HTTPException(status_code=409, detail="A newer generation replaced this one.")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    render_id = cache_meta["renderId"]
    total_pages = int(cache_meta["totalPages"])
    if total_pages != expected_total:
        raise HTTPException(status_code=422, detail=f"Expected {expected_total} pages, rendered {total_pages}.")

    variants_out: dict[str, Any] = {}
    for st in (styles_to_render if req.includeAll else [primary_style]):
        fname = _pdf_filename(plan["title"], st)
        v_obj: dict[str, Any] = {
            "style": st,
            "label": STYLES[st],
            "pageCount": total_pages,
            "filename": fname,
            "openUrl": f"/api/tools/assignments/drafts/{draft_id}/pdf/{render_id}/{st}",
            "docxUrl": f"/api/tools/assignments/drafts/{draft_id}/docx/{render_id}/{st}",
            "docxFilename": fname[:-4] + ".docx",
            "downloadUrl": f"/api/tools/assignments/drafts/{draft_id}/pdf/{render_id}/{st}?download=1",
            "pageUrls": [
                f"/api/tools/assignments/drafts/{draft_id}/pdf/{render_id}/{st}/pages/{pg_num}"
                for pg_num in range(1, total_pages + 1)
            ],
        }
        if req.includeInlinePages:
            v_obj["pages"] = await run_render(rasterize_pdf_pages, binaries[st])
            v_obj["pdf"] = base64.b64encode(binaries[st]).decode()
        variants_out[st] = v_obj

    from .pdf_engine.scorecard import assess as assess_report

    def _score_all():
        return {
            st: assess_report(binaries[st], kind=d["kind"], style=st, plan=plan, audit=st_qa,
                              review=academic_review)
            for st, st_qa in qa_by_style.items()
            if st in binaries
        }

    scorecard_by_style = await run_render(_score_all)
    # The previous render is revoked only after this check; failing here withdraws the new one.
    if _load_owned_draft(draft_id, owner_id)["revisionHash"] != rev_hash:
        incidents.supersede()
        raise HTTPException(
            status_code=409,
            detail="The draft was edited during generation. Your newer edits were preserved. Update or generate the PDF again to preview the current draft.",
        )
    if isinstance(publisher, checkpoints.Job) and not publisher.active():
        incidents.supersede()
        raise HTTPException(status_code=409, detail="A newer generation replaced this one.")
    primary_scorecard = scorecard_by_style.get(primary_style) or (next(iter(scorecard_by_style.values())) if scorecard_by_style else None)

    _emit("Ready", 100)
    logging.getLogger(__name__).info(
        "Assignment stage timings seconds=%s",
        stage_marks,
    )
    return {
        "ok": True,
        "renderId": render_id,
        "revisionHash": rev_hash,
        "draftId": draft_id,
        "reportType": d["kind"],
        "style": primary_style,
        "title": plan["title"],
        "titleSuggestion": updated_draft["titleSuggestion"],
        "totalPages": total_pages,
        "pagination": {
            "requestedPages": d["pages"],
            "exhibitPages": math.ceil(len(d.get("photos", [])) / 2) if d["kind"] == "seminar" else 0,
            "totalPages": total_pages,
            "policy": (
                "The seminar template contains 9 pages. Uploaded photos are appended on additional exhibit pages, "
                "with up to two photos per page."
                if d["kind"] == "seminar"
                else "The requested page count is the total length of the PDF."
            ),
        },
        "qa": {
            "pages": primary_qa["pages"],
            "warnings": qa_warnings,
            "fill": primary_qa.get("fill", {}),
            "underutilizedPages": primary_qa.get("underutilizedPages", []),
            "page_metrics": primary_qa.get("page_metrics", []),
            "strict_fill": strict_audit,
            "scorecard": primary_scorecard,
            "academicReview": academic_review,
            "styles": {
                st: {
                    "ok": st_qa.get("ok", True),
                    "pages": st_qa.get("pages", total_pages),
                    "warnings": st_qa.get("warnings", []),
                    "fill": st_qa.get("fill", {}),
                    "underutilizedPages": st_qa.get("underutilizedPages", []),
                    "page_metrics": st_qa.get("page_metrics", []),
                    "scorecard": scorecard_by_style.get(st),
                }
                for st, st_qa in qa_by_style.items()
            },
        },
        "reportPlan": plan,
        "unresolvedQuestions": updated_draft["unresolvedQuestions"],
        "variants": variants_out,
        "draft": _strip_internal_file_paths(reloaded)["draft"],
    }


@router.post("/assignments/drafts/{draft_id}/render-pdf")
async def render_assignment_pdf(draft_id: str, req: RenderPdfRequest, request: Request):
    """Generate (or re-render from edited plan without calling AI) real A4 PDFs in Modern, SRIT Classic, and SRIT Original."""
    actor = resolve_actor(request, create_guest=True)
    payload = await _execute_direct_render(actor.owner_id, draft_id, req)
    resp = JSONResponse(
        content=payload,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.post("/assignments/drafts/{draft_id}/render-pdf/start")
async def start_assignment_pdf_job(draft_id: str, req: RenderPdfRequest, request: Request):
    """Start a non-blocking background PDF generation job (avoids Render HTTP proxy timeouts and streams live stage progress)."""
    actor = resolve_actor(request, create_guest=True)
    existing = _load_owned_draft(draft_id, actor.owner_id)
    # Fail fast synchronously if required fields are missing or invalid
    try:
        _prepare_render_input(existing, req.style)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except HTTPException as e:
        raise HTTPException(status_code=422, detail=e.detail)

    _prune_render_jobs()
    job_id = req.jobId or checkpoints.digest((actor.owner_id, draft_id))[:32]

    def response(job, reused=False):
        resp = JSONResponse(
            status_code=202,
            content={
                "jobId": job["jobId"],
                "status": job["status"],
                "stage": job["stage"],
                "progress": job["progress"],
                "reused": reused,
            },
            headers={"Cache-Control": "private, no-store"},
        )
        attach_guest_cookie_if_needed(resp, request, actor)
        return resp

    # Wait only for jobs that were explicitly canceled or became obsolete.
    while True:
        existing = _load_owned_draft(draft_id, actor.owner_id)
        fingerprint = _request_fingerprint(existing, req)
        previous = _render_jobs.get(job_id)
        if previous and (previous["ownerId"], previous["draftId"]) != (actor.owner_id, draft_id):
            raise HTTPException(status_code=409, detail="Unavailable job ID")
        direct = _direct_renders.get((actor.owner_id, draft_id))
        if direct and not direct["task"].done():
            raise HTTPException(
                status_code=409,
                detail="Another report is being generated for this draft. Wait for it to finish or cancel it.",
            )
        waiting = []
        for prev_job in list(_render_jobs.values()):
            if (
                prev_job.get("ownerId") == actor.owner_id
                and prev_job.get("draftId") == draft_id
                and _job_active(prev_job)
            ):
                prev_task = prev_job.get("task")
                if prev_job.get("status") == "running":
                    if prev_job.get("publishing") == existing["revisionHash"]:
                        # This job wrote the revision itself; it is finishing, not obsolete.
                        if (req.action, req.includeAll, req.includeInlinePages) == prev_job.get("shape"):
                            return response(prev_job, reused=True)
                        raise HTTPException(
                            status_code=409,
                            detail="Another report is being generated for this draft. Wait for it to finish or cancel it.",
                        )
                    if prev_job.get("fingerprint") == fingerprint:
                        return response(prev_job, reused=True)
                    if prev_job.get("revisionHash") == existing["revisionHash"]:
                        raise HTTPException(
                            status_code=409,
                            detail="Another report is being generated for this draft. Wait for it to finish or cancel it.",
                        )
                    # The student changed the draft, so the previous work is obsolete.
                    if prev_task is not None:
                        incidents.mark_superseded(prev_task)
                    prev_job["status"] = "canceled"
                    prev_job["stage"] = "Canceled"
                    prev_job["detail"] = "The draft changed. Your newer edits were preserved."
                    if prev_task and not prev_task.done():
                        prev_task.cancel()
                if prev_task and not prev_task.done():
                    waiting.append(prev_task)
        if not waiting:
            break
        if any(t.get_loop() is not asyncio.get_running_loop() for t in waiting):
            raise HTTPException(status_code=409, detail="The previous report is stopping. Please retry shortly.")
        await asyncio.wait(waiting, timeout=10)
        if any(not t.done() for t in waiting):
            raise HTTPException(status_code=409, detail="The previous report is stopping. Please retry shortly.")

    place = _admit_render(existing)
    started_at = time.time()
    job: dict[str, Any] = {
        "jobId": job_id,
        **place,
        "ownerId": actor.owner_id,
        "draftId": draft_id,
        "fingerprint": fingerprint,
        "revisionHash": existing["revisionHash"],
        "action": req.action,
        "shape": (req.action, req.includeAll, req.includeInlinePages),
        "status": "running",
        "stage": _QUEUED_STAGE if place["turn"] else "Starting PDF generation…",
        "progress": 5,
        "startedAt": started_at,
        "updatedAt": started_at,
        "result": None,
        "detail": None,
        "statusCode": 200,
        "task": None,
    }
    _render_jobs[job_id] = job

    def _on_progress(stage: str, pct: int) -> None:
        if job["status"] == "running":
            job["stage"] = stage
            job["progress"] = max(job["progress"], min(99, int(pct)))
            job["updatedAt"] = time.time()

    async def _runner() -> None:
        try:
            from .pdf_engine import publication

            if job["turn"]:
                await _await_turn(job)
                _on_progress("Starting PDF generation…", 5)
            publication.publishing.set(lambda revision: job.update(publishing=revision))
            res = await _execute_render_pipeline(actor.owner_id, draft_id, req, progress_cb=_on_progress, job_id=job_id)
            if job["status"] != "canceled":
                job["result"] = res
                if req.includeInlinePages:
                    for old in host_limits.excess(_render_jobs, RENDER_JOB_INLINE_BYTES):
                        if old != job_id:
                            _render_jobs.pop(old, None)
                job["status"] = "done"
                job["stage"] = "Ready"
                job["progress"] = 100
        except asyncio.CancelledError:
            job["status"] = "canceled"
            job["stage"] = "Canceled"
            job["detail"] = "Generation canceled. Your form inputs were preserved."
        except HTTPException as exc:
            if job["status"] != "canceled":
                if not getattr(exc, "safe_reference", None):
                    incidents.record_standalone(actor.owner_id, exc, req.action)
                job["status"] = "error"
                job["stage"] = "Generation stopped"
                job["statusCode"] = exc.status_code
                job["detail"], job["error"] = _safe_job_error(exc)
        except Exception as exc:
            if job["status"] != "canceled":
                if not getattr(exc, "safe_reference", None):
                    incidents.record_standalone(actor.owner_id, exc, req.action)
                safe = _internal_render_error(exc)
                job["status"] = "error"
                job["stage"] = "Generation stopped"
                job["statusCode"] = safe.status_code
                job["detail"], job["error"] = _safe_job_error(safe)
        finally:
            job["updatedAt"] = time.time()

    job["task"] = asyncio.create_task(_runner())
    return response(job)


def _result_gone(result, existing):
    from .pdf_engine import cache

    return result.get("revisionHash") != existing["revisionHash"] or (
        bool(result.get("renderId")) and not cache.available(result["renderId"], result.get("style")))


@router.get("/assignments/drafts/{draft_id}/render-pdf/jobs")
async def latest_assignment_pdf_job(draft_id: str, request: Request):
    """Find the owner's most recent job so a reloaded page can resume it."""
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_draft(draft_id, actor.owner_id)
    jobs = [
        job for job in _render_jobs.values()
        if job.get("ownerId") == actor.owner_id and job.get("draftId") == draft_id
    ]
    body = {"job": None, "resumable": False}
    if jobs:
        job = max(jobs, key=lambda item: item["startedAt"])
        body["job"] = {
            "jobId": job["jobId"],
            "status": job["status"],
            "stage": job["stage"],
            "progress": job["progress"],
            "action": job.get("action", "generate"),
            "stale": (
                _result_gone(job["result"], existing)
                if job["status"] == "done" and isinstance(job.get("result"), dict)
                else existing["revisionHash"] not in (job.get("revisionHash"), job.get("publishing"))
            ),
        }
    folder = checkpoints.draft_folder(actor.owner_id, draft_id)
    if folder.is_dir():
        body["resumable"] = any(folder.glob("*.json"))
        from .pdf_engine.recovery_budget import FILENAME

        if (folder / FILENAME).exists():
            budget = _recovery_budget(actor.owner_id, draft_id, RenderPdfRequest(), existing)
            if budget and budget.exhausted():
                body.update(resumable=False, recoveryExhausted=True)
                if budget.can_start_fresh():
                    body["freshStart"] = True
    return JSONResponse(content=body, headers={"Cache-Control": "private, no-store"})


@router.get("/assignments/drafts/{draft_id}/render-pdf/jobs/{job_id}")
async def poll_assignment_pdf_job(draft_id: str, job_id: str, request: Request):
    """Poll live status & stage of an owner-scoped background PDF render job."""
    actor = resolve_actor(request, create_guest=False)
    job = _render_jobs.get(job_id)
    if not job or job.get("ownerId") != actor.owner_id or job.get("draftId") != draft_id:
        raise HTTPException(status_code=404, detail="Render job not found or expired.")
    elapsed = max(0, int(time.time() - float(job["startedAt"])))
    body: dict[str, Any] = {
        "jobId": job_id,
        "status": job["status"],
        "stage": job["stage"],
        "progress": job["progress"],
        "elapsedSeconds": elapsed,
    }
    if job["status"] == "done":
        existing = _load_owned_draft(draft_id, actor.owner_id)
        result = job["result"]
        if result and result.get("revisionHash") != existing["revisionHash"]:
            body.update(
                status="error",
                statusCode=409,
                stage="Draft changed",
                detail="The draft was edited after this report was generated. Your newer edits were preserved. Update or generate the PDF again.",
            )
        elif result and _result_gone(result, existing):
            body.update(status="error", statusCode=409, stage="Report replaced",
                        detail="This report was replaced or has expired. Update or generate the PDF again.")
        else:
            body["result"] = result
    elif job["status"] in ("error", "canceled"):
        body["detail"] = job.get("detail") or "Could not render PDF."
        body["statusCode"] = job.get("statusCode", 422)
        if job.get("error"):
            body["error"] = job["error"]
    return JSONResponse(content=body, headers={"Cache-Control": "private, no-store"})


@router.delete("/assignments/drafts/{draft_id}/render-pdf/jobs/{job_id}")
async def cancel_assignment_pdf_job(draft_id: str, job_id: str, request: Request):
    """Cancel an in-flight owner-scoped background PDF render job."""
    actor = resolve_actor(request, create_guest=False)
    job = _render_jobs.get(job_id)
    if not job or job.get("ownerId") != actor.owner_id or job.get("draftId") != draft_id:
        return JSONResponse(content={"ok": True, "status": "not_found"})
    if job.get("status") == "done":
        return JSONResponse(content={"ok": True, "status": "done"})
    if job.get("status") == "error":
        return JSONResponse(content={"ok": True, "status": "error"})
    task = job.get("task")
    if task and not task.done() and job.get("status") != "canceled":
        task.cancel()
    job["status"] = "canceled"
    job["stage"] = "Canceled"
    job["detail"] = "Generation canceled. Your form inputs were preserved."
    job["updatedAt"] = time.time()
    if task and not task.done() and task.get_loop() is asyncio.get_running_loop():
        await asyncio.wait([task], timeout=5)
    return JSONResponse(content={"ok": True, "status": "canceled"})


@router.get("/assignments/drafts/{draft_id}/pdf/{render_id}/{style}")
def serve_rendered_pdf(
    draft_id: str,
    render_id: str,
    style: str,
    request: Request,
    download: int = Query(default=0),
):
    """Serve the exact immutable PDF bytes pinned to owner, draft revision, template revision, and style."""
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_draft(draft_id, actor.owner_id)
    style = validate_pdf_style(style)
    try:
        pdf_path, meta = load_verified_render(
            render_id=render_id,
            owner_id=actor.owner_id,
            draft_id=draft_id,
            style=style,
            expected_revision_hash=existing["revisionHash"],
        )
    except PermissionError:
        raise HTTPException(status_code=403, detail="Access denied.")
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

    fname = _pdf_filename(meta.get("title") or existing["draft"].get("title") or "Report", style)
    disp = "attachment" if download else "inline"
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disp}; filename="{fname}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "X-SRIT-Style": style,
            "X-SRIT-Total-Pages": str(meta["totalPages"]),
        },
    )


@router.get("/assignments/drafts/{draft_id}/pdf/{render_id}/{style}/pages/{page_num}")
def serve_rendered_pdf_page_png(
    draft_id: str,
    render_id: str,
    style: str,
    page_num: int,
    request: Request,
):
    """Rasterize and serve one exact page PNG directly from the exact immutable PDF bytes."""
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_draft(draft_id, actor.owner_id)
    style = validate_pdf_style(style)
    try:
        png_bytes = get_or_rasterize_page_png(
            render_id=render_id,
            owner_id=actor.owner_id,
            draft_id=draft_id,
            style=style,
            page_num_1based=page_num,
            expected_revision_hash=existing["revisionHash"],
        )
    except PermissionError:
        raise HTTPException(status_code=403, detail="Access denied.")
    except (FileNotFoundError, IndexError) as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


# ==================== VERIFIED EDITABLE WORD EXPORT ====================


def _latest_render_id(owner_id: str, draft_id: str) -> str:
    from .pdf_engine import cache

    candidates = []
    if cache.PDF_CACHE_DIR.exists():
        for entry in cache.PDF_CACHE_DIR.iterdir():
            try:
                meta = cache._read_manifest(entry / "meta.json")
                if meta.get("ownerId") == owner_id and meta.get("draftId") == draft_id:
                    candidates.append((int(meta.get("createdAt", 0)), str(meta["renderId"])))
            except (OSError, ValueError, KeyError, TypeError, OverflowError):
                continue
    if not candidates:
        raise HTTPException(status_code=409, detail="Generate or update the PDF before downloading the Word document.")
    return max(candidates)[1]


async def _export_docx(draft_id: str, request: Request, render_id: Optional[str], style: Optional[str]):
    import hashlib
    from . import report_docx
    from .pdf_engine import cache
    from .reliability import contained_path
    from .report_runtime import run_render

    actor = resolve_actor(request, create_guest=False)
    if actor.owner_id == "guest:anonymous":
        raise HTTPException(status_code=404, detail="Draft not found.")
    existing = _load_owned_draft(draft_id, actor.owner_id)
    chosen = validate_pdf_style(style if style is not None else existing["draft"].get("pdfStyle"), default=DEFAULT_STYLE)
    render_id = render_id or _latest_render_id(actor.owner_id, draft_id)
    if not re.fullmatch(r"[a-f0-9]{18}", render_id):
        raise HTTPException(status_code=404, detail="Rendered report not found or expired.")

    def load():
        try:
            pdf_path, meta = load_verified_render(
                render_id=render_id, owner_id=actor.owner_id, draft_id=draft_id,
                style=chosen, expected_revision_hash=existing["revisionHash"],
            )
            contained_path(pdf_path, cache.PDF_CACHE_DIR)
            content_path = contained_path(pdf_path.parent / "content.json", cache.PDF_CACHE_DIR)
            if not meta.get("contentSha256"):
                raise HTTPException(status_code=409, detail="Update the PDF to prepare an editable Word document.")
            encoded = content_path.read_bytes()
            if hashlib.sha256(encoded).hexdigest() != meta["contentSha256"]:
                raise HTTPException(status_code=409, detail="The saved report could not be verified. Update the PDF and retry.")
            if hashlib.sha256(pdf_path.read_bytes()).hexdigest() != meta.get("pdfSha256", {}).get(chosen):
                raise HTTPException(status_code=409, detail="The saved report could not be verified. Update the PDF and retry.")
            snapshot = checkpoints.unpack(json.loads(encoded))
            return snapshot, meta, cache.stored_document(pdf_path.parent, meta, chosen)
        except PermissionError:
            raise HTTPException(status_code=403, detail="Access denied.")
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="Rendered report not found or expired. Update the PDF and retry.")
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    from .pdf_engine.paired_export import checked_word

    snapshot, meta, binary = load()

    try:
        if binary is None:
            binary = await run_render(checked_word, snapshot, chosen)
    except HTTPException:
        raise
    except Exception as exc:
        import logging
        from .reliability import new_reference

        reference = new_reference()
        error = HTTPException(status_code=503)
        incidents.attach(error, reference)
        incidents.record_standalone(actor.owner_id, error, "word-export", "direct",
                                    code="WORD_EXPORT_FAILED", phase="word-export")
        logging.getLogger(__name__).error("Word export failed reference=%s type=%s", reference, type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail=(
                "The Word document could not be completed. Your verified PDF is saved. "
                f"Retry the download. Reference: {reference}."
            ),
        )

    # The draft may have changed or been deleted while the document was being built.
    current = _load_owned_draft(draft_id, actor.owner_id)
    if current["revisionHash"] != meta["revisionHash"]:
        raise HTTPException(status_code=409, detail="Draft changed during export. Update the PDF and retry.")
    load()
    filename = _pdf_filename(meta.get("title") or "Report", chosen)[:-4] + ".docx"
    return Response(
        content=binary,
        media_type=report_docx.MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "X-SRIT-Style": chosen,
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.get("/assignments/drafts/{draft_id}/docx/{render_id}/{style}")
async def serve_rendered_docx(draft_id: str, render_id: str, style: str, request: Request):
    return await _export_docx(draft_id, request, render_id, style)


@router.post("/assignments/drafts/{draft_id}/export/docx")
async def export_assignment_docx(draft_id: str, request: Request):
    """Export the current verified report as an editable Word document."""
    actor = resolve_actor(request, create_guest=False)
    _load_owned_draft(draft_id, actor.owner_id)
    raw = await request.body()
    data = {}
    if raw:
        if len(raw) > 4096:
            raise HTTPException(status_code=413, detail="Export request is too large.")
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeError):
            raise HTTPException(status_code=400, detail="Invalid export request.")
    if not isinstance(data, dict) or set(data) - {"renderId", "style"}:
        raise HTTPException(status_code=400, detail="Export accepts only a render reference and a style.")
    render_id, style = data.get("renderId"), data.get("style")
    if (render_id is not None and not isinstance(render_id, str)) or (style is not None and not isinstance(style, str)):
        raise HTTPException(status_code=400, detail="Invalid export request.")
    return await _export_docx(draft_id, request, render_id, style)


# ==================== PRIVATE INCIDENT DIAGNOSTICS ====================

_INCIDENT_HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


def _incident_response(request, reference=None, operator=False, export=False):
    """Expired, missing, malformed and foreign references all get the same answer."""
    actor = resolve_actor(request, create_guest=False)
    allowed = actor.is_author if operator else actor.owner_id != "guest:anonymous"
    try:
        if reference is None and allowed:
            rows = incidents.recent(actor.owner_id, operator=operator)
            return JSONResponse({"incidents": rows, "policy": incidents.policy()}, headers=_INCIDENT_HEADERS)
        record = incidents.lookup(reference, actor.owner_id, operator=operator) if allowed else None
    except Exception:
        record = None
    if record is None:
        return JSONResponse({"detail": "Incident not found or expired."}, status_code=404, headers=_INCIDENT_HEADERS)
    if export:
        return Response(incidents.handoff(record), media_type="text/plain; charset=utf-8", headers={
            **_INCIDENT_HEADERS, "Content-Disposition": f'attachment; filename="incident-{record["reference"]}.txt"'})
    return JSONResponse({"incident": record}, headers=_INCIDENT_HEADERS)


@router.get("/assignments/incidents")
def list_own_incidents(request: Request):
    return _incident_response(request)


@router.get("/assignments/incidents/{reference}")
def get_own_incident(reference: str, request: Request):
    return _incident_response(request, reference)


@router.get("/assignments/incidents/{reference}/handoff")
def export_own_incident(reference: str, request: Request):
    return _incident_response(request, reference, export=True)


@router.get("/admin/incidents")
def list_all_incidents(request: Request):
    return _incident_response(request, operator=True)


@router.get("/admin/incidents/{reference}")
def get_any_incident(reference: str, request: Request):
    return _incident_response(request, reference, operator=True)


@router.get("/admin/incidents/{reference}/handoff")
def export_any_incident(reference: str, request: Request):
    return _incident_response(request, reference, operator=True, export=True)
