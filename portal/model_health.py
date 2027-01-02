"""Enforced stage deadlines and recent model health for report requests.

Health only reorders models that a router already found eligible. It never adds a model, so a
substantive stage cannot reach a lightweight or paid model through it. No speculative duplicate
requests are sent: free quota is scarce, and the next model is tried only after one has failed.
"""

import asyncio
import contextvars
import time
from collections import deque
from contextlib import contextmanager

from . import stage_budget

# Multiplies every enforced duration. Tests shrink it to replay real timings quickly.
SCALE = 1.0

HALF_LIFE = 240.0
TIMEOUT_COST = 1.0
FAILURE_COST = 0.5
MAX_PENALTY = 3.0
RECOVERY = 0.6          # Share of the penalty left after a success.
DEMOTED, RECOVERING = 0.7, 0.25
MEMORY = 900.0
SLOW_RATIO = 2.5        # Times slower than the fastest peer before a model counts as slow.
SLOWER_RATIO = 1.6      # Times slower before a faster healthy peer is preferred.
MIN_GAP = 3.0           # Differences below this many seconds do not reorder models.
PROBE_EVERY = 8         # A recovering model is tried first once in this many requests.

HEALTHY, SLOWER, WARMING, POOR = 0, 1, 2, 3

# Shared end of every provider request made inside one scope.
_window = contextvars.ContextVar("model_deadline_window", default=None)
# Mutable record of the provider request in progress.
_request = contextvars.ContextVar("model_deadline_request", default=None)


def scaled(seconds):
    return seconds * SCALE


def deadlines(stage, light=False):
    return tuple(scaled(v) for v in stage_budget.deadlines(stage, light))


def attempt(stage, remaining, fallback, light=False, earlier=0):
    """Seconds one model may take out of `remaining`, or None when it may use all of it."""
    if not fallback:
        return None
    limit, _, reserve = deadlines(stage, light)
    if earlier:
        # A model has already stalled on this request, so reach the next one sooner.
        limit = max(reserve, limit * 0.7)
    limit = min(limit, remaining - reserve)
    if limit < reserve:
        # Too little is left for two useful attempts; one full attempt is the better use of quota.
        return None
    return limit


def primary_share(stage, total, light=False):
    """Time the primary provider gets while a fallback provider waits behind it."""
    limit, _, reserve = deadlines(stage, light)
    wanted = min(limit * 1.7 + reserve, total - reserve * 1.5)
    return max(total * 0.6, min(wanted, total * 0.75))


def outage(message="AI generation timed out."):
    error = ValueError(message)
    error.provider_failure = True
    error.provider_code = "AI_TIMEOUT"
    return error


class Window:
    """Time shared by several requests. Only time spent inside them is charged."""

    def __init__(self, seconds):
        self.left = seconds
        self.ends = None

    def remaining(self):
        return self.left if self.ends is None else self.ends - time.monotonic()

    @contextmanager
    def running(self):
        began = time.monotonic()
        outer = _window.get()
        self.ends = began + self.left
        if outer is not None and outer.ends is not None:
            self.ends = min(self.ends, outer.ends)
        token = _window.set(self)
        try:
            yield self
        finally:
            _window.reset(token)
            self.ends = None
            self.left = max(0.0, self.left - (time.monotonic() - began))


def window_left():
    window = _window.get()
    return None if window is None or window.ends is None else window.remaining()


def least_useful(stage="source-screen"):
    return deadlines(stage)[2]


def may_retry(delay):
    """Whether waiting `delay` seconds still leaves a useful attempt inside the shared window."""
    left = window_left()
    return left is None or left - delay >= least_useful()


@contextmanager
def request(end, cap=float("inf")):
    state = dict(end=end, cap=cap, timeouts=0)
    token = _request.set(state)
    try:
        yield state
    finally:
        state["closed"] = True  # Work left behind by this request may not send.
        _request.reset(token)


def current_request():
    return _request.get()


def require_time():
    """Refuse to start a send once the enclosing deadline has passed or its caller has given up."""
    state = _request.get()
    if state is not None and (state.get("closed") or time.monotonic() >= state["end"]):
        raise TimeoutError("Request deadline passed")
    left = window_left()
    if state is not None and left is not None and left <= 0:
        raise TimeoutError("Request deadline passed")


def note_timeout():
    state = _request.get()
    if state is not None:
        state["timeouts"] += 1


async def bounded(awaitable, seconds):
    return await asyncio.wait_for(awaitable, max(0.0, seconds))


class _Record:
    __slots__ = ("penalty", "at", "samples", "timeouts", "failures", "successes", "skipped")

    def __init__(self):
        self.penalty, self.at = 0.0, 0.0
        self.samples = deque(maxlen=6)
        self.timeouts = self.failures = self.successes = self.skipped = 0


class Tracker:
    """Recent latency, timeouts and failures per model, held in bounded memory."""

    def __init__(self):
        self.records = {}

    def _get(self, model):
        row = self.records.get(model)
        if row is None:
            if len(self.records) >= 64:
                self.records.pop(next(iter(self.records)))
            row = self.records[model] = _Record()
        return row

    def penalty(self, model, now=None):
        row = self.records.get(model)
        if row is None or not row.penalty:
            return 0.0
        now = time.monotonic() if now is None else now
        return row.penalty * 0.5 ** (max(0.0, now - row.at) / scaled(HALF_LIFE))

    def _charge(self, model, cost):
        now = time.monotonic()
        row = self._get(model)
        row.penalty, row.at = min(MAX_PENALTY, self.penalty(model, now) + cost), now
        return row

    def timeout(self, model):
        self._charge(model, TIMEOUT_COST).timeouts += 1

    def failure(self, model):
        self._charge(model, FAILURE_COST).failures += 1

    def success(self, model, stage, seconds):
        now = time.monotonic()
        row = self._get(model)
        row.penalty, row.at = self.penalty(model, now) * RECOVERY, now
        row.successes += 1
        row.skipped = 0
        limit = deadlines(stage)[0]
        # Latency relative to the stage's limit, so that samples from different stages compare.
        row.samples.append((now, seconds / limit, seconds))
        if seconds >= limit * 0.75:
            self._charge(model, FAILURE_COST)

    def latency(self, model, now=None):
        """(relative, absolute, samples) of recent successes, or None."""
        row = self.records.get(model)
        if row is None:
            return None
        now = time.monotonic() if now is None else now
        recent = [s for s in row.samples if now - s[0] < scaled(MEMORY)]
        if not recent:
            return None
        relative = absolute = None
        for _, r, a in recent:
            relative = r if relative is None else relative * 0.5 + r * 0.5
            absolute = a if absolute is None else absolute * 0.5 + a * 0.5
        return relative, absolute, len(recent)

    def levels(self, peers, now=None, advance=False):
        """Rank of each model among peers of one class; lower is preferred."""
        now = time.monotonic() if now is None else now
        peers = list(peers)
        speeds = {m: self.latency(m, now) for m in peers}
        out = {}
        for m in peers:
            cost = self.penalty(m, now)
            level = POOR if cost >= DEMOTED else WARMING if cost >= RECOVERING else HEALTHY
            mine = speeds[m]
            others = [s for o, s in speeds.items() if o != m and s and self.penalty(o, now) < DEMOTED]
            if mine and others:
                best = min(others, key=lambda s: s[0])
                ratio = mine[0] / max(best[0], 1e-6)
                gap = mine[1] * (1 - 1 / ratio) if ratio > 1 else 0.0
                if gap >= scaled(MIN_GAP):
                    if ratio >= SLOW_RATIO and (mine[2] >= 2 or mine[0] >= 0.4):
                        level = max(level, WARMING)
                    elif ratio >= SLOWER_RATIO and mine[2] >= 2 and best[2] >= 2:
                        level = max(level, SLOWER)
            out[m] = level
        if advance:
            for m in peers:
                if out[m] == WARMING and any(v < WARMING for v in out.values()):
                    row = self.records[m]
                    row.skipped += 1
                    if row.skipped >= PROBE_EVERY:
                        # Let a recovering model show whether it has improved.
                        row.skipped = 0
                        out[m] = HEALTHY - 1
                        break
        return out

    def snapshot(self):
        now = time.monotonic()
        rows = {}
        for m, row in self.records.items():
            speed = self.latency(m, now)
            rows[m] = dict(penalty=round(self.penalty(m, now), 2), timeouts=row.timeouts,
                           failures=row.failures, successes=row.successes,
                           latency=round(speed[1], 2) if speed else None)
        return rows
