"""Stop a capped run early when the mandatory calls still ahead cannot fit the physical attempt cap.

Each figure is a lower bound: one call for the step about to start, one for an outline still to be
written, one per unwritten page batch and one for the independent review. A later step with any
saved work in the job counts as free, so a run that saved work could finish is never refused.
Without a cap nothing is inspected or changed.
"""
from portal import attempt_ledger

from . import checkpoints

def _saved(job):
    data = getattr(job, "data", None)
    return [k for k in list(data) if isinstance(k, str)] if isinstance(data, dict) else []


def _require(needed):
    from portal.ai_provider import AIProviderError

    try:
        attempt_ledger.require(needed)
    except AIProviderError as exc:
        error = ValueError(exc.message)
        error.provider_failure = True
        error.provider_code = exc.code
        raise error from None


def _review(saved, reviewed):
    return 1 if reviewed and not any(k.startswith("independent-review-") for k in saved) else 0


def ahead(pages, reviewed, planning=False):
    """Refuse before an uncached planning or outline call that the cap cannot carry to the end."""
    if not attempt_ledger.enabled():
        return
    saved = _saved(checkpoints.current.get())
    needed = 1 + _review(saved, reviewed)
    if planning and not any(k.startswith("checked-outline:") for k in saved):
        needed += 1
    if not any(k.startswith("sections[") for k in saved):
        needed += -(-pages // 2)
    _require(needed)


def planning_call(call, pages):
    """`call` for academic planning, checked before each request it would send."""
    if not attempt_ledger.enabled():
        return call

    async def checked(*args, **kwargs):
        ahead(pages, True, planning=True)
        return await call(*args, **kwargs)
    return checked


def writing(keys, reviewed):
    """Refuse before page writing when the uncached batches in `keys` cannot fit.

    `keys` pairs each batch's section checkpoint with its cached reply checkpoint.
    """
    if not attempt_ledger.enabled():
        return
    job = checkpoints.current.get()
    missing = sum(1 for pair in keys if job is None or all(job.get(k) is None for k in pair))
    if missing:
        _require(missing + _review(_saved(job), reviewed))
