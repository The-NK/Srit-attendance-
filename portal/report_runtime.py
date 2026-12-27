"""Bounded execution for assignment rendering, shared by all event loops."""

from __future__ import annotations

import asyncio
import contextvars
import functools
import os
import threading

from fastapi import HTTPException


def _limit():
    try:
        return max(1, min(8, int(os.getenv("ASSIGNMENT_RENDER_CONCURRENCY", "1"))))
    except ValueError:
        return 1


_limit_value = _limit()
_slots = threading.BoundedSemaphore(_limit_value)
_lock = threading.Lock()
_waiting = 0
MAX_WAITING = 32


async def run_render(fn, *args, progress=None, **kwargs):
    """Run CPU-heavy report work off the event loop with bounded concurrency.

    A canceled caller cannot release the slot while its worker thread is still
    running. The worker releases it only when the underlying work finishes.
    """
    global _waiting
    acquired = _slots.acquire(blocking=False)
    if not acquired:
        with _lock:
            if _waiting >= MAX_WAITING:
                raise HTTPException(
                    status_code=503,
                    detail="Several reports are being rendered. Please retry shortly.",
                )
            _waiting += 1
        try:
            if callable(progress):
                progress("Waiting for another report to finish rendering…")
            loop = asyncio.get_running_loop()
            deadline = loop.time() + 180
            while not acquired:
                await asyncio.sleep(0.05)
                acquired = _slots.acquire(blocking=False)
                if not acquired and loop.time() > deadline:
                    raise HTTPException(
                        status_code=503,
                        detail="Report rendering is busy. Your saved work can be resumed; please retry.",
                    )
        finally:
            with _lock:
                _waiting -= 1

    loop = asyncio.get_running_loop()
    context = contextvars.copy_context()
    call = functools.partial(context.run, functools.partial(fn, *args, **kwargs))

    def worker():
        try:
            return call()
        finally:
            _slots.release()

    try:
        future = loop.run_in_executor(None, worker)
    except BaseException:
        _slots.release()
        raise

    def consume(f):
        if not f.cancelled():
            f.exception()

    future.add_done_callback(consume)
    return await asyncio.shield(future)
