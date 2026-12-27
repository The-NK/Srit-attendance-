import copy
import json
import re
import time
import uuid
from typing import Any, Optional

from fastapi import HTTPException

from portal.db import db_session
from portal.models import CourseOfferingPayload, validate_academic_year

TEMPLATE_ID = "srit-student-reports"

# Strict allowlist of merge tokens supported inside deterministic templates
ALLOWED_MERGE_TOKENS = {
    "titleUpper",
    "studentName",
    "rollNumber",
    "assessmentLabel",
    "academicYear",
    "guideName",
    "hodName",
    "department",
    "principalName",
    "collegeName",
    "chairpersonName",
    "secretaryName",
    "topicChapterTitle",
}
TOKEN_PATTERN = re.compile(r"\{\{([A-Za-z0-9_]+)\}\}")


def safe_merge_template(template_str: str, values: dict[str, str]) -> tuple[str, list[str]]:
    """Deterministically substitute allowlisted {{token}} fields without executing code.
    Records missing tokens in `unresolved` and renders clean printable blanks (never raw {{...}})."""
    unresolved: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        tok = match.group(1)
        if tok not in ALLOWED_MERGE_TOKENS:
            unresolved.append(tok)
            return "________________"
        val = (values.get(tok) or "").strip()
        if not val:
            unresolved.append(tok)
            return "________________"
        return val

    merged = TOKEN_PATTERN.sub(_replace, template_str)
    return merged, sorted(set(unresolved))


def get_latest_published_template() -> tuple[int, dict[str, Any]]:
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT revision, data_json FROM template_revisions
            WHERE template_id = ? AND status = 'published'
            ORDER BY revision DESC LIMIT 1
            """,
            (TEMPLATE_ID,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=500, detail="Template registry is not initialized.")
    return int(row["revision"]), json.loads(row["data_json"])


def get_template_by_revision(revision: int) -> Optional[dict[str, Any]]:
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT data_json FROM template_revisions
            WHERE template_id = ? AND revision = ? AND status IN ('published', 'archived')
            ORDER BY CASE status WHEN 'published' THEN 0 ELSE 1 END LIMIT 1
            """,
            (TEMPLATE_ID, revision),
        ).fetchone()
    if not row:
        return None
    return json.loads(row["data_json"])


def get_template_draft() -> Optional[dict[str, Any]]:
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT revision, data_json, note, created_at FROM template_revisions
            WHERE template_id = ? AND status = 'draft'
            ORDER BY revision DESC LIMIT 1
            """,
            (TEMPLATE_ID,),
        ).fetchone()
    if not row:
        return None
    return {
        "revision": int(row["revision"]),
        "status": "draft",
        "data": json.loads(row["data_json"]),
        "note": row["note"],
        "createdAt": row["created_at"],
    }


def list_template_revisions() -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT revision, status, note, created_by, created_at
            FROM template_revisions
            WHERE template_id = ?
            ORDER BY revision DESC, status ASC
            """,
            (TEMPLATE_ID,),
        ).fetchall()
    return [
        {
            "revision": int(r["revision"]),
            "status": r["status"],
            "note": r["note"],
            "createdBy": r["created_by"],
            "createdAt": r["created_at"],
        }
        for r in rows
    ]


def validate_template_structure(data: dict[str, Any]) -> None:
    """Validate required template keys and branch completeness before saving or publishing."""
    for req_key in ("institution", "programme", "branches", "reportStyle", "mini", "caseStudy", "seminar"):
        if req_key not in data or not isinstance(data[req_key], dict):
            raise HTTPException(status_code=400, detail=f"Template missing required object '{req_key}'.")

    inst = data["institution"]
    if not inst.get("name") or not inst.get("vision") or not isinstance(inst.get("mission"), dict):
        raise HTTPException(status_code=400, detail="Institution name, vision, and mission (M1-M4) are required.")
    for mk in ("M1", "M2", "M3", "M4"):
        if not inst["mission"].get(mk):
            raise HTTPException(status_code=400, detail=f"Institution mission missing '{mk}'.")

    selector = data["mini"].get("branchSelector", {})
    options = selector.get("options", []) if isinstance(selector, dict) else None
    if not isinstance(options, list) or not options or any(not isinstance(c, str) or not c for c in options):
        raise HTTPException(status_code=400, detail="mini.branchSelector.options must be a non-empty list of branch codes.")
    if len(set(options)) != len(options):
        raise HTTPException(status_code=400, detail="mini.branchSelector.options contains duplicate branch codes.")
    branches = data["branches"]
    for code in options:
        if code not in branches:
            raise HTTPException(status_code=400, detail=f"Branch '{code}' listed in options is missing from branches.")
        b = branches[code]
        if not isinstance(b, dict):
            raise HTTPException(status_code=400, detail=f"Branch '{code}' must be an object.")
        if not b.get("branch") or not b.get("department") or not b.get("vision") or not isinstance(b.get("mission"), dict) or not b["mission"]:
            raise HTTPException(status_code=400, detail=f"Branch '{code}' must define branch, department, vision, and mission.")


def _validate_template_content(data: dict[str, Any]) -> None:
    validate_template_structure(data)
    try:
        encoded = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, RecursionError):
        raise HTTPException(status_code=400, detail="Template must contain valid JSON data.")
    if len(encoded) > 1024 * 1024:
        raise HTTPException(status_code=400, detail="Template exceeds the 1 MB limit.")
    stack = [(data, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > 40:
            raise HTTPException(status_code=400, detail="Template nesting is too deep.")
        if isinstance(value, dict):
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, list):
            stack.extend((v, depth + 1) for v in value)
        elif isinstance(value, str):
            if re.search(r"<\s*/?\s*(script|iframe|object|embed)\b|javascript\s*:", value, re.I):
                raise HTTPException(status_code=400, detail="Template contains unsafe active content.")


def _begin_template_write(conn) -> int:
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        "SELECT MAX(revision) AS latest FROM template_revisions WHERE template_id=? AND status IN ('published','archived')",
        (TEMPLATE_ID,),
    ).fetchone()
    if not row or row["latest"] is None:
        raise HTTPException(status_code=500, detail="Template registry is not initialized.")
    return int(row["latest"]) + 1


def save_template_draft(data: dict[str, Any], note: str = "", actor_label: str = "author") -> dict[str, Any]:
    _validate_template_content(data)
    draft_data = copy.deepcopy(data)
    now = int(time.time())
    with db_session() as conn:
        next_rev = _begin_template_write(conn)
        draft_data["templateId"] = TEMPLATE_ID
        draft_data["revision"] = next_rev
        conn.execute("DELETE FROM template_revisions WHERE template_id = ? AND status = 'draft'", (TEMPLATE_ID,))
        conn.execute(
            """INSERT INTO template_revisions (template_id, revision, status, data_json, note, created_by, created_at)
               VALUES (?, ?, 'draft', ?, ?, ?, ?)""",
            (TEMPLATE_ID, next_rev, json.dumps(draft_data, ensure_ascii=False), note.strip()[:240], actor_label, now),
        )
    return {"revision": next_rev, "status": "draft", "data": draft_data, "note": note.strip()[:240]}


def publish_template_draft(note: str = "", actor_label: str = "author") -> dict[str, Any]:
    now = int(time.time())
    with db_session() as conn:
        new_rev = _begin_template_write(conn)
        draft = conn.execute(
            "SELECT data_json, note FROM template_revisions WHERE template_id=? AND status='draft' ORDER BY revision DESC LIMIT 1",
            (TEMPLATE_ID,),
        ).fetchone()
        if not draft:
            raise HTTPException(status_code=404, detail="No unpublished template draft exists.")
        pub_data = json.loads(draft["data_json"])
        _validate_template_content(pub_data)
        pub_data["revision"] = new_rev
        pub_data["status"] = "published"
        final_note = note.strip()[:240] or draft["note"] or f"Published revision {new_rev}"
        conn.execute("UPDATE template_revisions SET status='archived' WHERE template_id=? AND status='published'", (TEMPLATE_ID,))
        conn.execute("DELETE FROM template_revisions WHERE template_id=? AND status='draft'", (TEMPLATE_ID,))
        conn.execute(
            """INSERT INTO template_revisions (template_id, revision, status, data_json, note, created_by, created_at)
               VALUES (?, ?, 'published', ?, ?, ?, ?)""",
            (TEMPLATE_ID, new_rev, json.dumps(pub_data, ensure_ascii=False), final_note, actor_label, now),
        )
    return {"revision": new_rev, "status": "published", "data": pub_data, "note": final_note}


def rollback_template(target_revision: int, actor_label: str = "author") -> dict[str, Any]:
    now = int(time.time())
    note = f"Rolled back to revision {target_revision}"
    with db_session() as conn:
        new_rev = _begin_template_write(conn)
        target = conn.execute(
            """SELECT data_json FROM template_revisions WHERE template_id=? AND revision=?
               AND status IN ('published','archived')
               ORDER BY CASE status WHEN 'published' THEN 0 ELSE 1 END LIMIT 1""",
            (TEMPLATE_ID, target_revision),
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail=f"Template revision {target_revision} not found.")
        rolled = json.loads(target["data_json"])
        _validate_template_content(rolled)
        rolled["revision"] = new_rev
        rolled["status"] = "published"
        conn.execute("UPDATE template_revisions SET status='archived' WHERE template_id=? AND status='published'", (TEMPLATE_ID,))
        conn.execute(
            """INSERT INTO template_revisions (template_id, revision, status, data_json, note, created_by, created_at)
               VALUES (?, ?, 'published', ?, ?, ?, ?)""",
            (TEMPLATE_ID, new_rev, json.dumps(rolled, ensure_ascii=False), note, actor_label, now),
        )
        # An unpublished draft was based on the previous published revision.
        conn.execute("UPDATE template_revisions SET revision=? WHERE template_id=? AND status='draft'",
                     (new_rev + 1, TEMPLATE_ID))
        draft = conn.execute("SELECT id, data_json FROM template_revisions WHERE template_id=? AND status='draft'",
                             (TEMPLATE_ID,)).fetchone()
        if draft:
            pending = json.loads(draft["data_json"])
            pending["revision"] = new_rev + 1
            conn.execute("UPDATE template_revisions SET data_json=? WHERE id=?",
                         (json.dumps(pending, ensure_ascii=False), draft["id"]))
    return {"revision": new_rev, "status": "published", "rolledBackFrom": target_revision, "data": rolled}


def compute_template_diff(old_data: dict[str, Any], new_data: dict[str, Any], prefix: str = "") -> list[dict[str, Any]]:
    """Compute a readable field-by-field diff between two template revisions."""
    diffs: list[dict[str, Any]] = []
    if isinstance(old_data, dict) and isinstance(new_data, dict):
        all_keys = sorted(set(old_data.keys()) | set(new_data.keys()))
        for k in all_keys:
            if k in ("revision", "status"):
                continue
            path = f"{prefix}.{k}" if prefix else k
            if k not in old_data:
                diffs.append({"path": path, "old": None, "new": new_data[k]})
            elif k not in new_data:
                diffs.append({"path": path, "old": old_data[k], "new": None})
            else:
                diffs.extend(compute_template_diff(old_data[k], new_data[k], path))
    elif old_data != new_data:
        diffs.append({"path": prefix, "old": old_data, "new": new_data})
    return diffs


def get_sorted_department_missions(branch_record: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Return department missions in strict numeric order: [(raw_key, display_label, exact_text)].
    E.g. ('DM1', 'DM 1', 'Continuous enhancement...') — never truncating DM4 for MEC."""
    mission_map = branch_record.get("mission") or {}

    def _sort_key(k: str) -> tuple[int, str]:
        m = re.search(r"(\d+)", k)
        return (int(m.group(1)) if m else 999, k)

    ordered = []
    for k in sorted(mission_map.keys(), key=_sort_key):
        m = re.match(r"^DM\s*(\d+)$", k.strip(), re.IGNORECASE)
        label = f"DM {m.group(1)}" if m else k
        ordered.append((k, label, mission_map[k]))
    return ordered


def get_sorted_institution_missions(inst_record: dict[str, Any]) -> list[tuple[str, str]]:
    mission_map = inst_record.get("mission") or {}

    def _sort_key(k: str) -> tuple[int, str]:
        m = re.search(r"(\d+)", k)
        return (int(m.group(1)) if m else 999, k)

    return [(k, mission_map[k]) for k in sorted(mission_map.keys(), key=_sort_key)]


def list_course_offerings(branch_code: Optional[str] = None, academic_year: Optional[str] = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM course_offerings WHERE 1=1"
    params: list[Any] = []
    if branch_code:
        sql += " AND branch_code = ?"
        params.append(branch_code.strip().upper())
    if academic_year:
        sql += " AND academic_year = ?"
        params.append(academic_year.strip())
    sql += " ORDER BY academic_year DESC, course_code ASC"
    with db_session() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [
        {
            "id": r["id"],
            "branchCode": r["branch_code"],
            "academicYear": r["academic_year"],
            "courseCode": r["course_code"],
            "courseTitle": r["course_title"],
            "courseType": r["course_type"],
            "regulation": r["regulation"],
            "classLine": r["class_line"],
            "semester": r["semester"],
            "section": r["section"],
            "assessmentLabel": r["assessment_label"],
            "guideName": r["guide_name"],
            "guideQualifications": r["guide_qualifications"],
            "guideDesignation": r["guide_designation"],
            "coordinatorName": r["coordinator_name"],
            "coordinatorQualifications": r["coordinator_qualifications"],
            "coordinatorDesignation": r["coordinator_designation"],
            "hodName": r["hod_name"],
            "hodQualifications": r["hod_qualifications"],
            "hodDesignation": r["hod_designation"],
            "principalName": r["principal_name"],
            "chairpersonName": r["chairperson_name"],
            "secretaryName": r["secretary_name"],
        }
        for r in rows
    ]


def upsert_course_offering(payload: CourseOfferingPayload) -> dict[str, Any]:
    year = validate_academic_year(payload.academicYear, required=True)
    bcode = payload.branchCode.strip().upper()
    ccode = payload.courseCode.strip().upper()
    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO course_offerings (
                branch_code, academic_year, course_code, course_title, course_type,
                regulation, class_line, semester, section, assessment_label,
                guide_name, guide_qualifications, guide_designation,
                coordinator_name, coordinator_qualifications, coordinator_designation,
                hod_name, hod_qualifications, hod_designation,
                principal_name, chairperson_name, secretary_name, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(branch_code, academic_year, course_code) DO UPDATE SET
                course_title=excluded.course_title,
                course_type=excluded.course_type,
                regulation=excluded.regulation,
                class_line=excluded.class_line,
                semester=excluded.semester,
                section=excluded.section,
                assessment_label=excluded.assessment_label,
                guide_name=excluded.guide_name,
                guide_qualifications=excluded.guide_qualifications,
                guide_designation=excluded.guide_designation,
                coordinator_name=excluded.coordinator_name,
                coordinator_qualifications=excluded.coordinator_qualifications,
                coordinator_designation=excluded.coordinator_designation,
                hod_name=excluded.hod_name,
                hod_qualifications=excluded.hod_qualifications,
                hod_designation=excluded.hod_designation,
                principal_name=excluded.principal_name,
                chairperson_name=excluded.chairperson_name,
                secretary_name=excluded.secretary_name,
                updated_at=excluded.updated_at
            """,
            (
                bcode, year, ccode, payload.courseTitle.strip(), payload.courseType.strip(),
                payload.regulation.strip(), payload.classLine.strip(), payload.semester.strip(),
                payload.section.strip(), payload.assessmentLabel.strip() or "CAA",
                payload.guideName.strip(), payload.guideQualifications.strip(), payload.guideDesignation.strip(),
                payload.coordinatorName.strip(), payload.coordinatorQualifications.strip(), payload.coordinatorDesignation.strip(),
                payload.hodName.strip(), payload.hodQualifications.strip(), payload.hodDesignation.strip(),
                payload.principalName.strip(), payload.chairpersonName.strip(), payload.secretaryName.strip(), now,
            ),
        )
    matches = [
        x for x in list_course_offerings(branch_code=bcode, academic_year=year)
        if x["courseCode"] == ccode
    ]
    return matches[0]


def get_asset_path(asset_id: Optional[str]) -> Optional[str]:
    if not asset_id:
        return None
    with db_session() as conn:
        row = conn.execute("SELECT file_path FROM template_assets WHERE id = ?", (asset_id,)).fetchone()
    return row["file_path"] if row else None


def save_template_asset(kind: str, filename: str, mime_type: str, file_path: str, uploaded_by: str) -> str:
    asset_id = f"{kind}_{uuid.uuid4().hex[:12]}"
    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO template_assets (id, kind, filename, mime_type, file_path, uploaded_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (asset_id, kind, filename, mime_type, file_path, uploaded_by, now),
        )
    return asset_id
