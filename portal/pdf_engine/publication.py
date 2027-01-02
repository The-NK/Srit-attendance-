"""Guards between an approved review and what a student can later read back."""

import asyncio
import contextvars
import hashlib
import hmac
import json
import threading
from contextlib import contextmanager

# Called with the revision this job is about to write, so a duplicate click can join it.
publishing = contextvars.ContextVar("publishing_revision", default=None)
# Renders stored by a submission whose result has not been delivered.
_stored = contextvars.ContextVar("stored_renders", default=None)


class Withdrawn(Exception):
    """The publisher lost the right to publish."""


def _mac(review, contract, owner, draft):
    from portal.auth import _signing_secret

    held = review.get("claimMap")
    bound = [str(held.get("signature"))] if isinstance(held, dict) else []
    body = json.dumps([*bound, owner, draft, contract.get("signature"), review.get("status"), review.get("version"),
                       review.get("contentHash"), review.get("reviewedSections"), review.get("totalSections"),
                       len(review.get("findings") or [])], ensure_ascii=False)
    return hmac.new(_signing_secret(), b"assignment-review-v1\0" + body.encode("utf-8"), hashlib.sha256).hexdigest()


def required():
    """Whether generated content must pass the independent V15 review."""
    from . import academic_plan

    return academic_plan.enabled()


def reviewable(plan):
    from . import evidence

    contract = evidence.trusted(plan.get("evidenceContract")) if isinstance(plan, dict) else None
    return (contract or {}).get("academicVersion") == 15


def approves(review, content_hash):
    return (isinstance(review, dict) and review.get("status") == "passed"
            and review.get("contentHash") == content_hash and not review.get("unresolved"))


def seal(plan, review, owner, draft):
    """Bind a server-issued approval to this owner, draft, evidence and content."""
    if isinstance(plan.get("independentReview"), dict):
        record = {k: v for k, v in plan["independentReview"].items() if k != "seal"}
        record["seal"] = _mac(record, plan.get("evidenceContract") or {}, owner, draft)
        plan["independentReview"] = record
    return review


def sealed(plan, owner, draft):
    record = plan.get("independentReview")
    if not isinstance(record, dict) or not isinstance(record.get("seal"), str):
        return False
    try:
        from .claim_export_check import intact

        return hmac.compare_digest(record["seal"], _mac(record, plan.get("evidenceContract") or {}, owner, draft)) \
            and intact(plan)
    except (TypeError, ValueError):
        return False


def announce(revision):
    hook = publishing.get()
    if hook is not None:
        hook(revision)


async def publish(store, publisher, **kwargs):
    """Store renders off the event loop. Cancellation or takeover withdraws them before they appear.

    Inside `delivery` the draft's previous render stays until the result is delivered.
    """
    from . import cache, checkpoints

    lock, revoked = threading.Lock(), []
    held = _stored.get()
    if held is not None:
        kwargs["keep_previous"] = True

    @contextmanager
    def guard():
        with lock:
            if revoked or (isinstance(publisher, checkpoints.Job) and not publisher.active()):
                raise Withdrawn()
            yield

    work = asyncio.ensure_future(asyncio.to_thread(store, guard=guard, **kwargs))
    try:
        stored = await asyncio.shield(work)
        if held is not None:
            held.append(stored)
        return stored
    except asyncio.CancelledError:
        with lock:
            revoked.append(True)
        # The writer thread cannot be stopped, so wait for it even through repeated cancellation.
        while not work.done():
            try:
                await asyncio.wait([work])
            except asyncio.CancelledError:
                pass
        if not work.cancelled() and work.exception() is None:
            cache.withdraw(work.result()["renderId"])
        raise


@contextmanager
def delivery():
    """Replace a draft's render only when the submission delivers its result.

    Any failure or cancellation before then withdraws the new render and keeps the previous one.
    """
    from . import cache

    held = []
    token = _stored.set(held)
    try:
        yield
    except BaseException:
        for stored in held:
            cache.withdraw(stored["renderId"])
        raise
    else:
        if held:
            cache.supersede_older(held[-1])
    finally:
        _stored.reset(token)
