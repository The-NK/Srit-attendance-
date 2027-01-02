"""Per-stage latency and call budget for one report job.

Figures are for a 9-page report and were set from the measured live runs recorded in
docs/live-verification-v15/accelerated/final-readiness.md. Stages that grow with the report
scale with its length. Going over budget never skips a check: it stops further model repair
rounds, so the run moves to its final cleanup.
"""

import os

BASE_PAGES = 9

# stage: (successful calls, wall seconds, scales with length)
BUDGET = {
    "classification": (2, 10, False),
    "research-plan": (2, 10, False),
    "indicator-choice": (2, 10, False),
    "academic-discovery": (0, 30, False),
    "research-expansion": (0, 60, False),
    "source-screen": (4, 45, False),
    "planning": (3, 90, False),
    "analysis-check": (5, 20, False),
    "analysis-repair": (3, 15, False),
    "outline": (2, 15, False),
    "writing": (8, 40, True),
    "summary": (3, 20, False),
    "figure-repair": (3, 20, True),
    "claim-recovery": (3, 20, True),
    "layout-repair": (4, 30, True),
    "entailment-check": (8, 30, True),
    "review": (10, 60, True),
    "technical-check": (8, 25, True),
    "coherence-check": (8, 15, True),
    "substance-review": (5, 12, False),
    "repair": (10, 30, True),
    "page-balance": (4, 15, True),
    "review-render": (0, 40, True),
    "independent-review": (0, 150, True),
}
REVIEW_STAGES = ("entailment-check", "review", "technical-check", "coherence-check", "substance-review",
                 "repair", "page-balance")
TOTAL_CALLS = 70
TOTAL_SECONDS = 300
REVIEW_CALLS = 45


def scale(pages):
    try:
        pages = int(pages)
    except (TypeError, ValueError):
        pages = BASE_PAGES
    return max(1.0, pages / BASE_PAGES)


def limits(pages=BASE_PAGES):
    factor = scale(pages)
    return {stage: dict(calls=round(calls * (factor if grows else 1)),
                        seconds=round(seconds * (factor if grows else 1)))
            for stage, (calls, seconds, grows) in BUDGET.items()}


# Slowest ordinary successful call per stage, in seconds, from live 9-page runs. Planning allows the
# ~60 s that long plans take. Two 27-31 s source screens came from a model that hung on its next call,
# so they do not set the source-screen figure. Analysis repair allows for longer code repairs, and
# stages without measurements are assumed to need up to 25 s.
MEASURED = {
    "classification": 1, "research-plan": 1, "indicator-choice": 2, "source-screen": 10,
    "planning": 60, "analysis-check": 7, "analysis-repair": 20, "outline": 5, "writing": 8,
    "claim-recovery": 2, "entailment-check": 27, "review": 26, "technical-check": 12,
    "coherence-check": 2, "substance-review": 2, "repair": 4, "page-balance": 2,
}
# Stages whose calls are known to be short enough for a tighter attempt than their budget suggests.
_ATTEMPT = {"source-screen": 20, "outline": 20}
_CALL = {"source-screen": 70}
MAX_CALL = 120
# Wall seconds for every retry of one source-screen request, and for all screening in one expansion.
SCREEN_REQUEST = 100
SCREEN_TOTAL = 120


def deadlines(stage, light=False):
    """(attempt, call, reserve) seconds for one model request of a stage.

    `attempt` bounds one model while another can still answer, `call` bounds the whole request and
    `reserve` is the time kept back for the next model. Stages outside the table keep the widest limits.
    """
    if stage not in BUDGET:
        return (25.0, 60.0, 10.0) if light else (55.0, float(MAX_CALL), 15.0)
    _, seconds, _ = BUDGET[stage]
    floor, ceiling, longest = (10, 20, 60) if light else (15, 65, MAX_CALL)
    attempt = _ATTEMPT.get(stage) or max(min(max(seconds * 0.75, floor), 40), MEASURED.get(stage, 25) * 1.1)
    attempt = float(round(min(attempt, ceiling)))
    reserve = float(min(20, max(8, round(attempt * 0.5))))
    call = _CALL.get(stage) or max(seconds, attempt * 2 + reserve)
    return attempt, float(min(call, longest)), reserve


def _ok(row):
    return int(((row or {}).get("calls") or {}).get("byStatus", {}).get("ok", 0))


def review_limit(pages=BASE_PAGES):
    raw = os.environ.get("SRIT_REVIEW_CALL_BUDGET", "").strip()
    return int(raw) if raw.isdigit() else round(REVIEW_CALLS * scale(pages))


def review_spent(snapshot):
    stages = (snapshot or {}).get("stages") or {}
    return sum(_ok(stages.get(s)) for s in REVIEW_STAGES)


def review_exhausted(pages=BASE_PAGES, snapshot=None):
    """Whether this job has used its review budget for model repairs."""
    if snapshot is None:
        from . import job_metrics

        metrics = job_metrics.current()
        if metrics is None:
            return False
        snapshot = metrics.snapshot()
    return review_spent(snapshot) >= review_limit(pages)


def assess(snapshot, pages=BASE_PAGES):
    """Measured use of every stage against its budget."""
    stages = (snapshot or {}).get("stages") or {}
    allowed = limits(pages)
    rows, over = {}, []
    for stage, row in sorted(stages.items()):
        calls, seconds = _ok(row), float(row.get("wallSeconds") or 0)
        limit = allowed.get(stage)
        entry = dict(calls=calls, seconds=round(seconds, 1))
        if limit:
            entry.update(callBudget=limit["calls"], secondsBudget=limit["seconds"])
            exceeded = [name for name, hit in (("calls", limit["calls"] and calls > limit["calls"]),
                                               ("seconds", seconds > limit["seconds"])) if hit]
            if exceeded:
                entry["over"] = exceeded
                over.append(stage)
        rows[stage] = entry
    factor = scale(pages)
    calls, seconds = _ok(snapshot), float((snapshot or {}).get("wallSeconds") or 0)
    total = dict(calls=calls, callBudget=round(TOTAL_CALLS * factor), seconds=round(seconds, 1),
                 secondsBudget=round(TOTAL_SECONDS * factor), reviewCalls=review_spent(snapshot),
                 reviewCallBudget=review_limit(pages))
    return dict(total=total, stages=rows, over=over,
                within=not over and calls <= total["callBudget"] and seconds <= total["secondsBudget"])
