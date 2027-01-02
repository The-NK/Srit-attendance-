"""Shared typed reliability primitives for every SRIT student tool."""

from __future__ import annotations

import asyncio
import contextvars
import copy
import hashlib
import json
import logging
import math
import os
import random
import re
import sqlite3
import tempfile
import threading
import time
import uuid
from collections import Counter, deque
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, AsyncIterator, Awaitable, Callable, Iterator, Optional, TypeVar

import httpx
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError

logger = logging.getLogger("srit-portal.reliability")
T = TypeVar("T")


class FailureKind(str, Enum):
    RECOVERABLE = "recoverable"
    RETRYABLE = "retryable"
    INVALID_INPUT = "invalid-input"
    UNAUTHORIZED = "unauthorized"
    BLOCKED = "permanently blocked"


@dataclass(frozen=True)
class Failure:
    kind: FailureKind
    code: str
    message: str
    action: str
    status: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "category": self.kind.value,
            "code": self.code,
            "message": self.message,
            "nextAction": self.action,
            "retryable": self.kind in (FailureKind.RECOVERABLE, FailureKind.RETRYABLE),
        }


class ReliabilityError(HTTPException):
    """An error whose message is explicitly safe to show to a student."""

    def __init__(self, kind: FailureKind, code: str, message: str, action: str, status: int = 409):
        self.failure = Failure(kind, code, message, action, status)
        super().__init__(status_code=status, detail=f"{message} {action}".strip())


_UNSAFE = re.compile(
    r"Traceback \(most recent call last\)|File \"[^\"]+\", line \d+|"
    r"\[Errno \d+\]|\[WinError \d+\]|sqlite3?\.|database is locked|"
    r"no such (?:table|column)|UNIQUE constraint|FOREIGN KEY constraint|"
    r"\b(?:AIza|AQ\.)[A-Za-z0-9._-]{12,}|\bsk-(?:ant-|or-v1-)?[A-Za-z0-9_-]{12,}|"
    r"\bxai-[A-Za-z0-9_-]{12,}|\bgsk_[A-Za-z0-9_-]{12,}|"
    r"[A-Za-z]:\\[^\s]+|/(?:tmp|home|var|opt|usr|app|mnt)/[^\s]+|"
    r"object has no attribute|unsupported operand|list index out of range|"
    r"Expecting value: line \d+|codec can't (?:decode|encode)",
    re.IGNORECASE,
)


def unsafe_detail(detail: Any) -> bool:
    if isinstance(detail, str):
        return bool(_UNSAFE.search(detail))
    if isinstance(detail, dict):
        return any(unsafe_detail(v) for v in detail.values())
    if isinstance(detail, (list, tuple)):
        return any(unsafe_detail(v) for v in detail)
    return False


def classify(exc: BaseException) -> Failure:
    if isinstance(exc, ReliabilityError):
        return exc.failure
    if isinstance(exc, RequestValidationError):
        return Failure(FailureKind.INVALID_INPUT, "INVALID_INPUT", "Some submitted fields are invalid.",
                       "Check the highlighted fields and submit again.", 422)
    if isinstance(exc, HTTPException):
        s = exc.status_code
        if s in (401, 403):
            kind, action = FailureKind.UNAUTHORIZED, "Sign in with the account that owns this item."
        elif s in (408, 425, 429, 502, 503, 504):
            kind, action = FailureKind.RETRYABLE, "Wait a moment and retry."
        elif s == 409:
            kind, action = FailureKind.RECOVERABLE, "Reload the saved item and try again."
        elif s in (404, 410):
            kind, action = FailureKind.BLOCKED, "Return to the tool and open an available item."
        elif 400 <= s < 500:
            kind, action = FailureKind.INVALID_INPUT, "Correct the submitted information and try again."
        else:
            kind, action = FailureKind.RECOVERABLE, "Retry from your saved work."
        detail = exc.detail
        if isinstance(detail, dict):
            message = str(detail.get("message") or "The request could not be completed.")
            code = str(detail.get("code") or f"HTTP_{s}")
        else:
            message = str(detail or "The request could not be completed.")
            code = f"HTTP_{s}"
        if code in ("AI_KEY_MISSING", "AI_PERMISSION", "AI_BAD_REQUEST"):
            kind = FailureKind.BLOCKED
            action = "Continue editing manually or ask the portal administrator to check AI access."
        if s >= 500 and (s == 500 or unsafe_detail(detail)):
            message = "The portal could not complete this operation."
        elif unsafe_detail(detail):
            message = "The submitted request could not be processed."
        return Failure(kind, code, message, action, s)
    if isinstance(exc, sqlite3.IntegrityError):
        return Failure(FailureKind.RECOVERABLE, "DATA_CONFLICT",
                       "This operation conflicts with existing saved data.",
                       "Reload the saved item and try again.", 409)
    if isinstance(exc, sqlite3.Error):
        return Failure(FailureKind.RETRYABLE, "DATABASE_UNAVAILABLE",
                       "The portal database is temporarily unavailable.",
                       "Wait a moment and retry.", 503)
    if isinstance(exc, FileNotFoundError):
        return Failure(FailureKind.RECOVERABLE, "FILE_UNAVAILABLE",
                       "The requested file is no longer available.",
                       "Regenerate the export or upload the original file again.", 404)
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException)):
        return Failure(FailureKind.RETRYABLE, "TIMEOUT", "The operation took too long.",
                       "Retry to continue from your saved work.", 504)
    if isinstance(exc, (httpx.HTTPError, ConnectionError)):
        return Failure(FailureKind.RETRYABLE, "CONNECTION_FAILED",
                       "The connection was interrupted.", "Check your connection and retry.", 503)
    if isinstance(exc, OSError):
        return Failure(FailureKind.RETRYABLE, "STORAGE_UNAVAILABLE",
                       "The portal could not read or write the file.",
                       "Retry shortly. If this continues, contact the portal administrator.", 503)
    if type(exc).__name__ == "AIProviderError":
        status = int(getattr(exc, "status_code", 502))
        return classify(HTTPException(status_code=status, detail={
            "message": str(getattr(exc, "message", "AI request failed.")),
            "code": str(getattr(exc, "code", "AI_ERROR")),
        }))
    if isinstance(exc, (json.JSONDecodeError, UnicodeError)):
        return Failure(FailureKind.RECOVERABLE, "INVALID_DATA",
                       "The portal received incomplete or unreadable data.",
                       "Retry the operation or upload a valid file.", 422)
    return Failure(FailureKind.RECOVERABLE, "INTERNAL_ERROR",
                   "The portal could not complete this operation.",
                   "Retry from your saved work. If this continues, give the administrator the reference shown.", 500)


def fingerprint(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False, default=str)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def atomic_write(path: Path, data: bytes) -> None:
    """Replace a file only after the complete contents have reached disk."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name[:40]}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(4):
            try:
                os.replace(name, path)
                break
            except PermissionError:
                # Windows scanners can briefly hold a newly written file.
                if attempt == 3:
                    raise
                time.sleep(0.02 * (2 ** attempt))
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass


def contained_path(path: str | Path, root: Path) -> Path:
    root_resolved = Path(root).resolve()
    candidate = Path(path).resolve()
    if candidate == root_resolved or root_resolved not in candidate.parents:
        raise ReliabilityError(FailureKind.UNAUTHORIZED, "UNSAFE_FILE_PATH",
                               "This file cannot be accessed.", "Contact the portal administrator.", 403)
    return candidate


@dataclass
class RequestTrace:
    recovered: int = 0
    ai_calls: int = 0
    actor: Any = None
    reference: Optional[str] = None


trace: contextvars.ContextVar[Optional[RequestTrace]] = contextvars.ContextVar("srit_trace", default=None)


class Metrics:
    """Bounded, process-local aggregate telemetry without student content."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.counters: Counter[str] = Counter()
        self.tools: dict[str, dict[str, Any]] = {}

    def count(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self.counters[name] += amount

    def recovered(self, name: str) -> None:
        self.count("recovery." + name)
        current = trace.get()
        if current is not None:
            current.recovered += 1

    def request(self, tool: str, status: int, elapsed: float, recovered: bool,
                category: Optional[str] = None) -> None:
        with self._lock:
            row = self.tools.setdefault(tool, {
                "counts": Counter(), "latency": deque(maxlen=500),
            })
            c = row["counts"]
            c["requests"] += 1
            if status < 400:
                c["success"] += 1
                c["recovered" if recovered else "first_attempt_success"] += 1
            elif status in (400, 401, 403, 404, 405, 409, 410, 413, 415, 422, 429):
                c["rejected"] += 1
            else:
                c["terminal_failure"] += 1
            if category:
                c["category." + category] += 1
            row["latency"].append(elapsed * 1000)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            tools = {}
            for name, row in self.tools.items():
                lat = sorted(row["latency"])
                c = dict(row["counts"])
                valid = c.get("success", 0) + c.get("terminal_failure", 0)
                tools[name] = {
                    **c,
                    "validRequestSample": valid,
                    "successRate": round(c.get("success", 0) / valid, 4) if valid else None,
                    "latencyMs": {
                        "samples": len(lat),
                        "mean": round(sum(lat) / len(lat), 2) if lat else 0,
                        "p95": round(lat[min(len(lat) - 1, math.ceil(len(lat) * .95) - 1)], 2) if lat else 0,
                    },
                }
            return {"tools": tools, "events": dict(self.counters)}


metrics = Metrics()


def backoff(attempt: int, base: float = 0.25, cap: float = 4.0) -> float:
    ceiling = min(cap, base * (2 ** max(0, min(attempt, 16))))
    return random.uniform(ceiling * 0.5, ceiling)


async def retry_async(
    operation: Callable[[], Awaitable[T]],
    *,
    attempts: int = 3,
    timeout: float = 60.0,
    validate: Optional[Callable[[T], None]] = None,
    retry_on: tuple[type[BaseException], ...] = (TimeoutError, ConnectionError, httpx.TransportError),
    base_delay: float = 0.25,
) -> T:
    """Run a bounded operation. Cancellation always propagates to the caller."""
    if not 1 <= attempts <= 5:
        raise ValueError("attempts must be between 1 and 5")
    for attempt in range(attempts):
        try:
            result = await asyncio.wait_for(operation(), timeout=timeout)
            if validate is not None:
                validate(result)
            if attempt:
                metrics.recovered("retry")
            return result
        except asyncio.CancelledError:
            raise
        except retry_on:
            if attempt + 1 >= attempts:
                raise
            await asyncio.sleep(backoff(attempt, base_delay))
    raise RuntimeError("Unreachable retry state")


class CircuitBreaker:
    def __init__(self, threshold: int = 3, cooldown: float = 30.0):
        self.threshold = threshold
        self.cooldown = cooldown
        self.failures = 0
        self.opened_at: Optional[float] = None
        self.probing = False
        self._lock = threading.Lock()

    def acquire(self) -> bool:
        with self._lock:
            if self.opened_at is None:
                return True
            if time.monotonic() - self.opened_at < self.cooldown or self.probing:
                return False
            self.probing = True
            return True

    def success(self) -> None:
        with self._lock:
            self.failures = 0
            self.opened_at = None
            self.probing = False

    def failure(self) -> None:
        with self._lock:
            self.failures += 1
            self.probing = False
            if self.failures >= self.threshold:
                self.opened_at = time.monotonic()

    def release(self) -> None:
        with self._lock:
            self.probing = False

    def state(self) -> str:
        with self._lock:
            if self.opened_at is None:
                return "closed"
            return "half-open" if self.probing else "open"


def _env_limit(name: str, default: int) -> int:
    try:
        return max(1, min(16, int(os.getenv(name, str(default)))))
    except ValueError:
        return default


class ProviderGate:
    """Thread-safe provider limits shared across event loops."""

    def __init__(self, provider: str):
        self.provider = provider
        self.limit = _env_limit(f"AI_{provider.upper()}_MAX_CONCURRENT", 4)
        self.active = 0
        self.lock = threading.Lock()
        self.breaker = CircuitBreaker()

    @asynccontextmanager
    async def slot(self, timeout: float = 30.0) -> AsyncIterator[None]:
        deadline = time.monotonic() + timeout
        while True:
            with self.lock:
                if self.active < self.limit:
                    self.active += 1
                    break
            if time.monotonic() >= deadline:
                raise TimeoutError("Provider queue timed out")
            await asyncio.sleep(0.02)
        try:
            yield
        finally:
            with self.lock:
                self.active -= 1


_gates: dict[str, ProviderGate] = {}
_gates_lock = threading.Lock()


def provider_gate(provider: str) -> ProviderGate:
    with _gates_lock:
        if provider not in _gates:
            _gates[provider] = ProviderGate(provider)
        return _gates[provider]


# In-process exclusion for short logical operations. Striped locks bound memory.
_stripes = [threading.RLock() for _ in range(128)]


@contextmanager
def exclusive(key: str) -> Iterator[None]:
    index = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) % len(_stripes)
    with _stripes[index]:
        yield


class AsyncGuard:
    """Reject overlapping operations on the same owned resource."""

    def __init__(self) -> None:
        self._active: set[str] = set()
        self._lock = threading.Lock()

    @contextmanager
    def hold(self, key: str) -> Iterator[None]:
        with self._lock:
            if key in self._active:
                raise ReliabilityError(
                    FailureKind.RETRYABLE, "OPERATION_IN_PROGRESS",
                    "This item is already being processed.",
                    "Wait for the current operation to finish.", 409,
                )
            self._active.add(key)
        try:
            yield
        finally:
            with self._lock:
                self._active.discard(key)


operations = AsyncGuard()


class CheckpointStore:
    """Durable, owner-scoped, checksum-verified JSON checkpoints."""

    def __init__(self, owner: str, tool: str, inputs: Any, *, ttl: int = 86400):
        self.owner = owner
        self.tool = tool
        self.fingerprint = fingerprint(inputs)
        self.job_id = fingerprint([owner, tool, self.fingerprint])
        self.ttl = ttl

    def load(self, stage: str, validate: Callable[[Any], Any]) -> Any:
        from portal.db import db_session

        with db_session() as conn:
            row = conn.execute(
                "SELECT * FROM tool_checkpoints WHERE job_id=? AND stage=? AND owner_id=?",
                (self.job_id, stage, self.owner),
            ).fetchone()
        if not row:
            return None
        try:
            if time.time() - row["updated_at"] > self.ttl:
                raise ValueError("expired")
            if row["fingerprint"] != self.fingerprint:
                raise ValueError("fingerprint mismatch")
            value = json.loads(row["value_json"])
            if fingerprint(value) != row["checksum"]:
                raise ValueError("checksum mismatch")
            checked = validate(copy.deepcopy(value))
            if checked is None:
                raise ValueError("rejected checkpoint")
        except (ValueError, TypeError, KeyError, RecursionError):
            self.discard(stage)
            metrics.recovered("invalid_checkpoint")
            return None
        metrics.recovered("checkpoint_reuse")
        return checked

    def save(self, stage: str, value: Any, validate: Callable[[Any], Any]) -> Any:
        from portal.db import db_session

        checked = validate(copy.deepcopy(value))
        if checked is None:
            raise ValueError("Rejected output cannot be checkpointed.")
        encoded = json.dumps(checked, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > 2 * 1024 * 1024:
            raise ValueError("Checkpoint exceeds storage limit.")
        now = int(time.time())
        with db_session() as conn:
            conn.execute("DELETE FROM tool_checkpoints WHERE updated_at < ?", (now - 7 * 86400,))
            conn.execute(
                """INSERT INTO tool_checkpoints(job_id, stage, owner_id, tool, fingerprint, value_json, checksum, updated_at)
                   VALUES(?,?,?,?,?,?,?,?)
                   ON CONFLICT(job_id, stage) DO UPDATE SET value_json=excluded.value_json,
                   checksum=excluded.checksum, updated_at=excluded.updated_at""",
                (self.job_id, stage, self.owner, self.tool, self.fingerprint, encoded, fingerprint(checked), now),
            )
            # Bound retained private data per account.
            conn.execute(
                """DELETE FROM tool_checkpoints WHERE owner_id=? AND rowid NOT IN
                   (SELECT rowid FROM tool_checkpoints WHERE owner_id=? ORDER BY updated_at DESC, rowid DESC LIMIT 100)""",
                (self.owner, self.owner),
            )
        return checked

    def discard(self, stage: Optional[str] = None) -> None:
        from portal.db import db_session

        with db_session() as conn:
            if stage is None:
                conn.execute("DELETE FROM tool_checkpoints WHERE job_id=? AND owner_id=?", (self.job_id, self.owner))
            else:
                conn.execute("DELETE FROM tool_checkpoints WHERE job_id=? AND owner_id=? AND stage=?",
                             (self.job_id, self.owner, stage))


def clear_checkpoints(conn: sqlite3.Connection, owner: str, tool: Optional[str] = None) -> None:
    if tool is None:
        conn.execute("DELETE FROM tool_checkpoints WHERE owner_id=?", (owner,))
    else:
        conn.execute("DELETE FROM tool_checkpoints WHERE owner_id=? AND tool=?", (owner, tool))


def new_reference() -> str:
    return uuid.uuid4().hex[:12]
