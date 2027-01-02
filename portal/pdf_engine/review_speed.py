"""Bounded concurrency, in-flight coalescing and reuse keys for independent review work."""

import asyncio
import contextvars
import copy
import os
from contextlib import contextmanager

from portal import model_tiers
from . import checkpoints

POLICY = 1
DEFAULT_CONCURRENCY = 3
MAX_CONCURRENCY = 4  # The provider's smallest default limit.

_scope = contextvars.ContextVar("review_speed", default=None)


def concurrency():
    """How many independent review calls may overlap.

    The provider budget checks before a call and records after it, so overlapping calls could
    overshoot a configured limit. With a limit set, newly overlapped work stays serial.
    """
    if any(os.environ.get(name, "").strip() for name in ("SRIT_MAX_PROVIDER_CALLS", "SRIT_MAX_PROVIDER_TOKENS")):
        return 1
    try:
        value = int(os.environ.get("SRIT_REVIEW_CONCURRENCY", "").strip() or DEFAULT_CONCURRENCY)
    except ValueError:
        value = DEFAULT_CONCURRENCY
    return max(1, min(MAX_CONCURRENCY, value))


HEADROOM = 12  # Calls kept in reserve before overlapping work under a call budget turns serial.


def configured():
    try:
        value = int(os.environ.get("SRIT_REVIEW_CONCURRENCY", "").strip() or DEFAULT_CONCURRENCY)
    except ValueError:
        value = DEFAULT_CONCURRENCY
    return max(1, min(MAX_CONCURRENCY, value))


def headroom():
    """Whether a call budget leaves room for overlapping calls without overshooting it."""
    if os.environ.get("SRIT_MAX_PROVIDER_TOKENS", "").strip():
        return False
    from portal import providers

    left = providers.BUDGET.remaining().get("callsRemaining")
    return left is None or left > HEADROOM


def policy():
    """Verdicts reached under a looser model policy are not reused under a stricter one."""
    return dict(version=POLICY, tiers=model_tiers.enabled(), capableOnly=model_tiers.strict())


def key(prefix, *, content, source, criterion, **extra):
    return f"{prefix}:" + checkpoints.digest(dict(
        content=content, source=source, criterion=criterion, policy=policy(), **extra,
    ))


class _Scope:
    def __init__(self):
        from . import reliability

        self.limit = concurrency()
        self.guarded = False
        if self.limit <= 1 and reliability.active() and configured() > 1 and headroom():
            self.limit, self.guarded = configured(), True
        self.single = None
        self.gate = None
        self.loop = None
        self.memo = {}
        self.flying = {}
        self.outage = None

    def semaphore(self):
        loop = asyncio.get_running_loop()
        if self.loop is not loop:
            self.gate, self.loop = asyncio.Semaphore(self.limit), loop
            self.single = asyncio.Semaphore(1)
        return self.gate


@contextmanager
def scope(call):
    """One review run: a shared call limit and a private memo of validated verdicts."""
    state = _Scope()
    token = _scope.set(state)

    async def limited(prompt, payload):
        try:
            if state.limit <= 1:
                return await call(prompt, payload)
            async with state.semaphore():
                if state.guarded and not headroom():
                    async with state.single:  # Near the limit, calls go one at a time.
                        return await call(prompt, payload)
                return await call(prompt, payload)
        except Exception as exc:
            if outage(exc):
                state.outage = exc
            raise

    try:
        yield limited
    finally:
        _scope.reset(token)


def outage(exc):
    """Whether the provider could not serve a request. An unusable answer is not an outage."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if getattr(exc, "provider_failure", False):
            return getattr(exc, "provider_code", "") != "AI_INVALID_SCHEMA"
        exc = exc.__cause__
    return False


def raise_outage(exc):
    """Let a provider outage end the run, so that it never spends a correction attempt."""
    if outage(exc):
        raise exc


def tagged(error, cause):
    """Carry the provider failure behind ``cause`` onto ``error``, keeping its type."""
    seen = set()
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        if getattr(cause, "provider_failure", False):
            if outage(cause):
                error.provider_failure = True
                error.provider_code = getattr(cause, "provider_code", "") or ""
            break
        cause = cause.__cause__
    return error


def first_failure(results):
    """Raise the earliest failure, preferring a provider outage so that it is not hidden."""
    failures = [r for r in results if isinstance(r, BaseException)]
    if failures:
        raise next((r for r in failures if outage(r)), failures[0])


def seen_outage():
    state = _scope.get()
    return state.outage if state else None


def forget_outage():
    state = _scope.get()
    if state:
        state.outage = None


async def once(name, make):
    """Share one in-flight or finished result for ``name`` within this review run."""
    state = _scope.get()
    if state is None:
        return await make()
    if name in state.memo:
        return copy.deepcopy(state.memo[name])
    flying = state.flying.get(name)
    if flying is not None:
        return copy.deepcopy(await asyncio.shield(flying))
    future = state.flying[name] = asyncio.get_running_loop().create_future()
    try:
        result = await make()
    except BaseException as exc:
        future.set_exception(exc if isinstance(exc, Exception) else asyncio.CancelledError())
        future.exception()
        raise
    finally:
        state.flying.pop(name, None)
    state.memo[name] = copy.deepcopy(result)
    future.set_result(result)
    return result


def parallel():
    state = _scope.get()
    return (state.limit if state else concurrency()) > 1


def memo():
    state = _scope.get()
    return state.memo if state else None


async def together(thunks, limit=None):
    """Run independent coroutines and return their results in order.

    After a failure no further work starts. Work already in flight finishes, because cancelling
    a provider request marks that model unhealthy. A provider outage, or else the earliest failure in input order, is raised.
    """
    thunks = list(thunks)
    if limit is None:
        state = _scope.get()
        limit = state.limit if state else concurrency()
    if limit <= 1 or len(thunks) <= 1:
        return [await thunk() for thunk in thunks]
    gate = asyncio.Semaphore(limit)
    failed = []

    async def one(thunk):
        async with gate:
            if failed:
                return None
            try:
                return await thunk()
            except Exception:
                failed.append(True)
                raise

    results = await asyncio.gather(*(one(t) for t in thunks), return_exceptions=True)
    first_failure(results)
    return results


def save_many(job, entries):
    """Persist several validated entries with one checkpoint write."""
    if job is None or not entries:
        return
    if not isinstance(job, checkpoints.Job):
        for name, value in entries.items():
            job.put(name, value)
        return
    packed = {name: checkpoints.pack(value) for name, value in entries.items()}
    with job.lock:
        if job.closed:
            return
        previous = job.data
        job.data = dict(previous, **{name: [checkpoints.digest(v), v] for name, v in packed.items()})
        try:
            job.save()
        except BaseException:
            job.data = previous
            raise


def recall(name):
    """A validated verdict from this review run or this job's private checkpoint."""
    held = memo()
    if held is not None and name in held:
        return copy.deepcopy(held[name])
    job = checkpoints.current.get()
    return job.get(name) if job is not None else None


def remember(entries):
    held = memo()
    if held is not None:
        held.update(copy.deepcopy(entries))
    save_many(checkpoints.current.get(), entries)
