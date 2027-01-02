"""HTTP boundary for student tools. Attendance routes bypass this middleware."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from urllib.parse import urlsplit

from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.datastructures import MutableHeaders

from portal.reliability import (
    FailureKind, RequestTrace, classify, metrics, new_reference, trace, unsafe_detail,
)

logger = logging.getLogger("srit-portal.http")
MAX_REQUEST_BYTES = 24 * 1024 * 1024


class _BodyTooLarge(Exception):
    pass


def _tool(path: str) -> str:
    parts = path.strip("/").split("/")
    section = parts[2] if len(parts) > 2 else ""
    return section if section in ("assignments", "ppt", "notes", "assistant") else "accounts"


def _cross_site(request: Request) -> bool:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return False
    import sys

    main = sys.modules.get("main")
    allowed = set(getattr(main, "ALLOWED_ORIGINS", []) or [])
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme).split(",")[0].strip()
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc).split(",")[0].strip()
    allowed.add(f"{proto}://{host}".rstrip("/"))
    origin = request.headers.get("origin")
    if origin is not None:
        return origin.rstrip("/") not in allowed
    referer = request.headers.get("referer")
    if referer:
        try:
            p = urlsplit(referer)
            return f"{p.scheme}://{p.netloc}".rstrip("/") not in allowed
        except ValueError:
            return True
    return request.headers.get("sec-fetch-site", "").lower() == "cross-site"


def _headers(reference: str) -> dict[str, str]:
    return {
        "Cache-Control": "no-store",
        "X-SRIT-Reference": reference,
        "X-Content-Type-Options": "nosniff",
    }


def _error_body(failure, reference: str, detail=None) -> dict:
    if detail is None:
        detail = f"{failure.message} {failure.action}".strip()
    return {"detail": detail, "error": {**failure.as_dict(), "reference": reference}}


class StudentToolsReliabilityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or not (path == "/api/tools" or path.startswith("/api/tools/")):
            await self.app(scope, receive, send)
            return

        started = time.monotonic()
        reference = new_reference()
        current = RequestTrace()
        token = trace.set(current)
        request = Request(scope)
        status = 500
        response_started = False
        buffered_start = None
        chunks: list[bytes] = []
        category = None
        received = 0
        sent_bytes = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > MAX_REQUEST_BYTES:
                    raise _BodyTooLarge()
            return message

        async def wrapped_send(message):
            nonlocal status, response_started, buffered_start, category, sent_bytes, reference
            if message["type"] == "http.response.start":
                status = message["status"]
                if status >= 400 and current.reference:
                    reference = current.reference
                headers = MutableHeaders(scope=message)
                headers["X-SRIT-Reference"] = reference
                content_type = headers.get("content-type", "")
                if status >= 400 and content_type.startswith("application/json"):
                    buffered_start = message
                    return
                response_started = True
                await send(message)
                return
            if message["type"] == "http.response.body":
                body = message.get("body", b"")
                if buffered_start is not None:
                    chunks.append(body)
                    if message.get("more_body", False):
                        return
                    raw = b"".join(chunks)
                    start = buffered_start
                    buffered_start = None
                    try:
                        payload = json.loads(raw)
                    except (ValueError, UnicodeError):
                        payload = None
                    if isinstance(payload, dict):
                        detail = payload.get("detail")
                        from fastapi import HTTPException

                        if status == 422 and isinstance(detail, list):
                            clean = []
                            for item in detail:
                                if isinstance(item, dict):
                                    clean.append({k: item[k] for k in ("type", "loc", "msg") if k in item})
                            detail = clean
                            failure = classify(RequestValidationError([]))
                        else:
                            failure = classify(HTTPException(status_code=status, detail=detail))
                        existing = payload.get("error")
                        if isinstance(existing, dict) and existing.get("category"):
                            error = {**existing, "reference": reference}
                        else:
                            error = {**failure.as_dict(), "reference": reference}
                        if unsafe_detail(detail) or (status == 500 and not isinstance(existing, dict)):
                            detail = f"{failure.message} {failure.action}".strip()
                        # 4xx text is kept verbatim; the reference travels in error.reference and the header.
                        if current.reference and status >= 500 and isinstance(detail, str) and reference not in detail:
                            detail = f"{detail} Reference: {reference}."
                        category = error.get("category")
                        payload["detail"] = detail
                        payload["error"] = error
                        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                        headers = MutableHeaders(scope=start)
                        headers["Content-Length"] = str(len(raw))
                        headers["Cache-Control"] = "no-store"
                    response_started = True
                    await send(start)
                    sent_bytes += len(raw)
                    await send({"type": "http.response.body", "body": raw})
                    return
                sent_bytes += len(body)
            await send(message)

        try:
            length = request.headers.get("content-length", "")
            if _cross_site(request):
                from fastapi import HTTPException

                failure = classify(HTTPException(403, "Cross-site requests are not allowed."))
                response = JSONResponse(_error_body(failure, reference), status_code=403, headers=_headers(reference))
                category = failure.kind.value
                await response(scope, receive, wrapped_send)
            elif length.isdigit() and int(length) > MAX_REQUEST_BYTES:
                from fastapi import HTTPException

                failure = classify(HTTPException(413, "The upload is too large."))
                category = failure.kind.value
                response = JSONResponse(_error_body(failure, reference), status_code=413, headers=_headers(reference))
                await response(scope, receive, wrapped_send)
            else:
                await self.app(scope, limited_receive, wrapped_send)
        except asyncio.CancelledError:
            metrics.count("requests.cancelled")
            raise
        except Exception as exc:
            if isinstance(exc, _BodyTooLarge):
                from fastapi import HTTPException

                exc = HTTPException(413, "The upload is too large.")
            elif isinstance(exc, StarletteHTTPException):
                from fastapi import HTTPException

                exc = HTTPException(exc.status_code, exc.detail)
            failure = classify(exc)
            category = failure.kind.value
            reference = current.reference or reference
            # Do not log request bodies, cookies, or exception text containing private data.
            logger.error("Student tool failure reference=%s tool=%s type=%s", reference, _tool(path), type(exc).__name__)
            if response_started:
                raise
            status = failure.status
            shown = f"{failure.message} {failure.action} Reference: {reference}." if current.reference else None
            response = JSONResponse(_error_body(failure, reference, shown), status_code=status,
                                    headers=_headers(reference))
            await response(scope, receive, send)
        finally:
            metrics.request(_tool(path), status, time.monotonic() - started, bool(current.recovered), category)
            metrics.count("response_bytes", sent_bytes)
            trace.reset(token)
