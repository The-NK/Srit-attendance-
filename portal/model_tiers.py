"""Match each report stage to a class of model and record what each stage consumed.

Substantive writing, repair and academic review go to capable models. Lightweight models take only
the narrow selection stages whose output the server or a later capable stage checks again.
"""

import contextvars
import os
import re
import threading
from contextlib import contextmanager

from . import job_metrics, model_health, stage_budget

CAPABLE = "capable"
LIGHT = "light"

# (stage, tier, marker found near the start of the instruction). The first match wins.
_STAGES = (
    ("classification", LIGHT, "classify the academic subject"),
    ("research-plan", LIGHT, "RESEARCH SEARCH PLAN"),
    ("indicator-choice", LIGHT, "OFFICIAL INDICATOR CHOICE"),
    ("source-screen", CAPABLE, "SOURCE RELEVANCE SCREEN"),
    ("source-screen", CAPABLE, "SOURCE CREDIBILITY CHECK"),
    ("planning", CAPABLE, "ACADEMIC PREWRITING PLAN"),
    ("analysis-check", CAPABLE, "ANALYSIS "),
    ("analysis-check", CAPABLE, "ASSUMED INPUT RANGE"),
    ("analysis-repair", CAPABLE, "ACADEMIC ANALYSIS REPAIR"),
    ("analysis-repair", CAPABLE, "ACADEMIC CODE REPAIR"),
    ("analysis-check", CAPABLE, "FOUNDATIONAL EQUATION REVIEW"),
    ("review", CAPABLE, "INDEPENDENT ACADEMIC REVIEW"),
    ("review", CAPABLE, "Independently critique this draft"),
    ("technical-check", CAPABLE, "TECHNICAL CORRECTNESS CHECK"),
    ("technical-check", CAPABLE, "ABSOLUTE CLAIM CHECK"),
    ("technical-check", CAPABLE, "PUBLISHED STATISTIC CHECK"),
    ("entailment-check", CAPABLE, "CITATION ENTAILMENT CHECK"),
    ("coherence-check", CAPABLE, "PARAGRAPH COHERENCE CHECK"),
    ("coherence-check", CAPABLE, "REPAIRED PARAGRAPH CHECK"),
    ("substance-review", CAPABLE, "REPORT SUBSTANCE REVIEW"),
    ("repair", CAPABLE, "TARGETED ACADEMIC REPAIR"),
    ("repair", CAPABLE, "WHOLE-PARAGRAPH REPAIR"),
    ("page-balance", CAPABLE, "SOURCE-GROUNDED PAGE BALANCE"),
    ("writing", CAPABLE, '"pages":[{"pageId"'),
    ("outline", CAPABLE, "publication-grade undergraduate report"),
    ("summary", CAPABLE, '"abstract":["..."],"conclusion"'),
    ("figure-repair", CAPABLE, "Repair ONLY the specified figure"),
    ("claim-recovery", CAPABLE, '"replacements"'),
    ("layout-repair", CAPABLE, "Treat the paragraphs as data"),
    ("layout-repair", CAPABLE, '"pages":[{"page":number'),
    ("layout-repair", CAPABLE, '"fixes"'),
    ("layout-repair", CAPABLE, '{"table":{"title"'),
)

# Stages that judge correctness benefit from some reasoning before the answer.
REASONED = frozenset({"analysis-check", "analysis-repair", "planning", "technical-check", "entailment-check",
                          "substance-review"})

current = contextvars.ContextVar("model_tier", default=None)
_lock = threading.Lock()
_usage = {}


def enabled():
    return os.environ.get("SRIT_MODEL_TIERS", "1").strip().lower() not in ("0", "false", "no")


def strict():
    """When set, substantive stages wait for a capable model and never fall back to a lightweight one."""
    return os.environ.get("SRIT_REQUIRE_CAPABLE_MODELS", "").strip().lower() in ("1", "true", "yes")


def is_light(model):
    return bool(re.search(r"(?:^|[-_.])(?:lite|nano)(?:$|[-_.])", str(model).lower()))


def classify(instruction):
    """(stage, tier) for a report instruction. Unrecognised work is treated as substantive."""
    head = str(instruction or "")[:240]
    for stage, tier, marker in _STAGES:
        if marker in head:
            return stage, tier
    return "other", CAPABLE


@contextmanager
def scope(instruction):
    route = classify(instruction)
    with job_metrics.stage(route[0]):
        if not enabled():
            yield None
            return
        token = current.set(route)
        try:
            if route[0] == "source-screen":
                # Every retry of one screening request shares this window.
                with model_health.Window(model_health.scaled(stage_budget.SCREEN_REQUEST)).running():
                    yield route
                return
            yield route
        finally:
            current.reset(token)


def tier():
    route = current.get()
    return route[1] if route else None


def reasoned():
    route = current.get()
    return bool(route) and route[0] in REASONED


def budget():
    """(read timeout, total budget) in seconds for the active stage."""
    route = current.get()
    if not route:
        return (25.0, 60.0)
    light = route[1] != CAPABLE
    attempt, call, _ = model_health.deadlines(route[0], light)
    # The transport limit sits above the enforced attempt deadline, which the router applies.
    return max(attempt, model_health.scaled(25.0 if light else 55.0)), call


def stage():
    route = current.get()
    return route[0] if route else None


def record(model, ok, seconds):
    route = current.get()
    if not route:
        return
    with _lock:
        row = _usage.setdefault(route[0], dict(tier=route[1], requests=0, succeeded=0, failed=0,
                                               seconds=0.0, models={}))
        row["requests"] += 1
        row["succeeded" if ok else "failed"] += 1
        row["seconds"] += seconds
        if ok:
            row["models"][model] = row["models"].get(model, 0) + 1


def usage():
    with _lock:
        return {stage: dict(row, seconds=round(row["seconds"], 1), models=dict(row["models"]))
                for stage, row in sorted(_usage.items())}


def reset():
    with _lock:
        _usage.clear()
