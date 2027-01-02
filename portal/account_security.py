"""Bounded authentication throttling and one-time account recovery codes."""

import hashlib
import hmac
import secrets
import threading
import time
from collections import OrderedDict, deque

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from portal import auth
from portal.db import db_session

router = APIRouter(prefix="/api/tools/auth", tags=["accounts"])
_lock = threading.Lock()
_attempts: OrderedDict[str, deque] = OrderedDict()
WINDOW = 15 * 60


def _key(scope: str, value: str) -> str:
    return scope + ":" + hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()


def check_limit(scope: str, value: str, limit: int, *, record: bool = False) -> None:
    now = time.monotonic()
    key = _key(scope, value)
    with _lock:
        q = _attempts.get(key)
        if q is None:
            q = deque()
            _attempts[key] = q
        _attempts.move_to_end(key)
        while q and now - q[0] >= WINDOW:
            q.popleft()
        if len(q) >= limit:
            wait = max(1, int(WINDOW - (now - q[0])) + 1)
            from portal.reliability import FailureKind, ReliabilityError

            err = ReliabilityError(
                FailureKind.RETRYABLE, "AUTH_RATE_LIMIT",
                "Too many account attempts.",
                f"Wait {max(1, (wait + 59) // 60)} minute(s) and try again.", 429,
            )
            err.headers = {"Retry-After": str(wait)}
            raise err
        if record:
            q.append(now)
        while len(_attempts) > 10000:
            _attempts.popitem(last=False)


def record_failure(scope: str, value: str) -> None:
    with _lock:
        key = _key(scope, value)
        q = _attempts.setdefault(key, deque())
        q.append(time.monotonic())
        _attempts.move_to_end(key)
        while len(_attempts) > 10000:
            _attempts.popitem(last=False)


def reset_failures(scope: str, value: str) -> None:
    with _lock:
        _attempts.pop(_key(scope, value), None)


def validate_credentials(email: str, password: str) -> None:
    if len(email) > 254:
        raise HTTPException(400, "Email address is too long.")
    if len(password) > 1024:
        raise HTTPException(400, "Password must be at most 1024 characters.")


def _code_hash(code: str) -> str:
    normalized = re_normalize(code)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def re_normalize(code: str) -> str:
    return "".join(c for c in code.upper() if c.isalnum())


def _new_code() -> str:
    raw = secrets.token_hex(16).upper()
    return "-".join(raw[i:i + 8] for i in range(0, len(raw), 8))


class RecoveryCodeRequest(BaseModel):
    password: str = Field(min_length=1, max_length=1024)


class RecoverRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    recoveryCode: str = Field(min_length=8, max_length=128)
    newPassword: str = Field(min_length=8, max_length=1024)


class ChangePasswordRequest(BaseModel):
    currentPassword: str = Field(min_length=1, max_length=1024)
    newPassword: str = Field(min_length=8, max_length=1024)


def _signed_in(request: Request):
    actor = auth.resolve_actor(request, create_guest=False)
    if not actor.is_authenticated_user or not actor.user_id:
        raise HTTPException(401, "Sign in to manage your account.")
    return actor


def _check_current(actor, password: str) -> str:
    check_limit("login", actor.email or "", 10)
    with db_session() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id=?", (actor.user_id,)).fetchone()
    if not row or not auth.verify_password(password, row["password_hash"]):
        record_failure("login", actor.email or "")
        raise HTTPException(401, "Current password is incorrect.")
    return row["password_hash"]


@router.post("/recovery-code")
def create_recovery_code(req: RecoveryCodeRequest, request: Request):
    actor = _signed_in(request)
    previous = _check_current(actor, req.password)
    code = _new_code()
    now = int(time.time())
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT password_hash FROM users WHERE id=?", (actor.user_id,)).fetchone()
        if not row or row["password_hash"] != previous:
            raise HTTPException(409, "Your account changed. Sign in again.")
        conn.execute(
            """INSERT INTO student_account_recovery(user_id, code_hash, session_version, updated_at)
               VALUES(?,?,0,?)
               ON CONFLICT(user_id) DO UPDATE SET code_hash=excluded.code_hash, updated_at=excluded.updated_at""",
            (actor.user_id, _code_hash(code), now),
        )
    return JSONResponse({"ok": True, "recoveryCode": code}, headers={"Cache-Control": "no-store"})


@router.post("/recover")
def recover_account(req: RecoverRequest):
    email = req.email.strip().lower()
    check_limit("recover", email, 5, record=True)
    new_hash = auth.hash_password(req.newPassword)
    next_code = _new_code()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            """SELECT u.id, r.code_hash FROM users u
               JOIN student_account_recovery r ON r.user_id=u.id WHERE u.email=?""",
            (email,),
        ).fetchone()
        if not row or not row["code_hash"] or not hmac.compare_digest(row["code_hash"], _code_hash(req.recoveryCode)):
            raise HTTPException(401, "Email or recovery code is incorrect.")
        conn.execute("UPDATE users SET password_hash=? WHERE id=?", (new_hash, row["id"]))
        conn.execute(
            """UPDATE student_account_recovery SET code_hash=?, session_version=session_version+1, updated_at=?
               WHERE user_id=?""",
            (_code_hash(next_code), int(time.time()), row["id"]),
        )
    reset_failures("login", email)
    reset_failures("recover", email)
    response = JSONResponse(
        {"ok": True, "recoveryCode": next_code, "message": "Password changed. Sign in with your new password."},
        headers={"Cache-Control": "no-store"},
    )
    return response


@router.post("/change-password")
def change_password(req: ChangePasswordRequest, request: Request):
    actor = _signed_in(request)
    previous = _check_current(actor, req.currentPassword)
    new_hash = auth.hash_password(req.newPassword)
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        changed = conn.execute(
            "UPDATE users SET password_hash=? WHERE id=? AND password_hash=?",
            (new_hash, actor.user_id, previous),
        ).rowcount
        if changed != 1:
            raise HTTPException(409, "Your account changed. Sign in again.")
        conn.execute(
            """INSERT INTO student_account_recovery(user_id, code_hash, session_version, updated_at)
               VALUES(?,'',1,?)
               ON CONFLICT(user_id) DO UPDATE SET session_version=session_version+1, updated_at=excluded.updated_at""",
            (actor.user_id, int(time.time())),
        )
    response = JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})
    auth.set_user_cookie(response, request, actor.user_id)
    return response


def _guest_owner(request: Request):
    guest = auth._verify_token(request.cookies.get(auth.GUEST_COOKIE_NAME), "gst")
    return f"guest:{guest}" if guest else None


@router.get("/guest-work")
def guest_work(request: Request):
    _signed_in(request)
    guest = _guest_owner(request)
    counts = {"reports": 0, "presentations": 0, "notes": 0, "messages": 0, "profile": 0}
    if guest:
        with db_session() as conn:
            for name, table, column in (
                ("reports", "assignment_drafts", "owner_id"),
                ("presentations", "ppt_decks", "owner_id"),
                ("notes", "shared_notes", "uploader_owner_id"),
                ("messages", "assistant_messages", "owner_id"),
                ("profile", "student_profiles", "owner_id"),
            ):
                counts[name] = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column}=?", (guest,)).fetchone()[0]
    return JSONResponse({"counts": counts}, headers={"Cache-Control": "no-store"})


def _carry_approvals(conn, guest, target):
    """Rebind approvals sealed for the guest to the account that takes over the drafts."""
    import json

    from portal.pdf_engine import publication

    for draft_id, raw in conn.execute(
            "SELECT id, draft_json FROM assignment_drafts WHERE owner_id=?", (guest,)).fetchall():
        try:
            body = json.loads(raw)
        except (TypeError, ValueError):
            continue
        plan = body.get("reportPlan") if isinstance(body, dict) else None
        if isinstance(plan, dict) and publication.sealed(plan, guest, draft_id):
            publication.seal(plan, None, target, draft_id)
            conn.execute("UPDATE assignment_drafts SET draft_json=? WHERE id=?",
                         (json.dumps(body, ensure_ascii=False), draft_id))


@router.post("/guest-work")
def transfer_guest_work(request: Request):
    actor = _signed_in(request)
    guest = _guest_owner(request)
    if not guest:
        raise HTTPException(404, "No guest work is available in this browser.")
    from portal.routes_assignments import _direct_renders, _render_jobs
    from portal.reliability import operations

    if any(key[0] == guest and not entry["task"].done() for key, entry in list(_direct_renders.items())):
        raise HTTPException(409, "A guest report is still generating. Wait for it to finish before transferring your work.")
    if any(j.get("ownerId") == guest and j.get("status") == "running" for j in list(_render_jobs.values())):
        raise HTTPException(409, "A guest report is still generating. Wait for it to finish before transferring your work.")
    with operations._lock:
        if any(guest in key for key in operations._active):
            raise HTTPException(409, "Guest work is still being processed. Wait for it to finish and try again.")
    target = actor.owner_id
    retained_profile = False
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ppt_operation_leases'").fetchone():
            active = conn.execute(
                "SELECT 1 FROM ppt_operation_leases WHERE owner_id=? AND expires_at>?",
                (guest, time.time()),
            ).fetchone()
            if active:
                raise HTTPException(409, "A guest presentation is still being processed. Wait for it to finish before transferring your work.")
        _carry_approvals(conn, guest, target)
        for table, column in (
            ("assignment_drafts", "owner_id"),
            ("assignment_files", "owner_id"),
            ("ppt_decks", "owner_id"),
            ("shared_notes", "uploader_owner_id"),
            ("note_reports", "reporter_owner_id"),
            ("assistant_messages", "owner_id"),
        ):
            conn.execute(f"UPDATE {table} SET {column}=? WHERE {column}=?", (target, guest))
        existing = conn.execute("SELECT 1 FROM student_profiles WHERE owner_id=?", (target,)).fetchone()
        if not existing:
            conn.execute("UPDATE student_profiles SET owner_id=? WHERE owner_id=?", (target, guest))
        else:
            retained_profile = conn.execute(
                "SELECT 1 FROM student_profiles WHERE owner_id=?", (guest,)
            ).fetchone() is not None
        conn.execute("DELETE FROM tool_checkpoints WHERE owner_id=?", (guest,))
        conn.execute(
            """INSERT INTO assistant_clear_versions(owner_id, conversation_id, version)
               SELECT ?, conversation_id, 1 FROM assistant_messages WHERE owner_id=? GROUP BY conversation_id
               ON CONFLICT(owner_id, conversation_id) DO UPDATE SET version=version+1""",
            (target, target),
        )
    response = JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})
    if not retained_profile:
        auth.clear_guest_cookie(response, request)
    return response
