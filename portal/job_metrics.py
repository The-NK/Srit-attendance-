"""Per-job counts of physical model calls and wall-clock time per stage.

Only fixed-shape labels and numbers are kept. Prompts, titles, keys, URLs and response text are never stored.
Every recording function does nothing when no job metrics are active in the current context.
"""

import asyncio
import contextvars
import functools
import re
import threading
import time
from contextlib import contextmanager

import httpx

_active = contextvars.ContextVar("job_metrics", default=None)
_stage = contextvars.ContextVar("job_metrics_stage", default=None)
_limit = contextvars.ContextVar("job_metrics_limit", default=None)

MAX_STAGES = 64
UNSTAGED = "unstaged"
KINDS = ("search", "generation")
STATUS_CLASSES = ("ok", "rate_limited", "not_found", "denied", "client_error", "server_error",
                  "timeout", "network", "cancelled", "error")
EVENTS = ("search_skipped", "search_probe", "search_breaker_open", "academic_fallback")
_PROVIDERS = ("gemini", "openai", "claude", "grok", "groq", "deepseek", "mistral", "openrouter")
_LABEL = re.compile(r"[a-z][a-z0-9_-]{0,39}")
_SECRETISH = re.compile(r"aiza|^aq|^sk-|api.?key|secret|token|bearer|[0-9a-f]{8,}|[0-9]{5,}")


def _label(name):
    """A short identifier chosen by code. Free text and anything resembling a credential is dropped."""
    if not isinstance(name, str):
        return "other"
    name = name.strip()
    if not _LABEL.fullmatch(name) or _SECRETISH.search(name):
        return "other"
    return name


def status_class(status):
    """The fixed class of an HTTP status, an exception or an existing class name."""
    if isinstance(status, str):
        return status if status in STATUS_CLASSES else "error"
    if isinstance(status, BaseException):
        if isinstance(status, asyncio.CancelledError):
            return "cancelled"
        if isinstance(status, (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException)):
            return "timeout"
        if isinstance(status, httpx.HTTPStatusError):
            return status_class(status.response.status_code)
        if isinstance(status, (httpx.HTTPError, OSError)):
            return "network"
        return "error"
    if type(status) is not int:
        return "error"
    if 200 <= status < 300:
        return "ok"
    if status == 429:
        return "rate_limited"
    if status == 404:
        return "not_found"
    if status in (401, 403):
        return "denied"
    if status in (408, 504):
        return "timeout"
    if 400 <= status < 500:
        return "client_error"
    if 500 <= status < 600:
        return "server_error"
    return "error"


def _counts():
    return {"total": 0, "byKind": {k: 0 for k in KINDS}, "byStatus": {}}


def _add(row, kind, cls):
    row["total"] += 1
    row["byKind"][kind] += 1
    row["byStatus"][cls] = row["byStatus"].get(cls, 0) + 1


def _copy(row):
    return {"total": row["total"], "byKind": dict(row["byKind"]), "byStatus": dict(sorted(row["byStatus"].items()))}


class JobMetrics:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._started = clock()
        self._calls = _counts()
        self._stages = {}
        self._providers = {}
        self._events = {}

    def _row(self, name):
        if name not in self._stages and len(self._stages) >= MAX_STAGES:
            name = "other"
        return self._stages.setdefault(name, dict(calls=_counts(), call_seconds=0.0, wall=0.0, runs=0,
                                                  running=0, since=0.0))

    def _enter(self, name):
        with self._lock:
            row = self._row(name)
            row["runs"] += 1
            if not row["running"]:
                row["since"] = self._clock()
            row["running"] += 1

    def _leave(self, name):
        with self._lock:
            row = self._row(name)
            row["running"] -= 1
            if not row["running"]:
                # Overlapping runs of one stage count once, as wall-clock time.
                row["wall"] += max(0.0, self._clock() - row["since"])

    def _record(self, name, kind, cls, seconds, provider):
        with self._lock:
            _add(self._calls, kind, cls)
            row = self._row(name)
            _add(row["calls"], kind, cls)
            row["call_seconds"] += seconds
            if provider:
                self._providers[provider] = self._providers.get(provider, 0) + 1

    def snapshot(self):
        """A JSON-safe copy holding only labels, counts and durations."""
        with self._lock:
            now = self._clock()
            stages = {}
            for name, row in sorted(self._stages.items()):
                wall = row["wall"] + (max(0.0, now - row["since"]) if row["running"] else 0.0)
                stages[name] = {"runs": row["runs"], "wallSeconds": round(wall, 3),
                                "callSeconds": round(row["call_seconds"], 3), "calls": _copy(row["calls"])}
            return {"version": 1, "wallSeconds": round(max(0.0, now - self._started), 3),
                    "calls": dict(_copy(self._calls), byProvider=dict(sorted(self._providers.items()))),
                    "stages": stages, "events": dict(sorted(self._events.items()))}


def start():
    """Begin measuring a job in the current context and the tasks it creates afterwards."""
    metrics = JobMetrics()
    _active.set(metrics)
    _stage.set(None)
    return metrics


def current():
    return _active.get()


def stop():
    _active.set(None)
    _stage.set(None)


@contextmanager
def stage(name):
    metrics = _active.get()
    if metrics is None:
        yield None
        return
    label = _label(name)
    metrics._enter(label)
    token = _stage.set(label)
    try:
        yield metrics
    finally:
        metrics._leave(label)
        try:
            _stage.reset(token)
        except ValueError:  # Closed from another context.
            _stage.set(None)


def timed(name):
    """Decorator form of stage() for coroutine functions."""
    def wrap(fn):
        @functools.wraps(fn)
        async def inner(*args, **kwargs):
            if _active.get() is None:
                return await fn(*args, **kwargs)
            with stage(name):
                return await fn(*args, **kwargs)
        return inner
    return wrap


def record_call(status=200, *, kind=None, search=False, seconds=0.0, stage=None, provider=None):
    """Count one physical model call. `status` is an HTTP code, an exception or a class name."""
    metrics = _active.get()
    if metrics is None:
        return
    kind = kind if kind in KINDS else ("search" if search else "generation")
    seconds = float(seconds) if type(seconds) in (int, float) and 0 <= seconds < 1e7 else 0.0
    name = _label(stage) if stage is not None else (_stage.get() or UNSTAGED)
    provider = None if provider is None else (provider if provider in _PROVIDERS else "other")
    cls = status_class(status)
    metrics._record(name, kind, cls, seconds, provider)
    if cls != "ok":
        try:
            from . import incidents

            incidents.provider_call(name, cls, seconds, provider)
        except Exception:
            pass


def event(name):
    metrics = _active.get()
    if metrics is None or name not in EVENTS:
        return
    with metrics._lock:
        metrics._events[name] = metrics._events.get(name, 0) + 1


@contextmanager
def limited(seconds):
    """Mark requests inside as cancelled by their own time limit."""
    token = _limit.set(time.monotonic() + seconds * 0.9)
    try:
        yield
    finally:
        _limit.reset(token)


async def measure(send, *, search=False, provider=None):
    """Await one physical request and count its outcome."""
    from . import attempt_ledger, model_health

    model_health.require_time()
    if attempt_ledger.enabled():
        inner = send
        send = lambda: attempt_ledger.dispatch(inner, provider, search)  # noqa: E731
    if _active.get() is None:
        return await send()
    began = time.monotonic()
    name = _stage.get() or ("grounded-search" if search else UNSTAGED)
    try:
        response = await send()
    except BaseException as exc:
        limit = _limit.get()
        expired = limit is not None and isinstance(exc, asyncio.CancelledError) and time.monotonic() >= limit
        record_call("timeout" if expired else exc, search=search, seconds=time.monotonic() - began, stage=name, provider=provider)
        raise
    record_call(getattr(response, "status_code", None), search=search, seconds=time.monotonic() - began,
                stage=name, provider=provider)
    return response
