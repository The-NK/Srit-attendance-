"""One classification and retry policy for failures of a report submission."""

import asyncio
import concurrent.futures
import contextvars
import math
import re
import sqlite3
import threading
import time
from contextlib import contextmanager

TRANSPORT, QUOTA, INVALID_RESPONSE, ACADEMIC, RENDERING, OTHER = (
    "transport", "quota", "invalid_response", "academic", "rendering", "other",
)
# Failures of the service itself. They say nothing about the report content.
EXTERNAL = {TRANSPORT, QUOTA}
BUDGETED = {INVALID_RESPONSE, ACADEMIC}
MAX_RECOVERIES = 2
# A shared allowance for provider backoff across every call of one submission.
MAX_SHARED_BACKOFF = 480.0
REVIEW_DEADLINE = 900.0
# After this many seconds one submission starts no further recovery pass and grants no backoff.
# A pass already running keeps its own stage limits. Two full review windows.
JOB_DEADLINE = 2 * REVIEW_DEADLINE
clock = time.monotonic
_backoff_lock = threading.Lock()

_QUOTA = {"AI_RATE_LIMIT", "AI_BUDGET_EXCEEDED", "PROVIDER_LIMIT"}
_INVALID = {"AI_INVALID_SCHEMA", "AI_EMPTY", "PROVIDER_RESPONSE_INVALID"}
_ACADEMIC = {
    "ACADEMIC_VERIFICATION_INCOMPLETE", "ACADEMIC_REVIEW_TIMEOUT", "GENERATED_CODE_REPAIR_INCOMPLETE",
    "PERFORMANCE_EVIDENCE_REQUIRED", "MEASUREMENT_EVIDENCE_REQUIRED",
}
_MALFORMED_REVIEW = re.compile(
    r"Independent academic review is incomplete|technical correctness check is incomplete|"
    r"check is incomplete|returned no section reviews|returned an incomplete answer|"
    r"(?:whole-report|equation) review is incomplete|review did not cover every section", re.I,
)
_INCONSISTENT_REVIEW = re.compile(
    r"failed review has no critical or major finding|contradictory (?:review|verdict)|"
    r"conflicting (?:review|verdict)|inconsistent (?:review|verdict)", re.I)
# Fixed wording of the model router, which some stages keep only as text.
_OUTAGE_TEXT = (
    ("AI_RATE_LIMIT", re.compile(r"Every configured Gemini key has used its daily quota")),
    ("AI_HIGH_DEMAND", re.compile(r"Gemini models are temporarily unavailable\.|Gemini is checking model availability\.")),
)
_CONTENT_VERDICT = "did not pass independent academic review"

current = contextvars.ContextVar("recovery_attempt", default=None)
_enclosing = contextvars.ContextVar("recovery_deadline", default=None)


def provider_class(code):
    code = str(code or "")
    if code in _QUOTA or "QUOTA" in code or "BUDGET" in code:
        return QUOTA
    if code in _INVALID:
        return INVALID_RESPONSE
    return TRANSPORT


def chain(exc):
    """The exception and everything behind it, including members of exception groups."""
    seen, todo = set(), [exc]
    while todo:
        exc = todo.pop(0)
        if exc is None or id(exc) in seen:
            continue
        seen.add(id(exc))
        yield exc
        todo[0:0] = [exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)]
        members = getattr(exc, "exceptions", None)
        if isinstance(exc, BaseExceptionGroup) and members:
            todo.extend(members)


def _tagged(item):
    from portal.ai_provider import AIProviderError

    if isinstance(item, AIProviderError) or getattr(item, "provider_failure", False):
        return getattr(item, "provider_code", None) or getattr(item, "code", "") or "AI_UNAVAILABLE"
    return ""


def provider_code(exc):
    """The provider failure behind `exc`. An outage outranks an unusable answer."""
    codes = [code for code in map(_tagged, chain(exc)) if code]
    return next((code for code in codes if provider_class(code) in EXTERNAL), codes[0] if codes else "")


def _bare_outage(exc):
    """An untagged interruption that explicitly caused an academic failure."""
    import httpx

    for item in chain(exc):
        inner = item.__cause__
        if isinstance(inner, (asyncio.TimeoutError, TimeoutError)):
            return "AI_TIMEOUT"
        if isinstance(inner, (ConnectionError, httpx.NetworkError, httpx.TimeoutException)):
            return "AI_NETWORK"
        text = str(item)
        if _CONTENT_VERDICT not in text:
            for code, pattern in _OUTAGE_TEXT:
                if pattern.search(text):
                    return code
    return ""


def cancelled(exc):
    return any(isinstance(item, (asyncio.CancelledError, concurrent.futures.CancelledError)) for item in chain(exc))


def check_cancelled():
    """Honour a cancellation that an inner stage swallowed."""
    task = asyncio.current_task()
    if task is not None and task.cancelling():
        raise asyncio.CancelledError()


def carry(target, source):
    """Attach an outage that was caught internally to the error raised in its place."""
    code = provider_code(source)
    if code and provider_class(code) in EXTERNAL:
        target.provider_failure = True
        target.provider_code = code
    return target


class Attempt:
    """Provider outcomes observed during one pass of the pipeline."""

    def __init__(self, shared=None):
        self.shared = shared if shared is not None else {"backoff": 0.0}
        self.outages = {}
        self.calls = 0
        self.failures = 0

    def failed(self, code, stage=""):
        self.calls += 1
        if provider_class(code) in EXTERNAL:
            self.outages.pop(stage, None)
            self.outages[stage] = (code, self.calls)
            self.failures += 1

    def succeeded(self, stage=""):
        self.calls += 1
        self.outages.pop(stage, None)

    def unresolved(self):
        # Concurrent calls may still finish after an outage; much later work is unrelated to it.
        for code, at in reversed(list(self.outages.values())):
            if self.calls - at <= 6:
                return code
        return ""

    def allow_backoff(self, delay):
        if not isinstance(delay, (int, float)) or not math.isfinite(delay) or delay < 0:
            return False
        ends = [end for end in (self.shared.get("deadline"), _enclosing.get()) if end is not None]
        if ends and clock() + delay >= min(ends):
            return False
        with _backoff_lock:
            if self.shared["backoff"] + delay > MAX_SHARED_BACKOFF:
                return False
            self.shared["backoff"] += delay
            return True


def job_deadline(pages=None):
    """JOB_DEADLINE for up to 9 pages, scaled with length like the stage budgets (4800 s at 24 pages)."""
    from portal import stage_budget

    return round(JOB_DEADLINE * stage_budget.scale(pages), 3)


def shared_limits(pages=None):
    return {"backoff": 0.0, "deadline": clock() + job_deadline(pages)}


def expired(shared):
    end = shared.get("deadline")
    return end is not None and clock() >= end


@contextmanager
def deadline(end):
    """Bound backoff inside a stage. A nested bound can only tighten the enclosing one."""
    outer = _enclosing.get()
    token = _enclosing.set(end if outer is None else min(outer, end))
    try:
        yield
    finally:
        _enclosing.reset(token)


@contextmanager
def attempt(shared=None):
    state = Attempt(shared)
    token = current.set(state)
    try:
        yield state
    finally:
        current.reset(token)


def classify(code, exc, state=None):
    """Return (failure class, provider code)."""
    if code in ("PROVIDER_LIMIT", "PROVIDER_TIMEOUT", "PROVIDER_UNAVAILABLE", "PROVIDER_RESPONSE_INVALID"):
        upstream = provider_code(exc) or code
        return provider_class(upstream), upstream
    if code in ("PDF_EXPORT_INCOMPLETE", "WORD_EXPORT_FAILED"):
        return RENDERING, ""
    if code not in _ACADEMIC:
        return OTHER, ""
    upstream = provider_code(exc)
    if not upstream or provider_class(upstream) not in EXTERNAL:
        upstream = _bare_outage(exc) or upstream
    if upstream and provider_class(upstream) in EXTERNAL:
        return provider_class(upstream), upstream
    text = " ".join(str(item) for item in chain(exc))
    malformed = bool(upstream) or bool(_MALFORMED_REVIEW.search(text))
    if state is not None and state.unresolved() and (malformed or code == "ACADEMIC_REVIEW_TIMEOUT"):
        # Work left unfinished by an outage that an inner stage swallowed.
        return provider_class(state.unresolved()), state.unresolved()
    if code == "ACADEMIC_REVIEW_TIMEOUT" and state is not None and state.failures:
        return TRANSPORT, "AI_TIMEOUT"
    return (INVALID_RESPONSE if malformed else ACADEMIC), ""


def should_retry(kind, recoveries, repeated):
    """Decide whether another in-job pass can help."""
    if recoveries >= MAX_RECOVERIES or kind not in (TRANSPORT, INVALID_RESPONSE, ACADEMIC, RENDERING):
        return False
    if kind == TRANSPORT:
        # The provider layer has already retried; one more pass at most.
        return recoveries < 1
    return not (repeated and kind == ACADEMIC)


CAUSES = ("invalid_generation", "missing_evidence", "repairable_layout", "renderer_crash", "code_defect",
          "reviewer_inconsistency", "malformed_output", "transport", "provider_quota", "local_budget",
          "invalid_input", "storage", "cancellation", "unknown")
_CAUSE_OF = {
    "PERFORMANCE_EVIDENCE_REQUIRED": "missing_evidence", "MEASUREMENT_EVIDENCE_REQUIRED": "missing_evidence",
    "GENERATED_CODE_REPAIR_INCOMPLETE": "code_defect", "PDF_EXPORT_INCOMPLETE": "renderer_crash",
    "WORD_EXPORT_FAILED": "renderer_crash", "TEMPLATE_FIELD_OVERFLOW": "invalid_input",
    "INVALID_INPUT": "invalid_input", "HTTP_400": "invalid_input", "HTTP_413": "invalid_input",
    "HTTP_422": "invalid_input", "RECOVERY_EXHAUSTED": "local_budget",
    "ACADEMIC_REVIEW_TIMEOUT": "local_budget", "DATABASE_UNAVAILABLE": "storage",
    "STORAGE_UNAVAILABLE": "storage", "FILE_UNAVAILABLE": "storage", "DATA_CONFLICT": "storage",
    "CONNECTION_FAILED": "transport", "TIMEOUT": "transport", "CANCELLED": "cancellation",
}
_LAYOUT = re.compile(r"too long|overflow|could not be fitted|sparse|page count mismatch|Quality check failed", re.I)


def cause(code, exc, state=None):
    """The underlying reason for a failure, finer than the retry class."""
    items = list(chain(exc))
    if cancelled(exc):
        return "cancellation"
    kind, upstream = classify(code, exc, state)
    if kind == OTHER and code not in _CAUSE_OF:
        upstream = provider_code(exc)
        kind = provider_class(upstream) if upstream else OTHER
    if kind == QUOTA:
        return "local_budget" if "BUDGET" in upstream else "provider_quota"
    if kind == TRANSPORT:
        return "transport"
    text = " ".join(str(item) for item in items)
    if kind == INVALID_RESPONSE:
        return "reviewer_inconsistency" if _INCONSISTENT_REVIEW.search(text) else "malformed_output"
    if code in _CAUSE_OF:
        return _CAUSE_OF[code]
    for item in items:
        if isinstance(item, (TimeoutError, ConnectionError)):
            return "transport"
        if isinstance(item, (OSError, sqlite3.Error)):
            return "storage"
    if kind == ACADEMIC:
        names = {type(item).__name__ for item in items}
        if "InvalidRender" in names:
            return "renderer_crash"
        return "repairable_layout" if "_QualityAuditError" in names or _LAYOUT.search(text) else "invalid_generation"
    return "unknown"
