"""Memory bounds for report generation on a small single-process host."""
import asyncio
import contextvars
import functools
import os
import threading


def setting(name, default, most):
    try:
        return max(1, min(most, int(os.getenv(name, default))))
    except ValueError:
        return default


# Each running generation holds its plan, checkpoints and rendered files until it ends. At 0.1 CPU
# four 24-page renders already take most of the 180 s a render may wait for its slot.
ACTIVE_JOBS = setting("ASSIGNMENT_ACTIVE_JOBS", 4, 64)
# Further generations wait their turn here without starting any work.
QUEUED_JOBS = setting("ASSIGNMENT_QUEUED_JOBS", 12, 64)
QUEUE_WAIT = 600  # seconds
# Photos make every held copy of a report tens of megabytes.
PHOTO_BYTES = 6 * 1024 * 1024
# Finished jobs that carry inline page images.
INLINE_BYTES = 48 * 1024 * 1024


def photo_bytes(files):
    total = 0
    for f in files or ():
        try:
            total += os.path.getsize(f.get("storedPath") or "")
        except OSError:
            pass
    return total


def admits(active, weight, limit):
    """Whether one more generation fits beside `active`, the photo weight of each running one."""
    if len(active) >= limit:
        return False
    return not active or not weight or sum(active) + weight <= PHOTO_BYTES


def inline_size(result):
    variants = result.get("variants") if isinstance(result, dict) else None
    if not isinstance(variants, dict):
        return 0
    return sum(len(v.get("pdf") or "") + sum(map(len, v.get("pages") or ()))
               for v in variants.values() if isinstance(v, dict))


def excess(jobs, limit):
    """Ids of the oldest finished jobs whose inline pages exceed `limit` in total."""
    kept, dropped = 0, []
    for jid, job in sorted(jobs.items(), key=lambda kv: -float(kv[1].get("updatedAt", 0))):
        size = inline_size(job.get("result"))
        if not size:
            continue
        if kept and kept + size > limit:
            dropped.append(jid)
        else:
            kept += size
    return dropped


# Rendered files kept on disk. The oldest renders of other drafts go first.
RENDER_DISK_BYTES = setting("ASSIGNMENT_RENDER_DISK_MB", 1024, 1 << 20) * 1024 * 1024

# One uploaded image is decoded at a time, whichever thread asks.
_decoding = threading.RLock()


def one_decode(fn):
    @functools.wraps(fn)
    def wrapped(*args, **kwargs):
        with _decoding:
            return fn(*args, **kwargs)
    return wrapped


# Set on work that was stopped only because a sibling failed.
_abandoned = contextvars.ContextVar("abandoned", default=None)


def abandoned():
    """Whether this cancellation came from a failed sibling and says nothing about the provider."""
    return any(flag for flag in _abandoned.get() or ())


async def gather(*work):
    """asyncio.gather that stops the remaining work when any of it fails."""
    flag = []
    token = _abandoned.set((*(_abandoned.get() or ()), flag))
    try:
        tasks = [asyncio.ensure_future(w) for w in work]
    finally:
        _abandoned.reset(token)
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        if not asyncio.current_task().cancelling():
            flag.append(True)  # An outer deadline still counts against the provider.
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
