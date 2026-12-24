import copy
import json
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask

from portal.ai_provider import AIProviderError, generate_report_sections, get_ai_provider_status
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
from portal.db import ASSETS_DIR, PRIVATE_UPLOADS_DIR, db_session
from portal.diagram_renderer import sanitize_and_save_photo
from portal.layout_engine import build_and_stabilize_docx, has_libreoffice
from portal.models import (
    CourseOfferingPayload,
    CreateDraftRequest,
    GenerateDraftRequest,
    LoginRequest,
    RegenerateSectionRequest,
    RegisterRequest,
    StudentProfilePayload,
    TemplateDraftUpdate,
    TemplatePublishRequest,
    TemplateRollbackRequest,
    format_date_ddmmyyyy,
    reject_template_tampering,
    validate_academic_year,
    validate_branch_code,
    validate_roll_number_preserve_zeros,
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

router = APIRouter(prefix="/api/tools", tags=["assignments-and-identity"])

MAX_PHOTO_BYTES = 8 * 1024 * 1024  # 8 MB per photo
MAX_PHOTOS_PER_DRAFT = 12


def _safe_filename(name: str, fallback: str = "SRIT_Report") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return (cleaned or fallback)[:90]


def _default_sections_for_report(report_type: str, template: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if report_type == "mini":
        keys = [
            "abstract",
            "ch1_1", "ch1_2", "ch1_3", "ch1_4", "ch1_5",
            "ch2_1", "ch2_2", "ch2_3", "ch2_4",
            "ch3_1", "ch3_2", "ch3_3", "ch3_4",
            "ch4_1", "ch4_2", "ch4_3", "ch4_4",
            "conclusion",
        ]
        return {k: {"paragraphs": [], "bullets": [], "citedSourceIds": []} for k in keys}
    if report_type == "caseStudy":
        return {
            re.sub(r"[^a-z0-9]+", "_", sec.lower()).strip("_"): {"paragraphs": [], "bullets": [], "citedSourceIds": []}
            for sec in template["caseStudy"]["sections"]
        }
    return {
        re.sub(r"[^a-z0-9]+", "_", sec.lower()).strip("_"): {"paragraphs": [], "bullets": [], "citedSourceIds": []}
        for sec in template["seminar"]["sections"]
    }


def _section_specs_for_report(report_type: str, template: dict[str, Any], draft: dict[str, Any]) -> list[dict[str, str]]:
    if report_type == "mini":
        return [
            {"id": "ch1_1", "label": "1.1 Overview"},
            {"id": "ch1_2", "label": "1.2 Core Concept"},
            {"id": "ch1_3", "label": "1.3 Types or Components"},
            {"id": "ch1_4", "label": "1.4 Applications"},
            {"id": "ch1_5", "label": "1.5 SDGs Addressed (with justified connection)"},
            {"id": "ch2_1", "label": "2.1 Literature Survey"},
            {"id": "ch2_2", "label": "2.2 Need for the Study"},
            {"id": "ch2_3", "label": "2.3 Topic-Specific Review 1"},
            {"id": "ch2_4", "label": "2.4 Topic-Specific Review 2"},
            {"id": "ch3_1", "label": "3.1 Main Topic Architecture & Components"},
            {"id": "ch3_2", "label": "3.2 Working Method"},
            {"id": "ch3_3", "label": "3.3 Interactions & Labelled Diagram / Table"},
            {"id": "ch3_4", "label": "3.4 Practical Design Considerations"},
            {"id": "ch4_1", "label": "4.1 Operation Workflow"},
            {"id": "ch4_2", "label": "4.2 Worked Example"},
            {"id": "ch4_3", "label": "4.3 Performance and Efficiency"},
            {"id": "ch4_4", "label": "4.4 Advantages and Limitations"},
            {"id": "conclusion", "label": "Conclusion"},
            {"id": "abstract", "label": "Abstract (summarize actual problem, approach, and supported findings from the chapters)"},
        ]
    if report_type == "caseStudy":
        return [
            {"id": re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_"), "label": s}
            for s in template["caseStudy"]["sections"]
        ]
    return [
        {"id": re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_"), "label": s}
        for s in template["seminar"]["sections"]
    ]


def _default_draft_body(report_type: str, template: dict[str, Any]) -> dict[str, Any]:
    style = copy.deepcopy(template.get("reportStyle", {}))
    style["paper"] = template.get(report_type, {}).get("paper", "A4")
    rubric = None
    if report_type == "caseStudy":
        rubric = copy.deepcopy(template["caseStudy"]["rubric"])
    elif report_type == "seminar":
        rubric = copy.deepcopy(template["seminar"]["rubric"])

    return {
        "reportType": report_type,
        "branchCode": None,  # ALWAYS null on new or duplicated Mini Project!
        "academicYear": None,  # ALWAYS null on new or duplicated assignment!
        "title": "",
        "topicChapterTitle": "",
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
        "guideDepartment": "",
        "coordinatorName": "",
        "coordinatorQualifications": "",
        "coordinatorDesignation": "",
        "hodName": "",
        "hodQualifications": "",
        "hodDesignation": "",
        "principalName": "",
        "chairpersonName": "",
        "secretaryName": "",
        "date": "",
        "place": template["institution"].get("location", "Ananthapuramu"),
        "presentationDate": "",
        "durationValue": "",
        "durationUnit": "Minutes",
        "duration": "",
        "mode": "Offline",
        "sdgs": [],
        "notes": "",
        "actualResults": "",
        "rubric": rubric,
        "references": [],
        "sections": _default_sections_for_report(report_type, template),
        "subsectionTitles": {},
        "unresolvedQuestions": [],
        "sectionHistory": {},
        "style": style,
    }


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
    draft_data = json.loads(row["draft_json"])
    latest_rev, latest_tpl = get_latest_published_template()
    template_diff = (
        compute_template_diff(pinned_template, latest_tpl)
        if int(row["template_revision"]) < latest_rev
        else []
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
        "files": [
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
        ],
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
            "libreOfficeAvailable": has_libreoffice(),
        },
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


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
    resp = JSONResponse(content={"ok": True}, headers={"Cache-Control": "no-store"})
    clear_user_cookie(resp, request)
    return resp


@router.post("/guest/clear")
def clear_guest_data(request: Request):
    """Clear all server-side private guest drafts, uploads, assistant chats, and PPT decks."""
    actor = resolve_actor(request, create_guest=False)
    if actor.owner_id.startswith("guest:") and actor.owner_id != "guest:anonymous":
        with db_session() as conn:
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
            conn.execute("DELETE FROM ppt_decks WHERE owner_id = ?", (actor.owner_id,))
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
    branch_rec = tpl["branches"][code]
    return JSONResponse(
        content={
            "revision": pub_rev,
            "branchCode": code,
            "branch": branch_rec,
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
            SELECT id, report_type, branch_code, academic_year, template_revision, title, created_at, updated_at
            FROM assignment_drafts WHERE owner_id = ? ORDER BY updated_at DESC LIMIT 50
            """,
            (actor.owner_id,),
        ).fetchall()
    resp = JSONResponse(
        content={
            "drafts": [
                {
                    "id": r["id"],
                    "reportType": r["report_type"],
                    "branchCode": r["branch_code"],
                    "academicYear": r["academic_year"],
                    "templateRevision": r["template_revision"],
                    "title": r["title"],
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


@router.post("/assignments/drafts")
def create_assignment_draft(req: CreateDraftRequest, request: Request):
    actor = resolve_actor(request, create_guest=True)
    rev, tpl = get_latest_published_template()
    draft_body = _default_draft_body(req.reportType, tpl)

    if req.duplicateFromId:
        src = _load_owned_draft(req.duplicateFromId, actor.owner_id)
        if src["reportType"] != req.reportType:
            raise HTTPException(status_code=400, detail="Cannot duplicate across different report types.")
        draft_body = copy.deepcopy(src["draft"])
        # CRITICAL CONTRACT: Every new or duplicated assignment starts with academicYear=null
        # AND every new or duplicated Mini Project starts with branchCode=null!
        draft_body["academicYear"] = None
        if req.reportType == "mini":
            draft_body["branchCode"] = None
            draft_body["department"] = ""
            draft_body["coordinatorName"] = ""
            draft_body["coordinatorQualifications"] = ""
            draft_body["coordinatorDesignation"] = ""
            draft_body["hodName"] = ""
            draft_body["hodQualifications"] = ""
            draft_body["hodDesignation"] = ""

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
                draft_body.get("title", ""),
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
    # Safe field allowlist for student submission updates
    allowed_fields = {
        "branchCode", "academicYear", "title", "topicChapterTitle",
        "studentName", "rollNumber", "yearOfStudy", "semester", "section", "classLine", "department",
        "courseTitle", "courseCode", "courseType", "regulation", "assessmentLabel",
        "guideName", "guideQualifications", "guideDesignation", "guideDepartment",
        "coordinatorName", "coordinatorQualifications", "coordinatorDesignation",
        "hodName", "hodQualifications", "hodDesignation",
        "principalName", "chairpersonName", "secretaryName",
        "date", "place", "presentationDate", "durationValue", "durationUnit", "duration", "mode",
        "sdgs", "notes", "actualResults", "rubric", "references", "sections", "subsectionTitles",
        "unresolvedQuestions", "sectionHistory", "style",
    }

    prev_branch = merged.get("branchCode")
    for k in allowed_fields:
        if k in incoming:
            merged[k] = incoming[k]

    # Validate academicYear if non-empty
    if merged.get("academicYear"):
        merged["academicYear"] = validate_academic_year(merged["academicYear"], required=True)
    else:
        merged["academicYear"] = None

    # Validate roll number if non-empty (preserving leading zeroes!)
    if merged.get("rollNumber"):
        merged["rollNumber"] = validate_roll_number_preserve_zeros(merged["rollNumber"], required=False)

    # Validate branchCode against pinned template
    if merged.get("branchCode"):
        validated_branch = validate_branch_code(merged["branchCode"], pinned_tpl, required=False)
        merged["branchCode"] = validated_branch
        # If Mini Project branch changed, clear stale branch-specific coordinator/HOD prefills if not explicitly overwritten
        if report_type == "mini" and validated_branch != prev_branch:
            merged["department"] = pinned_tpl["branches"][validated_branch]["department"]
            if "coordinatorName" not in incoming or incoming.get("coordinatorName") == existing["draft"].get("coordinatorName"):
                merged["coordinatorName"] = ""
                merged["coordinatorQualifications"] = ""
                merged["coordinatorDesignation"] = ""
            if "hodName" not in incoming or incoming.get("hodName") == existing["draft"].get("hodName"):
                merged["hodName"] = ""
                merged["hodQualifications"] = ""
                merged["hodDesignation"] = ""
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
        for row in merged["rubric"][:10]:
            if isinstance(row, list) and len(row) >= 2:
                sanitized_rubric.append([str(row[0])[:120], int(row[1]) if str(row[1]).isdigit() else 2, None])
        merged["rubric"] = sanitized_rubric

    now = int(time.time())
    with db_session() as conn:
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
                str(merged.get("title") or "").strip()[:240],
                now,
                draft_id,
                actor.owner_id,
            ),
        )

    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    resp = JSONResponse(content=bundle, headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.post("/assignments/drafts/{draft_id}/upgrade-template")
def upgrade_draft_template(draft_id: str, request: Request):
    """Explicitly upgrade an older draft to the latest published template revision after viewing the diff."""
    actor = resolve_actor(request, create_guest=True)
    existing = _load_owned_draft(draft_id, actor.owner_id)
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
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    resp = JSONResponse(content=bundle, headers={"Cache-Control": "no-store"})
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.delete("/assignments/drafts/{draft_id}")
def delete_assignment_draft(draft_id: str, request: Request):
    actor = resolve_actor(request, create_guest=False)
    existing = _load_owned_draft(draft_id, actor.owner_id)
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
        raise HTTPException(status_code=400, detail=f"Maximum {MAX_PHOTOS_PER_DRAFT} files per draft.")

    raw = await file.read()
    if not raw or len(raw) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=400, detail="Image must be between 1 byte and 8 MB.")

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
                file_id, draft_id, actor.owner_id, kind, _safe_filename(file.filename or "photo.jpg"),
                str(dest), mime, w, h, 0, caption.strip()[:180], int(bool(isGeotagged)), sort_order, now,
            ),
        )

    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    created_file = next((f for f in bundle["files"] if f["id"] == file_id), None)
    resp = JSONResponse(
        content={"ok": True, "fileId": file_id, "file": created_file, "files": bundle["files"]},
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
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    return {"ok": True, "files": bundle["files"]}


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
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    return {"ok": True, "files": bundle["files"]}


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
    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    return {"ok": True, "files": bundle["files"]}


# ==================== AI GENERATION & ONE-SECTION REGENERATION ====================

@router.post("/assignments/drafts/{draft_id}/generate")
async def generate_assignment_draft_ai(draft_id: str, req: GenerateDraftRequest, request: Request):
    actor = resolve_actor(request, create_guest=True)
    existing = _load_owned_draft(draft_id, actor.owner_id)
    report_type = existing["reportType"]
    pinned_tpl = existing["pinnedTemplate"]
    draft = existing["draft"]

    # Enforce required Academic Year & Mini Project Branch BEFORE calling AI!
    validate_academic_year(draft.get("academicYear"), required=True)
    if report_type == "mini":
        validate_branch_code(draft.get("branchCode"), pinned_tpl, required=True)
    topic = str(draft.get("title") or "").strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Please enter the report topic/title before generating.")

    all_specs = _section_specs_for_report(report_type, pinned_tpl, draft)
    if req.sectionIds:
        allowed_set = {s["id"] for s in all_specs}
        specs = [s for s in all_specs if s["id"] in req.sectionIds and s["id"] in allowed_set]
        if not specs:
            raise HTTPException(status_code=400, detail="No valid sectionIds supplied.")
    else:
        # Never overwrite already-edited sections unless explicitly requested!
        existing_secs = draft.get("sections") or {}
        def _has_content(val: Any) -> bool:
            if isinstance(val, dict):
                return bool(val.get("paragraphs") or val.get("bullets"))
            return bool(str(val or "").strip())

        specs = [
            s for s in all_specs
            if not _has_content(existing_secs.get(s["id"]))
        ] or all_specs

    try:
        gen_result = await generate_report_sections(
            owner_id=actor.owner_id,
            draft_id=draft_id,
            report_type=report_type,
            topic=topic,
            course_title=str(draft.get("courseTitle") or ""),
            course_type=str(draft.get("courseType") or "Theory"),
            section_specs=specs,
            length=req.length,
            student_notes=(req.notes or str(draft.get("notes") or "")) + (f"\n{req.instructions}" if req.instructions else ""),
            permitted_sources=draft.get("references") or [],
        )
    except AIProviderError as e:
        raise HTTPException(status_code=e.status_code, detail={"message": e.message, "code": e.code})

    updated = copy.deepcopy(draft)
    updated.setdefault("sections", {})
    for sid, sec_obj in gen_result["sections"].items():
        updated["sections"][sid] = sec_obj
    if gen_result.get("topicChapterTitle") and not updated.get("topicChapterTitle"):
        updated["topicChapterTitle"] = gen_result["topicChapterTitle"]
    updated["unresolvedQuestions"] = gen_result.get("unresolvedQuestions", [])

    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            "UPDATE assignment_drafts SET draft_json = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
            (json.dumps(updated, ensure_ascii=False), now, draft_id, actor.owner_id),
        )

    bundle = _strip_internal_file_paths(_load_owned_draft(draft_id, actor.owner_id))
    return JSONResponse(content={"ok": True, "generatedSectionIds": list(gen_result["sections"].keys()), **bundle}, headers={"Cache-Control": "no-store"})


@router.post("/assignments/drafts/{draft_id}/regenerate-section")
async def regenerate_single_section(draft_id: str, req: RegenerateSectionRequest, request: Request):
    """Regenerate one section only, returning previous + candidate for side-by-side diff and undo."""
    actor = resolve_actor(request, create_guest=True)
    existing = _load_owned_draft(draft_id, actor.owner_id)
    report_type = existing["reportType"]
    pinned_tpl = existing["pinnedTemplate"]
    draft = existing["draft"]

    validate_academic_year(draft.get("academicYear"), required=True)
    if report_type == "mini":
        validate_branch_code(draft.get("branchCode"), pinned_tpl, required=True)
    topic = str(draft.get("title") or "").strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Please enter the report topic/title first.")

    all_specs = _section_specs_for_report(report_type, pinned_tpl, draft)
    spec = next((s for s in all_specs if s["id"] == req.sectionId), None)
    if not spec:
        raise HTTPException(status_code=400, detail=f"Unknown sectionId '{req.sectionId}'.")

    previous_section = copy.deepcopy((draft.get("sections") or {}).get(req.sectionId) or {"paragraphs": [], "bullets": []})

    try:
        gen_result = await generate_report_sections(
            owner_id=actor.owner_id,
            draft_id=f"{draft_id}:regen:{req.sectionId}",
            report_type=report_type,
            topic=topic,
            course_title=str(draft.get("courseTitle") or ""),
            course_type=str(draft.get("courseType") or "Theory"),
            section_specs=[spec],
            length=req.length,
            student_notes=(str(draft.get("notes") or "") + (f"\nRegeneration focus: {req.guidance}" if req.guidance else "")).strip(),
            permitted_sources=draft.get("references") or [],
            current_context={"previousDraftOfThisSection": previous_section},
        )
    except AIProviderError as e:
        raise HTTPException(status_code=e.status_code, detail={"message": e.message, "code": e.code})

    candidate = gen_result["sections"].get(req.sectionId)
    if not candidate:
        raise HTTPException(status_code=502, detail="AI provider did not return the requested section.")

    # Do NOT overwrite student edits until user explicitly accepts (or allow undo via sectionHistory)
    return JSONResponse(
        content={
            "ok": True,
            "sectionId": req.sectionId,
            "previous": previous_section,
            "candidate": candidate,
            "unresolvedQuestions": gen_result.get("unresolvedQuestions", []),
        },
        headers={"Cache-Control": "no-store"},
    )


# ==================== PREVIEW & GENUINE DOCX EXPORT ====================

@router.post("/assignments/drafts/{draft_id}/preview")
async def preview_assignment_draft(draft_id: str, request: Request):
    """Render paginated preview from the exact stabilized DOCX revision (never calls AI)."""
    actor = resolve_actor(request, create_guest=True)
    existing = _load_owned_draft(draft_id, actor.owner_id)
    with tempfile.TemporaryDirectory(prefix="srit_prev_") as tmp_str:
        out_docx = Path(tmp_str) / "preview.docx"
        meta = await build_and_stabilize_docx(
            report_type=existing["reportType"],
            draft_data=existing["draft"],
            template=existing["pinnedTemplate"],
            out_docx_path=out_docx,
            attached_files=existing["files"],
            render_preview_pngs=True,
            preview_dpi=100,
        )
    return JSONResponse(
        content={
            "ok": True,
            "draftId": draft_id,
            "branchCode": existing["branchCode"],
            "academicYear": existing["academicYear"],
            **meta,
        },
        headers={"Cache-Control": "no-store"},
    )


@router.post("/assignments/drafts/{draft_id}/export/docx")
async def export_assignment_docx(draft_id: str, request: Request):
    """Export genuine, editable Word (.docx) using strictly server-owned pinned template text."""
    actor = resolve_actor(request, create_guest=True)
    existing = _load_owned_draft(draft_id, actor.owner_id)

    tmp_dir = Path(tempfile.mkdtemp(prefix="srit_export_"))
    title_slug = _safe_filename(existing["draft"].get("title") or existing["reportType"])
    type_tag = {"mini": "Mini_Project", "caseStudy": "Case_Study", "seminar": "Seminar_Report"}[existing["reportType"]]
    filename = f"SRIT_{type_tag}_{title_slug}.docx"
    out_docx = tmp_dir / filename

    try:
        meta = await build_and_stabilize_docx(
            report_type=existing["reportType"],
            draft_data=existing["draft"],
            template=existing["pinnedTemplate"],
            out_docx_path=out_docx,
            attached_files=existing["files"],
            render_preview_pngs=False,
        )
    except Exception:
        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    import shutil
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
        "X-SRIT-Paginated": "true" if meta.get("paginated") else "false",
        "X-SRIT-Total-Pages": str(meta.get("totalPages") or ""),
        "X-SRIT-Unresolved-Tokens": ",".join(meta.get("unresolvedTokens") or []),
    }
    return FileResponse(
        path=str(out_docx),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=filename,
        headers=headers,
        background=BackgroundTask(shutil.rmtree, tmp_dir, True),
    )
