import os
from pathlib import Path
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from portal.auth import is_author
from portal.db import init_db
from portal.routes_assignments import router as assignments_router
from portal.routes_assistant import router as assistant_router
from portal.routes_notes import router as notes_router
from portal.routes_ppt import router as ppt_router

BASE_DIR = Path(__file__).resolve().parent.parent
TOOLS_STATIC_DIR = BASE_DIR / "static" / "tools"

# Callable injected by main.py to check the live Author owner-switch
_tools_enabled_checker: Optional[Callable[[], bool]] = None


def configure_tools_enabled_checker(fn: Callable[[], bool]) -> None:
    global _tools_enabled_checker
    _tools_enabled_checker = fn


def is_student_tools_enabled() -> bool:
    if os.getenv("ENABLE_STUDENT_TOOLS", "true").strip().lower() in ("0", "false", "no", "off"):
        return False
    if _tools_enabled_checker is not None:
        return bool(_tools_enabled_checker())
    return True


def is_notes_sharing_enabled() -> bool:
    """Owner-only server flag: Notes Sharing stays OFF across restarts unless explicitly enabled."""
    return os.getenv("ENABLE_NOTES_SHARING", "false").strip().lower() in ("1", "true", "yes", "on")


def is_ai_assistant_enabled() -> bool:
    """Owner-only server flag: standalone AI Assistant stays OFF across restarts unless explicitly enabled."""
    return os.getenv("ENABLE_AI_ASSISTANT", "false").strip().lower() in ("1", "true", "yes", "on")


def _require_tools_enabled(request: Request) -> None:
    if is_student_tools_enabled():
        return
    # Author can still inspect/configure tools when globally paused for students
    if is_author(request):
        return
    raise HTTPException(
        status_code=503,
        detail="Student Tools are currently paused by the Author. Attendance Tracker remains available.",
    )


def _require_notes_enabled() -> None:
    if not is_notes_sharing_enabled():
        raise HTTPException(
            status_code=404,
            detail="Notes Sharing is currently disabled.",
            headers={"Cache-Control": "no-store"},
        )


def _require_assistant_enabled() -> None:
    if not is_ai_assistant_enabled():
        raise HTTPException(
            status_code=404,
            detail="AI Assistant is currently disabled.",
            headers={"Cache-Control": "no-store"},
        )


def build_portal_router() -> APIRouter:
    """Build the isolated Student Portal router (lazy DB init only when mounted/used)."""
    init_db()
    root = APIRouter(dependencies=[Depends(_require_tools_enabled)])
    root.include_router(assignments_router)
    root.include_router(notes_router, dependencies=[Depends(_require_notes_enabled)])
    root.include_router(assistant_router, dependencies=[Depends(_require_assistant_enabled)])
    root.include_router(ppt_router)
    from portal.account_security import router as account_security_router

    root.include_router(account_security_router)

    @root.get("/api/tools/admin/reliability")
    def reliability_metrics(request: Request):
        from fastapi.responses import JSONResponse
        from portal.auth import require_author
        from portal.reliability import metrics, _gates

        require_author(request)
        result = metrics.snapshot()
        result["providers"] = {
            name: {"active": gate.active, "limit": gate.limit, "circuit": gate.breaker.state()}
            for name, gate in list(_gates.items())
        }
        import sys

        main = sys.modules.get("main")
        if main is not None and hasattr(main, "get_memory_rss_mb"):
            result["memoryRssMb"] = main.get_memory_rss_mb()
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @root.get("/tools/assignments")
    def serve_assignments_page():
        return FileResponse(TOOLS_STATIC_DIR / "assignments.html", headers={"Cache-Control": "no-cache"})

    @root.get("/tools/notes", dependencies=[Depends(_require_notes_enabled)])
    def serve_notes_page():
        return FileResponse(TOOLS_STATIC_DIR / "notes.html", headers={"Cache-Control": "no-cache"})

    @root.get("/tools/assistant", dependencies=[Depends(_require_assistant_enabled)])
    def serve_assistant_page():
        return FileResponse(TOOLS_STATIC_DIR / "assistant.html", headers={"Cache-Control": "no-cache"})

    @root.get("/tools/ppt")
    def serve_ppt_page():
        return FileResponse(TOOLS_STATIC_DIR / "ppt.html", headers={"Cache-Control": "no-cache"})

    @root.get("/static/tools/{filename}")
    def serve_tools_asset(filename: str):
        safe = Path(filename).name
        if safe != filename or not safe.endswith((".css", ".js")):
            raise HTTPException(status_code=404, detail="Not found.")
        if safe == "notes.js" and not is_notes_sharing_enabled():
            raise HTTPException(status_code=404, detail="Not found.", headers={"Cache-Control": "no-store"})
        if safe == "assistant.js" and not is_ai_assistant_enabled():
            raise HTTPException(status_code=404, detail="Not found.", headers={"Cache-Control": "no-store"})
        target = TOOLS_STATIC_DIR / safe
        if not target.exists():
            raise HTTPException(status_code=404, detail="Not found.")
        media = "text/css; charset=utf-8" if safe.endswith(".css") else "application/javascript; charset=utf-8"
        return FileResponse(target, media_type=media, headers={"Cache-Control": "no-cache"})

    @root.get("/static/tools/assets/{filename}")
    def serve_tools_image_asset(filename: str):
        safe = Path(filename).name
        ext = Path(safe).suffix.lower()
        media_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }
        if safe != filename or ext not in media_map:
            raise HTTPException(status_code=404, detail="Not found.")
        target = TOOLS_STATIC_DIR / "assets" / safe
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="Not found.")
        return FileResponse(target, media_type=media_map[ext], headers={"Cache-Control": "public, max-age=86400"})

    @root.get("/static/tools/covers/{kind}/{style}.png")
    def serve_tools_cover_thumbnail(kind: str, style: str):
        if kind not in ("mini", "caseStudy", "seminar") or style not in ("modern", "classic", "original"):
            raise HTTPException(status_code=404, detail="Unknown cover thumbnail.")
        target = TOOLS_STATIC_DIR / "covers" / f"{kind}-{style}.png"
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="Cover thumbnail not found.")
        return FileResponse(target, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    return root
