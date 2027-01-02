"""The systemic reliability policy of a report: one marker that enables its checks together.

New reports carry the marker in their signed contract. Drafts saved earlier adopt it on resume.
"""

import contextvars
from contextlib import contextmanager

VERSION = 1
FIELD = "reliability"

_active = contextvars.ContextVar("reliability_policy", default=False)


def enabled_for(contract):
    from . import entailment, paragraph_repair

    return (isinstance(contract, dict) and contract.get(FIELD) == VERSION
            and entailment.enabled_for(contract) and paragraph_repair.active(contract))


def for_plan(plan):
    from . import evidence

    return enabled_for(evidence.trusted((plan or {}).get("evidenceContract")))


def adopt(plan):
    """Bring a saved draft under this policy, keeping its content and evidence."""
    from . import entailment, evidence, paragraph_repair

    contract = evidence.trusted((plan or {}).get("evidenceContract"))
    if not contract or contract.get(FIELD) == VERSION:
        return plan
    if entailment.enabled_for(contract) and paragraph_repair.active(contract):
        plan["evidenceContract"] = evidence.seal(dict(contract, **{FIELD: VERSION}))
    return plan


def active():
    return _active.get()


@contextmanager
def scope(contract):
    token = _active.set(enabled_for(contract))
    try:
        yield _active.get()
    finally:
        _active.reset(token)
