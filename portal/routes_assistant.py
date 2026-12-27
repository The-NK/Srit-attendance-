import asyncio
import json
import re
import sqlite3
import time
import uuid
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from portal.ai_provider import (
    AIProviderError, answer_academic_question, get_ai_provider_status, is_college_specific_question,
)
from portal.assistant_support import MAX_REPLY_CHARS, private_payload
from portal.auth import attach_guest_cookie_if_needed, require_author, resolve_actor
from portal.db import db_session
from portal.models import AssistantChatRequest, NoticePayload
from portal.reliability import FailureKind, ReliabilityError

router = APIRouter(prefix="/api/tools/assistant", tags=["ai-assistant"])

_STOP_WORDS = {
    "the", "and", "for", "what", "when", "does", "srit", "college", "about", "please", "tell",
    "how", "why", "who", "are", "can", "you", "with", "this", "that", "from", "explain",
    "give", "show", "write", "describe", "define", "using", "use", "into", "is", "are",
    "was", "were", "will", "would", "could", "should", "have", "has", "your", "our",
    "example", "examples", "steps", "answer", "question", "help", "need", "want", "know",
}


def _conversation(value: str) -> str:
    clean = (value or "").strip()
    if len(clean) > 64:
        raise HTTPException(status_code=400, detail="Conversation identifier is too long.")
    if any(ord(c) < 32 or ord(c) == 127 for c in clean):
        raise HTTPException(status_code=400, detail="Invalid conversation identifier.")
    return clean or "default"


def _version(conn: sqlite3.Connection, owner: str, conversation: str) -> int:
    row = conn.execute(
        "SELECT version FROM assistant_clear_versions WHERE owner_id=? AND conversation_id=?",
        (owner, conversation),
    ).fetchone()
    return int(row["version"]) if row else 0


def _cleared_error() -> ReliabilityError:
    return ReliabilityError(
        FailureKind.RECOVERABLE, "ASSISTANT_HISTORY_CLEARED",
        "This conversation was cleared while the answer was being generated.",
        "Send your question again if you still want an answer.", 409,
    )


def _search_official_notices(query: str) -> list[dict[str, Any]]:
    words = [
        w for w in re.findall(r"[a-zA-Z0-9]{3,}", query.lower())
        if w not in _STOP_WORDS
    ]
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM srit_notices WHERE is_active = 1 ORDER BY notice_date DESC, updated_at DESC"
        ).fetchall()

    if not words:
        return []

    college = is_college_specific_question(query)
    scored: list[tuple[int, dict[str, Any]]] = []
    for r in rows:
        haystack = f"{r['title']} {r['category']} {r['body']}".lower()
        tokens = set(re.findall(r"[a-zA-Z0-9]+", haystack))
        hits = 0
        for word in set(words):
            if word in tokens:
                hits += 1
            elif college and len(word) >= 4 and any(t.startswith(word) for t in tokens):
                hits += 1
        if hits > 0:
            scored.append(
                (
                    hits,
                    {
                        "id": r["id"],
                        "title": r["title"],
                        "category": r["category"],
                        "body": r["body"],
                        "officialSource": r["official_source"],
                        "noticeDate": r["notice_date"],
                    },
                )
            )
    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:5]]


def _decode_saved(row) -> dict[str, Any]:
    try:
        stored = json.loads(row["sources_json"] or "[]")
    except (ValueError, TypeError, RecursionError):
        stored = []
    if not isinstance(stored, list):
        stored = []
    sources = []
    meta: dict[str, Any] = {}
    for item in stored:
        if not isinstance(item, dict):
            continue
        if item.get("_assistantMeta") is True:
            meta = item
        else:
            sources.append(item)
    result = {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "sources": sources,
        "createdAt": row["created_at"],
    }
    if row["role"] == "assistant":
        content_type = meta.get("contentType")
        if content_type not in ("ai_generated", "official_notice", "unconfirmed"):
            content = row["content"] or ""
            if content.startswith("Based on the maintained official SRIT notices currently on file:"):
                content_type = "official_notice"
            elif content.startswith("I cannot confirm this SRIT-specific detail"):
                content_type = "unconfirmed"
            else:
                content_type = "saved_response"
        result["contentType"] = content_type
        result["verifiedCalculations"] = meta.get("verifiedCalculations", []) if isinstance(
            meta.get("verifiedCalculations", []), list
        ) else []
        if isinstance(meta.get("preferences"), dict):
            result["preferences"] = meta["preferences"]
    return result


@router.get("/history")
def get_assistant_history(
    request: Request,
    conversationId: str = Query(default="default"),
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=60, ge=1, le=100),
):
    actor = resolve_actor(request, create_guest=True)
    conv_id = _conversation(conversationId)
    sql = """
        SELECT id, role, content, sources_json, created_at
        FROM assistant_messages
        WHERE owner_id = ? AND conversation_id = ?
    """
    params: list[Any] = [actor.owner_id, conv_id]
    if before is not None:
        sql += " AND id < ?"
        params.append(before)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit + 1)
    with db_session() as conn:
        conn.execute("BEGIN")
        rows = conn.execute(sql, params).fetchall()
        version = _version(conn, actor.owner_id, conv_id)
    has_more = len(rows) > limit
    rows = list(reversed(rows[:limit]))
    resp = JSONResponse(
        content={
            "conversationId": conversationId,
            "ai": get_ai_provider_status(),
            "messages": [_decode_saved(r) for r in rows],
            "hasMore": has_more,
            "nextBefore": rows[0]["id"] if has_more and rows else None,
            "clearVersion": version,
        },
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


async def _answer_until_disconnect(request: Request, **kwargs):
    task = asyncio.create_task(answer_academic_question(**kwargs))
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=0.5)
            if task in done:
                return task.result()
            if await request.is_disconnected():
                raise ReliabilityError(
                    FailureKind.RETRYABLE, "ASSISTANT_CANCELLED",
                    "The request was cancelled.", "Send your question again to retry.", 499,
                )
    finally:
        if not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass


@router.post("/chat")
async def post_assistant_chat(req: AssistantChatRequest, request: Request):
    actor = resolve_actor(request, create_guest=True)
    conv_id = _conversation(req.conversationId)
    user_msg = req.message.strip()
    if not user_msg:
        raise HTTPException(status_code=400, detail="Enter a question before sending.")
    try:
        user_msg.encode("utf-8")
        req.topic.encode("utf-8")
    except UnicodeEncodeError:
        raise HTTPException(status_code=400, detail="The question contains invalid text.") from None
    if any(ord(c) < 32 and c not in "\n\r\t" for c in user_msg + req.topic):
        raise HTTPException(status_code=400, detail="The question contains unsupported characters.")

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT OR IGNORE INTO assistant_clear_versions(owner_id, conversation_id, version) VALUES (?, ?, 0)",
            (actor.owner_id, conv_id),
        )
        version = _version(conn, actor.owner_id, conv_id)
        if req.clearVersion is not None and req.clearVersion != version:
            raise _cleared_error()
        hist_rows = conn.execute(
            """
            SELECT role, content FROM assistant_messages
            WHERE owner_id = ? AND conversation_id = ?
            ORDER BY id DESC LIMIT 10
            """,
            (actor.owner_id, conv_id),
        ).fetchall()
        profile = conn.execute(
            "SELECT name, roll_number FROM student_profiles WHERE owner_id=?", (actor.owner_id,)
        ).fetchone()

    identifiers = [
        v.strip() for v in (
            actor.email, actor.display_name,
            profile["name"] if profile else None,
            profile["roll_number"] if profile else None,
        ) if isinstance(v, str) and len(v.strip()) >= 3
    ]
    identifiers.sort(key=len, reverse=True)
    history = [{"role": r["role"], "content": r["content"]} for r in reversed(hist_rows)]

    safe = private_payload(
        {"message": user_msg, "history": history, "topic": req.topic.strip()},
        identifiers,
    )
    matching_notices = _search_official_notices(safe["message"])
    # General study questions do not need unrelated institutional notices.
    # Keep matching notices for the existing offline notice fallback.
    ai_configured = get_ai_provider_status()["configured"]
    if ai_configured and not is_college_specific_question(safe["message"]):
        query = safe["message"].lower()
        matching_notices = [
            n for n in matching_notices
            if n["title"].lower() in query
            or re.search(r"\b(notice|notices|circular|announcement|official)\b", query)
        ]

    try:
        ans = await _answer_until_disconnect(
            request,
            message=safe["message"],
            history=safe["history"],
            matching_notices=matching_notices,
            topic=safe["topic"],
            difficulty=req.difficulty,
            language=req.language,
            exam_marks=req.examMarks,
            answer_length=req.answerLength,
        )
    except AIProviderError as e:
        from portal.reliability import unsafe_detail

        message = e.message
        if unsafe_detail(message):
            message = "The AI Assistant could not complete this answer. Please retry."
        raise HTTPException(status_code=e.status_code, detail={"message": message, "code": e.code})

    if (
        not isinstance(ans, dict)
        or not isinstance(ans.get("reply"), str)
        or not ans["reply"].strip()
        or len(ans["reply"]) > MAX_REPLY_CHARS + 10000
        or not isinstance(ans.get("sources", []), list)
    ):
        raise ReliabilityError(
            FailureKind.RETRYABLE, "AI_INVALID_SCHEMA",
            "The AI Assistant returned an unreadable answer.",
            "Retry your question. Your previous conversation is preserved.", 502,
        )

    sources = [s for s in ans.get("sources", []) if isinstance(s, dict) and not s.get("_assistantMeta")]
    ai_used = bool(ans.get("aiUsed"))
    content_type = ans.get("contentType")
    if ai_used:
        content_type = "ai_generated"
    elif content_type not in ("official_notice", "unconfirmed"):
        content_type = "official_notice" if sources else "unconfirmed"
    verified = ans.get("verifiedCalculations") or []
    preferences = {
        "topic": req.topic.strip(),
        "difficulty": req.difficulty,
        "language": req.language,
        "examMarks": req.examMarks,
        "answerLength": req.answerLength,
    }
    stored_sources = sources + [{
        "_assistantMeta": True,
        "contentType": content_type,
        "verifiedCalculations": verified,
        "preferences": preferences,
    }]

    if await request.is_disconnected():
        raise ReliabilityError(
            FailureKind.RETRYABLE, "ASSISTANT_CANCELLED",
            "The request was cancelled.", "Send your question again to retry.", 499,
        )

    now = int(time.time())
    try:
        with db_session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if _version(conn, actor.owner_id, conv_id) != version:
                raise _cleared_error()
            user_cursor = conn.execute(
                """
                INSERT INTO assistant_messages (owner_id, conversation_id, role, content, sources_json, created_at)
                VALUES (?, ?, 'user', ?, '[]', ?)
                """,
                (actor.owner_id, conv_id, user_msg, now),
            )
            answer_cursor = conn.execute(
                """
                INSERT INTO assistant_messages (owner_id, conversation_id, role, content, sources_json, created_at)
                VALUES (?, ?, 'assistant', ?, ?, ?)
                """,
                (actor.owner_id, conv_id, ans["reply"], json.dumps(stored_sources, ensure_ascii=False), now),
            )
            user_id = user_cursor.lastrowid
            answer_id = answer_cursor.lastrowid
    except sqlite3.Error as exc:
        raise ReliabilityError(
            FailureKind.RETRYABLE, "ASSISTANT_SAVE_FAILED",
            "The answer could not be saved to your private history.",
            "Retry your question. Your previous conversation is preserved.", 503,
        ) from exc

    resp = JSONResponse(
        content={
            "ok": True,
            "reply": ans["reply"],
            "sources": sources,
            "aiUsed": ai_used,
            "contentType": content_type,
            "verifiedCalculations": verified,
            "preferences": preferences,
            "clearVersion": version,
            "userMessageId": user_id,
            "assistantMessageId": answer_id,
        },
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.delete("/history")
def clear_assistant_history(request: Request, conversationId: str = Query(default="default")):
    actor = resolve_actor(request, create_guest=False)
    if not actor.owner_id or actor.owner_id == "guest:anonymous":
        raise HTTPException(status_code=401, detail="Open your own conversation before clearing its history.")
    conv_id = _conversation(conversationId)
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """INSERT INTO assistant_clear_versions(owner_id, conversation_id, version) VALUES (?, ?, 1)
               ON CONFLICT(owner_id, conversation_id) DO UPDATE SET version=assistant_clear_versions.version+1""",
            (actor.owner_id, conv_id),
        )
        conn.execute(
            "DELETE FROM assistant_messages WHERE owner_id = ? AND conversation_id = ?",
            (actor.owner_id, conv_id),
        )
        version = _version(conn, actor.owner_id, conv_id)
    return JSONResponse(content={"ok": True, "clearVersion": version}, headers={"Cache-Control": "no-store"})


@router.get("/notices")
def list_official_notices():
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM srit_notices WHERE is_active = 1 ORDER BY notice_date DESC, updated_at DESC"
        ).fetchall()
    return {
        "notices": [
            {
                "id": r["id"],
                "title": r["title"],
                "category": r["category"],
                "body": r["body"],
                "officialSource": r["official_source"],
                "noticeDate": r["notice_date"],
                "type": "official_notice",
            }
            for r in rows
        ]
    }


@router.post("/admin/notices")
def admin_upsert_notice(req: NoticePayload, request: Request):
    require_author(request)
    nid = (req.id or "").strip() or f"notice_{uuid.uuid4().hex[:10]}"
    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO srit_notices (id, title, category, body, official_source, notice_date, is_active, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title, category=excluded.category, body=excluded.body,
                official_source=excluded.official_source, notice_date=excluded.notice_date,
                is_active=excluded.is_active, updated_at=excluded.updated_at
            """,
            (
                nid, req.title.strip(), req.category.strip(), req.body.strip(),
                req.officialSource.strip(), req.noticeDate.strip(), int(req.isActive), now,
            ),
        )
    return {"ok": True, "id": nid}


@router.delete("/admin/notices/{notice_id}")
def admin_delete_notice(notice_id: str, request: Request):
    require_author(request)
    with db_session() as conn:
        conn.execute("UPDATE srit_notices SET is_active = 0 WHERE id = ?", (notice_id,))
    return {"ok": True}
