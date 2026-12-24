import json
import re
import time
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from portal.ai_provider import AIProviderError, answer_academic_question, get_ai_provider_status
from portal.auth import attach_guest_cookie_if_needed, require_author, resolve_actor
from portal.db import db_session
from portal.models import AssistantChatRequest, NoticePayload

router = APIRouter(prefix="/api/tools/assistant", tags=["ai-assistant"])


def _search_official_notices(query: str) -> list[dict[str, Any]]:
    words = [w for w in re.findall(r"[a-zA-Z0-9]{3,}", query.lower()) if w not in {"the", "and", "for", "what", "when", "does", "srit", "college", "about", "please", "tell"}]
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM srit_notices WHERE is_active = 1 ORDER BY notice_date DESC, updated_at DESC"
        ).fetchall()

    if not words:
        return []

    scored: list[tuple[int, dict[str, Any]]] = []
    for r in rows:
        haystack = f"{r['title']} {r['category']} {r['body']}".lower()
        hits = sum(1 for w in set(words) if w in haystack)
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


@router.get("/history")
def get_assistant_history(request: Request, conversationId: str = Query(default="default")):
    actor = resolve_actor(request, create_guest=True)
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, role, content, sources_json, created_at
            FROM assistant_messages
            WHERE owner_id = ? AND conversation_id = ?
            ORDER BY id ASC LIMIT 60
            """,
            (actor.owner_id, conversationId.strip()[:64] or "default"),
        ).fetchall()
    resp = JSONResponse(
        content={
            "conversationId": conversationId,
            "ai": get_ai_provider_status(),
            "messages": [
                {
                    "id": r["id"],
                    "role": r["role"],
                    "content": r["content"],
                    "sources": json.loads(r["sources_json"] or "[]"),
                    "createdAt": r["created_at"],
                }
                for r in rows
            ],
        },
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.post("/chat")
async def post_assistant_chat(req: AssistantChatRequest, request: Request):
    actor = resolve_actor(request, create_guest=True)
    conv_id = req.conversationId.strip()[:64] or "default"
    user_msg = req.message.strip()

    with db_session() as conn:
        hist_rows = conn.execute(
            """
            SELECT role, content FROM assistant_messages
            WHERE owner_id = ? AND conversation_id = ?
            ORDER BY id DESC LIMIT 10
            """,
            (actor.owner_id, conv_id),
        ).fetchall()
    history = [{"role": r["role"], "content": r["content"]} for r in reversed(hist_rows)]
    matching_notices = _search_official_notices(user_msg)

    try:
        ans = await answer_academic_question(
            message=user_msg,
            history=history,
            matching_notices=matching_notices,
        )
    except AIProviderError as e:
        raise HTTPException(status_code=e.status_code, detail={"message": e.message, "code": e.code})

    now = int(time.time())
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO assistant_messages (owner_id, conversation_id, role, content, sources_json, created_at)
            VALUES (?, ?, 'user', ?, '[]', ?)
            """,
            (actor.owner_id, conv_id, user_msg, now),
        )
        conn.execute(
            """
            INSERT INTO assistant_messages (owner_id, conversation_id, role, content, sources_json, created_at)
            VALUES (?, ?, 'assistant', ?, ?, ?)
            """,
            (actor.owner_id, conv_id, ans["reply"], json.dumps(ans["sources"], ensure_ascii=False), now),
        )

    resp = JSONResponse(
        content={
            "ok": True,
            "reply": ans["reply"],
            "sources": ans["sources"],
            "aiUsed": ans["aiUsed"],
        },
        headers={"Cache-Control": "no-store"},
    )
    attach_guest_cookie_if_needed(resp, request, actor)
    return resp


@router.delete("/history")
def clear_assistant_history(request: Request, conversationId: str = Query(default="default")):
    actor = resolve_actor(request, create_guest=False)
    with db_session() as conn:
        conn.execute(
            "DELETE FROM assistant_messages WHERE owner_id = ? AND conversation_id = ?",
            (actor.owner_id, conversationId.strip()[:64] or "default"),
        )
    return {"ok": True}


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
