import re
from typing import Any, Literal, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field

ROLL_REGEX = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,31}$")
ACADEMIC_YEAR_REGEX = re.compile(r"^(\d{4})-(\d{4})$")
DATE_DDMMYYYY_REGEX = re.compile(r"^(\d{2})-(\d{2})-(\d{4})$")
DATE_ISO_REGEX = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")

# Keys that clients are NEVER allowed to override directly in a student report submission
FORBIDDEN_CLIENT_TEMPLATE_KEYS = {
    "institution",
    "branches",
    "programme",
    "institutionVision",
    "institutionMission",
    "departmentVision",
    "departmentMission",
    "vision",
    "mission",
    "pinnedTemplate",
    "template",
    "certificateTemplate",
    "declarationTemplate",
    "acknowledgementTemplate",
}

VALID_REPORT_TYPES = ("mini", "caseStudy", "seminar")
VALID_SDGS = [f"SDG {i}" for i in range(1, 18)]


def validate_academic_year(value: Optional[str], required: bool = True) -> Optional[str]:
    """Require explicit consecutive YYYY-YYYY academic year (never inferred)."""
    if value is None or str(value).strip() == "":
        if required:
            raise HTTPException(
                status_code=400,
                detail="Please select an Academic Year (consecutive YYYY-YYYY, e.g. 2026-2027).",
            )
        return None
    clean = str(value).strip()
    m = ACADEMIC_YEAR_REGEX.match(clean)
    if not m:
        raise HTTPException(
            status_code=400,
            detail="Academic Year must be in consecutive YYYY-YYYY format (e.g. 2026-2027).",
        )
    start_y, end_y = int(m.group(1)), int(m.group(2))
    if end_y != start_y + 1 or start_y < 2000 or end_y > 2100:
        raise HTTPException(
            status_code=400,
            detail="Academic Year must use two consecutive years (e.g. 2026-2027).",
        )
    return clean


def validate_roll_number_preserve_zeros(value: Optional[str], required: bool = False) -> str:
    """Validate SRIT roll number while preserving leading zeroes and alphanumeric suffixes."""
    if value is None or str(value).strip() == "":
        if required:
            raise HTTPException(status_code=400, detail="Please enter a valid Roll Number.")
        return ""
    clean = str(value).strip().upper()
    if not ROLL_REGEX.match(clean):
        raise HTTPException(
            status_code=400,
            detail="Invalid Roll Number format. Use letters, digits, '-' or '_' (3-32 chars).",
        )
    return clean


def format_date_ddmmyyyy(value: Optional[str]) -> str:
    """Normalize YYYY-MM-DD or DD-MM-YYYY into DD-MM-YYYY without inventing missing dates."""
    if not value or not str(value).strip():
        return ""
    s = str(value).strip()
    m_iso = DATE_ISO_REGEX.match(s)
    if m_iso:
        y, mo, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        if not (1 <= mo <= 12 and 1 <= d <= 31):
            raise HTTPException(status_code=400, detail="Invalid date value.")
        return f"{d:02d}-{mo:02d}-{y:04d}"
    m_dmy = DATE_DDMMYYYY_REGEX.match(s)
    if m_dmy:
        d, mo, y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        if not (1 <= mo <= 12 and 1 <= d <= 31):
            raise HTTPException(status_code=400, detail="Invalid date value.")
        return f"{d:02d}-{mo:02d}-{y:04d}"
    raise HTTPException(status_code=400, detail="Date must be in DD-MM-YYYY or YYYY-MM-DD format.")


def reject_template_tampering(raw_payload: dict[str, Any]) -> None:
    """Reject any client attempt to supply replacement institutional or department text."""
    for key in FORBIDDEN_CLIENT_TEMPLATE_KEYS:
        if key in raw_payload and raw_payload[key] is not None:
            raise HTTPException(
                status_code=403,
                detail=f"Field '{key}' is managed by the institution template and cannot be modified in a report submission.",
            )
    nested = raw_payload.get("draft")
    if isinstance(nested, dict):
        for key in FORBIDDEN_CLIENT_TEMPLATE_KEYS:
            if key in nested and nested[key] is not None:
                raise HTTPException(
                    status_code=403,
                    detail=f"Field '{key}' is managed by the institution template and cannot be modified.",
                )


def validate_branch_code(
    branch_code: Optional[str],
    template_data: dict[str, Any],
    required: bool,
) -> Optional[str]:
    """Validate branchCode strictly against template mini.branchSelector.options and branches records."""
    if branch_code is None or str(branch_code).strip() == "":
        if required:
            raise HTTPException(
                status_code=400,
                detail="Please select a Branch from the Branch dropdown before continuing.",
            )
        return None
    code = str(branch_code).strip().upper()
    if code == "CUSTOM":
        return "CUSTOM"
    options = template_data.get("mini", {}).get("branchSelector", {}).get("options", [])
    branches = template_data.get("branches", {})
    if code not in options or code not in branches:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported branch code '{code}'. Valid options: {', '.join(options)}, CUSTOM.",
        )
    rec = branches[code]
    if not rec.get("branch") or not rec.get("department") or not rec.get("vision") or not rec.get("mission"):
        raise HTTPException(
            status_code=400,
            detail=f"Branch record '{code}' is incomplete in the template registry.",
        )
    return code


VALID_PDF_STYLES = ("modern", "classic", "original")


def validate_pdf_style(style: Optional[str], default: str = "modern") -> str:
    if style is None:
        return default
    if not isinstance(style, str) or style.strip() not in VALID_PDF_STYLES:
        raise HTTPException(
            status_code=422,
            detail="Choose Modern, SRIT Classic or SRIT Original.",
        )
    return style.strip()


class RegisterRequest(BaseModel):
    email: str
    password: str
    displayName: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str


class StudentProfilePayload(BaseModel):
    name: str = ""
    rollNumber: str = ""
    branchCode: str = ""
    yearOfStudy: str = ""
    semester: str = ""
    section: str = ""
    consentToReuse: bool = False


class CreateDraftRequest(BaseModel):
    reportType: Literal["mini", "caseStudy", "seminar"]
    duplicateFromId: Optional[str] = None
    pdfStyle: Optional[str] = "modern"


class RenderPdfRequest(BaseModel):
    force: bool = False
    freshStart: bool = False
    jobId: Optional[str] = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    action: Literal["generate", "rerender"] = "generate"
    style: Optional[str] = None
    includeAll: bool = True
    includeInlinePages: bool = False


class GenerateDraftRequest(BaseModel):
    length: Literal["concise", "standard", "detailed"] = "standard"
    sectionIds: Optional[list[str]] = None
    notes: str = ""
    instructions: str = ""


class RegenerateSectionRequest(BaseModel):
    sectionId: str
    length: Literal["concise", "standard", "detailed"] = "standard"
    guidance: str = ""


class TemplateDraftUpdate(BaseModel):
    data: dict[str, Any]
    note: str = ""


class TemplatePublishRequest(BaseModel):
    note: str = ""


class TemplateRollbackRequest(BaseModel):
    targetRevision: int


class CourseOfferingPayload(BaseModel):
    branchCode: str
    academicYear: str
    courseCode: str
    courseTitle: str
    courseType: str = "Theory"
    regulation: str = "SRIT R23"
    classLine: str = ""
    semester: str = ""
    section: str = ""
    assessmentLabel: str = "CAA"
    guideName: str = ""
    guideQualifications: str = ""
    guideDesignation: str = ""
    coordinatorName: str = ""
    coordinatorQualifications: str = ""
    coordinatorDesignation: str = ""
    hodName: str = ""
    hodQualifications: str = ""
    hodDesignation: str = ""
    principalName: str = ""
    chairpersonName: str = ""
    secretaryName: str = ""


class NoteRateRequest(BaseModel):
    rating: int = Field(ge=1, le=5, strict=True)


class NoteReportRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=400)


class AssistantChatRequest(BaseModel):
    conversationId: str = Field(default="default", max_length=64)
    message: str = Field(min_length=1, max_length=3000)
    topic: str = Field(default="", max_length=120)
    difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    language: str = Field(default="English", min_length=2, max_length=40, pattern=r"^[^\W\d_][\w ()-]*$")
    examMarks: Optional[int] = Field(default=None, ge=1, le=100, strict=True)
    answerLength: Literal["concise", "standard", "detailed"] = "standard"
    clearVersion: Optional[int] = Field(default=None, ge=0, strict=True)


class NoticePayload(BaseModel):
    id: Optional[str] = None
    title: str = Field(min_length=3, max_length=200)
    category: str = "General"
    body: str = Field(min_length=5, max_length=4000)
    officialSource: str = Field(min_length=2, max_length=200)
    noticeDate: str = Field(min_length=4, max_length=32)
    isActive: bool = True


class PptGenerateRequest(BaseModel):
    deckId: Optional[str] = Field(default=None, min_length=1, max_length=100)
    sourceDraftId: Optional[str] = None
    topic: str = Field(default="", max_length=240)
    courseTitle: str = Field(default="", max_length=200)
    presenterName: str = Field(default="", max_length=160)
    presenterRoll: str = Field(default="", max_length=80)
    department: str = Field(default="", max_length=200)
    slideCount: int = Field(default=8, ge=4, le=20)
    simplicity: Literal["Simple", "Balanced", "Detailed"] = "Balanced"
    tone: Literal["Formal", "Technical", "Simple"] = "Formal"
    notes: str = Field(default="", max_length=12000)
    theme: Optional[Literal["cobalt", "slate", "emerald", "plum", "midnight"]] = None
    references: list[str] = Field(default_factory=list, max_length=12)
    revision: Optional[str] = None
    requestId: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_-]{8,80}$")


class PptUpdateDeckRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=240)
    slideCount: Optional[int] = Field(default=None, ge=4, le=20)
    simplicity: Optional[Literal["Simple", "Balanced", "Detailed"]] = None
    tone: Optional[Literal["Formal", "Technical", "Simple"]] = None
    slides: Optional[list[dict[str, Any]]] = Field(default=None, max_length=20)
    theme: Optional[str] = None
    revision: Optional[str] = None


class PptRegenerateSlideRequest(BaseModel):
    slideIndex: int = Field(ge=0)
    guidance: str = Field(default="", max_length=2000)
    revision: Optional[str] = None
    requestId: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_-]{8,80}$")


class PptPreviewRequest(BaseModel):
    slideIndex: int = Field(default=0, ge=0, le=19)
    deck: Optional[dict[str, Any]] = None


class PptCancelRequest(BaseModel):
    requestId: str = Field(pattern=r"^[A-Za-z0-9_-]{8,80}$")


class PptImageRequest(BaseModel):
    data: str = Field(max_length=3_000_000)
    alt: str = Field(default="Uploaded image", max_length=200)
    caption: str = Field(default="", max_length=180)
    credit: str = Field(default="", max_length=180)
