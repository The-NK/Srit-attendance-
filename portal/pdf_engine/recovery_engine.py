"""One classification and retry policy for failures of a report submission."""

import contextvars
import re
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

_QUOTA = {"AI_RATE_LIMIT", "AI_BUDGET_EXCEEDED", "PROVIDER_LIMIT"}
_INVALID = {"AI_INVALID_SCHEMA", "AI_EMPTY", "PROVIDER_RESPONSE_INVALID"}
_ACADEMIC = {
    "ACADEMIC_VERIFICATION_INCOMPLETE", "ACADEMIC_REVIEW_TIMEOUT", "GENERATED_CODE_REPAIR_INCOMPLETE",
    "PERFORMANCE_EVIDENCE_REQUIRED", "MEASUREMENT_EVIDENCE_REQUIRED",
}
_MALFORMED_REVIEW = re.compile(
    r"Independent academic review is incomplete|technical correctness check is incomplete|"
    r"check is incomplete|returned no section reviews|returned an incomplete answer", re.I,
)

current = contextvars.ContextVar("recovery_attempt", default=None)


def provider_class(code):
    code = str(code or "")
    if code in _QUOTA or "QUOTA" in code or "BUDGET" in code:
        return QUOTA
    if code in _INVALID:
        return INVALID_RESPONSE
    return TRANSPORT


def chain(exc):
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)


def provider_code(exc):
    from portal.ai_provider import AIProviderError

    for item in chain(exc):
        if isinstance(item, AIProviderError) or getattr(item, "provider_failure", False):
            return getattr(item, "provider_code", None) or getattr(item, "code", "") or "AI_UNAVAILABLE"
    return ""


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
        if self.shared["backoff"] + delay > MAX_SHARED_BACKOFF:
            return False
        self.shared["backoff"] += delay
        return True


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
    if code == "PDF_EXPORT_INCOMPLETE":
        return RENDERING, ""
    if code not in _ACADEMIC:
        return OTHER, ""
    upstream = provider_code(exc)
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
    if recoveries >= MAX_RECOVERIES or kind in (QUOTA, OTHER):
        return False
    if kind == TRANSPORT:
        # The provider layer has already retried; one more pass at most.
        return recoveries < 1
    return not (repeated and kind == ACADEMIC)
