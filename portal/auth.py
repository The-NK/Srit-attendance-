import base64
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
import uuid
from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException, Request, Response

from portal.db import db_session

USER_COOKIE_NAME = "srit_student_session"
GUEST_COOKIE_NAME = "srit_guest_session"
SESSION_TTL = 30 * 86400
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

# Fallback ephemeral per-process secret if PORTAL_SESSION_SECRET / ADMIN_SECRET are unset
_EPHEMERAL_SECRET = secrets.token_hex(32)


def _signing_secret() -> bytes:
    raw = (
        os.getenv("PORTAL_SESSION_SECRET", "").strip()
        or os.getenv("ADMIN_SECRET", "").strip()
        or _EPHEMERAL_SECRET
    )
    return hmac.new(raw.encode("utf-8"), b"srit-portal-identity-v1", hashlib.sha256).digest()


def _sign_token(kind: str, subject_id: str, ttl: int = SESSION_TTL) -> str:
    exp = int(time.time()) + ttl
    nonce = secrets.token_hex(8)
    payload = f"{kind}.{subject_id}.{exp}.{nonce}"
    sig = hmac.new(_signing_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def _verify_token(token: Optional[str], expected_kind: str) -> Optional[str]:
    if not token:
        return None
    parts = token.split(".")
    if len(parts) == 5:
        kind, subject_id, exp_str, nonce, sig = parts
        version = 0
    elif len(parts) == 6 and expected_kind == "usr":
        kind, subject_id, exp_str, nonce, version_str, sig = parts
        try:
            version = int(version_str)
        except ValueError:
            return None
    else:
        return None
    kind = parts[0]
    if kind != expected_kind:
        return None
    try:
        exp = int(exp_str)
    except ValueError:
        return None
    if exp < int(time.time()):
        return None
    payload = ".".join(parts[:-1])
    expected_sig = hmac.new(_signing_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig.encode("ascii"), sig.encode("utf-8")):
        return None
    if expected_kind == "usr" and version != _user_session_version(subject_id):
        return None
    return subject_id


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode('ascii')}${base64.b64encode(dk).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_b64, dk_b64 = stored_hash.split("$", 2)
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(expected, actual)
    except Exception:
        return False


def _is_https(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return proto == "https" or request.url.scheme == "https"


def is_author(request: Request) -> bool:
    """Delegate Author check to main.py's existing Author session verifier without circular import issues."""
    secret = os.getenv("ADMIN_SECRET", "").strip()
    if not secret:
        return False
    header_key = (request.headers.get("x-admin-key") or "").strip()
    if header_key and hmac.compare_digest(header_key.encode("utf-8"), secret.encode("utf-8")):
        return True
    token = request.cookies.get("srit_author_session")
    if not token:
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    exp_str, nonce, provided_sig = parts
    try:
        if int(exp_str) < int(time.time()):
            return False
    except ValueError:
        return False
    key = hmac.new(secret.encode("utf-8"), b"srit-author-cookie-v1", hashlib.sha256).digest()
    expected_sig = hmac.new(key, f"{exp_str}.{nonce}".encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected_sig.encode("ascii"), provided_sig.encode("utf-8"))


def require_author(request: Request) -> None:
    if not is_author(request):
        raise HTTPException(status_code=401, detail="Author authentication required.")


@dataclass
class PortalActor:
    owner_id: str
    is_authenticated_user: bool
    is_author: bool
    user_id: Optional[str] = None
    email: Optional[str] = None
    display_name: Optional[str] = None
    new_guest_cookie: Optional[str] = None


def _session_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def resolve_actor(request: Request, create_guest: bool = True) -> PortalActor:
    actor = _resolve_actor(request, create_guest)
    from portal.reliability import trace

    current = trace.get()
    if current is not None:
        current.actor = actor
    return actor


def _expired_session(request: Request) -> None:
    request.state.student_session_expired = True
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path not in (
        "/api/tools/auth/login", "/api/tools/auth/register", "/api/tools/auth/logout",
    ):
        from portal.reliability import FailureKind, ReliabilityError

        raise ReliabilityError(
            FailureKind.UNAUTHORIZED, "SESSION_EXPIRED",
            "Your student session has ended.",
            "Sign in again to continue with your saved work.", 401,
        )


def revoke_user_session(request: Request) -> None:
    token = request.cookies.get(USER_COOKIE_NAME)
    if not token or not _verify_token(token, "usr"):
        return
    expires = int(token.split(".")[2])
    with db_session() as conn:
        conn.execute("DELETE FROM revoked_student_sessions WHERE expires_at < ?", (int(time.time()),))
        conn.execute(
            "INSERT OR IGNORE INTO revoked_student_sessions(token_hash, expires_at) VALUES(?,?)",
            (_session_hash(token), expires),
        )


def _resolve_actor(request: Request, create_guest: bool = True) -> PortalActor:
    """Resolve verified identity (signed-in user, Author, or isolated signed guest session).
    Roll numbers NEVER authenticate anyone."""
    author = is_author(request)

    token = request.cookies.get(USER_COOKIE_NAME)
    user_id = _verify_token(token, "usr")
    if user_id and token:
        with db_session() as conn:
            revoked = conn.execute(
                "SELECT 1 FROM revoked_student_sessions WHERE token_hash=?", (_session_hash(token),)
            ).fetchone()
        if revoked:
            user_id = None
    if token and not user_id:
        _expired_session(request)
    if user_id:
        with db_session() as conn:
            row = conn.execute(
                "SELECT id, email, display_name FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        if row:
            return PortalActor(
                owner_id=f"user:{row['id']}",
                is_authenticated_user=True,
                is_author=author,
                user_id=row["id"],
                email=row["email"],
                display_name=row["display_name"],
            )

    if user_id:
        _expired_session(request)

    guest_id = _verify_token(request.cookies.get(GUEST_COOKIE_NAME), "gst")
    if guest_id:
        return PortalActor(
            owner_id=f"guest:{guest_id}",
            is_authenticated_user=False,
            is_author=author,
        )

    if not create_guest:
        return PortalActor(
            owner_id="guest:anonymous",
            is_authenticated_user=False,
            is_author=author,
        )

    new_id = uuid.uuid4().hex
    return PortalActor(
        owner_id=f"guest:{new_id}",
        is_authenticated_user=False,
        is_author=author,
        new_guest_cookie=_sign_token("gst", new_id),
    )


def attach_guest_cookie_if_needed(response: Response, request: Request, actor: PortalActor) -> None:
    if actor.new_guest_cookie:
        response.set_cookie(
            key=GUEST_COOKIE_NAME,
            value=actor.new_guest_cookie,
            max_age=SESSION_TTL,
            httponly=True,
            samesite="lax",
            secure=_is_https(request),
            path="/",
        )


def _user_session_version(user_id: str) -> int:
    with db_session() as conn:
        row = conn.execute("SELECT session_version FROM student_account_recovery WHERE user_id=?", (user_id,)).fetchone()
    return int(row["session_version"]) if row else 0


def set_user_cookie(response: Response, request: Request, user_id: str) -> None:
    token = _sign_token("usr", user_id)
    version = _user_session_version(user_id)
    if version:
        payload = token.rsplit(".", 1)[0] + f".{version}"
        sig = hmac.new(_signing_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        token = f"{payload}.{sig}"
    response.set_cookie(
        key=USER_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL,
        httponly=True,
        samesite="lax",
        secure=_is_https(request),
        path="/",
    )


def clear_user_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(key=USER_COOKIE_NAME, path="/", samesite="lax", secure=_is_https(request))


def clear_guest_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(key=GUEST_COOKIE_NAME, path="/", samesite="lax", secure=_is_https(request))


def register_user(email: str, password: str, display_name: str) -> dict:
    from portal.account_security import validate_credentials

    validate_credentials(email, password)
    clean_email = email.strip().lower()
    if not EMAIL_RE.match(clean_email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    clean_name = display_name.strip()[:80] or clean_email.split("@")[0]

    uid = uuid.uuid4().hex
    pw_hash = hash_password(password)
    now = int(time.time())
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        try:
            conn.execute(
                "INSERT INTO users (id, email, display_name, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (uid, clean_email, clean_name, pw_hash, now),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="An account with this email already exists.") from None
    return {"id": uid, "email": clean_email, "displayName": clean_name}


def authenticate_user(email: str, password: str) -> dict:
    from portal.account_security import check_limit, record_failure, reset_failures, validate_credentials

    validate_credentials(email, password)
    clean_email = email.strip().lower()
    check_limit("login", clean_email, 10)
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, email, display_name, password_hash FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        record_failure("login", clean_email)
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    reset_failures("login", clean_email)
    return {"id": row["id"], "email": row["email"], "displayName": row["display_name"]}
