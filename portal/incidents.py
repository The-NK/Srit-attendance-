"""Private, bounded incident timelines for report generation.

Every stored value passes a fixed allowlist or is a bounded number. Free text, prompts, titles,
draft and job IDs, content digests and file paths have no field to enter. The owner ID lives only
in a private column used for access control and is never returned.
Recording functions never raise into generation.
"""

import asyncio
import contextvars
import functools
import json
import logging
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import weakref
from contextlib import contextmanager

from . import db, job_metrics
from .reliability import classify, new_reference

log = logging.getLogger("srit-portal.incidents")

RETENTION_SECONDS = 72 * 3600
MAX_INCIDENTS = 500
MAX_PER_OWNER = 20
MAX_EVENTS = 60
MAX_MINOR_EVENTS = 30
MAX_RECORD_BYTES = 32 * 1024
MAX_LISTED = 20
WORKER_EPOCH = secrets.token_hex(6)

_REFERENCE = re.compile(r"[0-9a-f]{12,32}")
_HEX = re.compile(r"[0-9a-f]{7,40}")
_VERSION = re.compile(r"v?[0-9]{1,3}(?:\.[0-9]{1,3}){0,2}(?:-[a-z]{1,16}){0,4}")
_HTTP = re.compile(r"HTTP_[45][0-9]{2}")
_current = contextvars.ContextVar("incident_timeline", default=None)


def _words(text):
    return frozenset(text.split())


CODES = _words("""
OK CANCELLED OTHER INTERNAL_ERROR INVALID_INPUT DATA_CONFLICT DATABASE_UNAVAILABLE FILE_UNAVAILABLE
TIMEOUT CONNECTION_FAILED STORAGE_UNAVAILABLE INVALID_DATA OPERATION_IN_PROGRESS UNSAFE_FILE_PATH
RECOVERY_EXHAUSTED ACADEMIC_REVIEW_TIMEOUT ACADEMIC_VERIFICATION_INCOMPLETE GENERATED_CODE_REPAIR_INCOMPLETE
PERFORMANCE_EVIDENCE_REQUIRED MEASUREMENT_EVIDENCE_REQUIRED PDF_EXPORT_INCOMPLETE PDF_PREVIEW_FAILED
TEMPLATE_FIELD_OVERFLOW WORD_EXPORT_FAILED
PROVIDER_LIMIT PROVIDER_TIMEOUT PROVIDER_UNAVAILABLE PROVIDER_RESPONSE_INVALID
AI_BAD_REQUEST AI_BUDGET_EXCEEDED AI_CIRCUIT_OPEN AI_EMPTY AI_ERROR AI_HIGH_DEMAND AI_INVALID_SCHEMA
AI_KEY_MISSING AI_NETWORK AI_PERMISSION AI_QUEUE_BUSY AI_QUEUE_TIMEOUT AI_RATE_LIMIT AI_TIMEOUT
AI_UNAVAILABLE AI_UPSTREAM_ERROR
""")
CATEGORIES = frozenset({"recoverable", "retryable", "invalid-input", "unauthorized", "permanently blocked", "none"})
CLASSES = _words("transport quota invalid_response academic rendering other")
CAUSES = _words("invalid_generation missing_evidence repairable_layout renderer_crash code_defect "
                "reviewer_inconsistency malformed_output transport provider_quota local_budget invalid_input "
                "storage cancellation unknown")
DISPOSITIONS = _words("saved recoverable canceled superseded withheld none")
ACTIONS = _words("generate rerender word-export other")
MODES = _words("background direct other")
PHASES = _words("prepare research planning writing verification rendering layout-repair claim-repair "
                "review publishing word-export other")
STAGES = _words("""
unstaged other pipeline-pass independent-review grounded-search research-expansion academic-discovery
classification research-plan indicator-choice source-screen planning analysis-check analysis-repair review
technical-check entailment-check coherence-check substance-review repair page-balance writing outline summary
figure-repair claim-recovery layout-repair review-render
""")
FAMILIES = _words("plan model-call section outline render diagram review research other")
TRANSITIONS = _words("fresh resumed reset rejected corrupt-dropped saved hit miss repaired invalidated "
                     "cleared completed fenced write-failed")
INVALIDATIONS = _words("inputs-changed forced corrupt regeneration stale-plan repair-committed "
                       "engine-revision render-eviction other")
PROVIDERS = frozenset(job_metrics._PROVIDERS) | {"other", "none"}
STATES = _words("available unknown unconfigured budget unsupported exhausted rate_limited unavailable other")
COOLDOWNS = _words("none short medium long")


def _enum(values, default="other"):
    return lambda v: v if isinstance(v, str) and v in values else default


def safe_code(value):
    if isinstance(value, str) and (value in CODES or _HTTP.fullmatch(value)):
        return value
    return "OTHER"


def _int(value, high=10 ** 9):
    return max(0, min(high, value)) if type(value) is int else 0


def _sec(value):
    return round(float(value), 3) if type(value) in (int, float) and 0 <= value < 1e7 else 0.0


def _bool(value):
    return value is True


def _ord(value):
    return _int(value, 999)


_SCHEMA = {
    "type": _enum(_words("start phase attempt failure retry repair checkpoint provider budget end")),
    "at": _sec,
    "phase": _enum(PHASES),
    "stage": _enum(STAGES),
    "verdict": _enum(_words("started passed failed retry stopped exhausted blocked incomplete")),
    "attempt": _ord,
    "retry": _ord,
    "class": _enum(CLASSES),
    "cause": _enum(CAUSES, "unknown"),
    "code": safe_code,
    "providerCode": safe_code,
    "provider": _enum(PROVIDERS),
    "outcome": _enum(frozenset(job_metrics.STATUS_CLASSES), "error"),
    "seconds": _sec,
    "strategy": _enum(_words("resume-from-checkpoint regenerate-content wait-for-service layout density "
                             "page-fit claim render-rebuild none")),
    "signature": _enum(_words("new seen")),
    "occurrences": _ord,
    "validatorChanged": _bool,
    "findingsReduced": _bool,
    "progressed": _bool,
    "findings": _ord,
    "budgetRemaining": _ord,
    "retriesRemaining": _ord,
    "backoffRemaining": _sec,
    "family": _enum(FAMILIES),
    "transition": _enum(TRANSITIONS, "saved"),
    "reason": _enum(INVALIDATIONS),
    "count": _int,
    "section": _ord,
    "block": _ord,
    "page": _ord,
    "style": _enum(_words("modern classic original other")),
}
_MINOR = {"phase", "checkpoint", "provider"}


def clean_event(event):
    if not isinstance(event, dict):
        return None
    out = {k: check(event[k]) for k, check in _SCHEMA.items() if k in event and event[k] is not None}
    return out if "type" in out else None


def _counts(value, allowed):
    if not isinstance(value, dict):
        return {}
    out = {}
    for key, n in value.items():
        key = key if isinstance(key, str) and key in allowed else ("other" if "other" in allowed else None)
        if key is not None:
            out[key] = _int(out.get(key, 0) + _int(n))
    return out


def _calls(value):
    value = value if isinstance(value, dict) else {}
    out = {"total": _int(value.get("total")), "byKind": _counts(value.get("byKind"), job_metrics.KINDS),
           "byStatus": _counts(value.get("byStatus"), job_metrics.STATUS_CLASSES)}
    if "byProvider" in value:
        out["byProvider"] = _counts(value["byProvider"], PROVIDERS)
    return out


def _stages(value):
    out = {}
    for name, row in (value.items() if isinstance(value, dict) else ()):
        if not isinstance(row, dict):
            continue
        name = name if name in STAGES else "other"
        calls = _calls(row.get("calls"))
        prior = out.get(name)
        if prior:
            calls = {"total": _int(prior["calls"]["total"] + calls["total"]),
                     **{f: {k: _int(prior["calls"][f].get(k, 0) + calls[f].get(k, 0))
                            for k in {*prior["calls"][f], *calls[f]}} for f in ("byKind", "byStatus")}}
        prior = prior or {"runs": 0, "wallSeconds": 0.0, "callSeconds": 0.0}
        out[name] = {"runs": _int(prior["runs"] + _int(row.get("runs"))),
                     "wallSeconds": _sec(prior["wallSeconds"] + _sec(row.get("wallSeconds"))),
                     "callSeconds": _sec(prior["callSeconds"] + _sec(row.get("callSeconds"))), "calls": calls}
    return out


def _dict(value):
    return value if isinstance(value, dict) else {}


def _match(pattern, value, default="unknown"):
    return value if isinstance(value, str) and pattern.fullmatch(value) else default


def sanitize(record):
    """Rebuild a record from allowlisted fields only. Applied on write and again on read."""
    r = _dict(record)
    term, rev, att, ck = (_dict(r.get(k)) for k in ("terminal", "revision", "attempts", "checkpoints"))
    caps = {}
    for name in ("generation", "search"):
        row = _dict(_dict(r.get("capabilities")).get(name))
        if row:
            caps[name] = {"state": _enum(STATES)(row.get("state")), "provider": _enum(PROVIDERS)(row.get("provider")),
                          "cooldown": _enum(COOLDOWNS, "none")(row.get("cooldown"))}
    events = [e for e in map(clean_event, r.get("timeline") if isinstance(r.get("timeline"), list) else []) if e]
    return {
        "schema": 1,
        "reference": _match(_REFERENCE, r.get("reference")),
        "runId": _match(_HEX, r.get("runId")),
        "workerEpoch": _match(_HEX, r.get("workerEpoch")),
        "createdAt": _int(r.get("createdAt"), 10 ** 11),
        "expiresAt": _int(r.get("expiresAt"), 10 ** 11),
        "action": _enum(ACTIONS)(r.get("action")),
        "mode": _enum(MODES)(r.get("mode")),
        "revision": {"commit": _match(_HEX, rev.get("commit")), "app": _match(_VERSION, rev.get("app")),
                     "engine": _match(_HEX, rev.get("engine"))},
        "storage": _enum(_words("persistent-disk local-disk"), "local-disk")(r.get("storage")),
        "terminal": {"code": safe_code(term.get("code")), "category": _enum(CATEGORIES, "none")(term.get("category")),
                     "class": _enum(CLASSES)(term.get("class")), "status": _int(term.get("status"), 599),
                     "disposition": _enum(DISPOSITIONS, "none")(term.get("disposition")),
                     "phase": _enum(PHASES)(term.get("phase")), "approvedWorkSaved": _bool(term.get("approvedWorkSaved"))},
        "wallSeconds": _sec(r.get("wallSeconds")),
        "attempts": {"passes": _ord(att.get("passes")), "retries": _ord(att.get("retries")),
                     "repairs": _ord(att.get("repairs")), "budgetedFailures": _ord(att.get("budgetedFailures")),
                     "blockedResubmissions": _int(att.get("blockedResubmissions")),
                     "byClass": _counts(att.get("byClass"), CLASSES)},
        "modelCalls": _calls(r.get("modelCalls")),
        "stageTotals": _stages(r.get("stageTotals")),
        "phaseTotals": {k: {"runs": _int(_dict(v).get("runs")), "wallSeconds": _sec(_dict(v).get("wallSeconds"))}
                        for k, v in _dict(r.get("phaseTotals")).items() if k in PHASES},
        "checkpoints": {"transitions": _counts(ck.get("transitions"), TRANSITIONS),
                        "retained": _counts(ck.get("retained"), FAMILIES)},
        "invalidations": _counts(r.get("invalidations"), INVALIDATIONS),
        "capabilities": caps,
        "eligibleProviders": _ord(r.get("eligibleProviders")),
        "counters": _counts(r.get("counters"), job_metrics.EVENTS),
        "timeline": events[-MAX_EVENTS:],
        "droppedEvents": _int(r.get("droppedEvents")),
    }


def loggable(snapshot):
    """Job metrics for the log, with stage names outside the allowlist folded into "other"."""
    try:
        return {**snapshot, "stages": _stages(snapshot.get("stages"))}
    except Exception:
        return {}


def revision():
    from .pdf_engine import checkpoints

    commit = next((v for v in (os.getenv(n, "").strip().lower() for n in
                               ("RENDER_GIT_COMMIT", "SRIT_GIT_COMMIT", "GIT_COMMIT", "SOURCE_VERSION"))
                   if _HEX.fullmatch(v)), "unknown")
    app = getattr(sys.modules.get("main"), "APP_VERSION", "unknown")
    return {"commit": commit, "app": app, "engine": checkpoints.renderer_fingerprint()}


# ---------- storage ----------

@contextmanager
def _conn():
    # A short wait, so a busy database cannot hold up generation.
    conn = sqlite3.connect(str(db.get_db_path()), timeout=1.0)
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS diagnostic_incidents (
            reference TEXT PRIMARY KEY, owner_id TEXT NOT NULL, created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL, record TEXT NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_incidents_owner ON diagnostic_incidents(owner_id)")
        conn.execute("DELETE FROM diagnostic_incidents WHERE expires_at <= ?", (int(time.time()),))
        conn.commit()
        yield conn
        conn.commit()
    finally:
        conn.close()


def _encode(record):
    record = sanitize(record)
    while True:
        text = json.dumps(record, separators=(",", ":"))
        if len(text) <= MAX_RECORD_BYTES or not record["timeline"]:
            return text
        drop = max(1, len(record["timeline"]) // 4)
        record["timeline"] = record["timeline"][drop:]
        record["droppedEvents"] += drop


def save(owner, record):
    """Store a record. An existing reference keeps its first timeline and counts the repeat."""
    now = int(time.time())
    ref = record["reference"]
    if not _REFERENCE.fullmatch(ref) or not owner or owner == "guest:anonymous":
        return False
    with _conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT owner_id, record FROM diagnostic_incidents WHERE reference=?", (ref,)).fetchone()
        if row:
            if row[0] != owner:
                return False
            prior = sanitize(json.loads(row[1]))
            prior["attempts"]["blockedResubmissions"] += 1
            conn.execute("UPDATE diagnostic_incidents SET record=? WHERE reference=?", (_encode(prior), ref))
            return True
        record = {**record, "createdAt": now, "expiresAt": now + RETENTION_SECONDS}
        conn.execute("INSERT INTO diagnostic_incidents VALUES (?,?,?,?,?)",
                     (ref, owner, now, now + RETENTION_SECONDS, _encode(record)))
        conn.execute("""DELETE FROM diagnostic_incidents WHERE owner_id=? AND rowid NOT IN
            (SELECT rowid FROM diagnostic_incidents WHERE owner_id=? ORDER BY rowid DESC LIMIT ?)""",
                     (owner, owner, MAX_PER_OWNER))
        conn.execute("""DELETE FROM diagnostic_incidents WHERE rowid NOT IN
            (SELECT rowid FROM diagnostic_incidents ORDER BY rowid DESC LIMIT ?)""", (MAX_INCIDENTS,))
    return True


def lookup(reference, owner=None, operator=False):
    """The record for its owner or an operator. Every other case returns None."""
    if not isinstance(reference, str) or not _REFERENCE.fullmatch(reference):
        return None
    if not operator and (not owner or owner == "guest:anonymous"):
        return None
    with _conn() as conn:
        if operator:
            row = conn.execute("SELECT record FROM diagnostic_incidents WHERE reference=?", (reference,)).fetchone()
        else:
            row = conn.execute("SELECT record FROM diagnostic_incidents WHERE reference=? AND owner_id=?",
                               (reference, owner)).fetchone()
    return sanitize(json.loads(row[0])) if row else None


def recent(owner=None, operator=False):
    if not operator and (not owner or owner == "guest:anonymous"):
        return []
    with _conn() as conn:
        if operator:
            rows = conn.execute("SELECT record FROM diagnostic_incidents ORDER BY rowid DESC LIMIT ?",
                                (MAX_LISTED,)).fetchall()
        else:
            rows = conn.execute("SELECT record FROM diagnostic_incidents WHERE owner_id=? ORDER BY rowid DESC LIMIT ?",
                                (owner, MAX_LISTED)).fetchall()
    keys = ("reference", "createdAt", "expiresAt", "action", "terminal", "revision")
    return [{k: rec[k] for k in keys} for rec in (sanitize(json.loads(r[0])) for r in rows)]


def policy():
    return {"retentionSeconds": RETENTION_SECONDS, "maxPerOwner": MAX_PER_OWNER,
            "maxTotal": MAX_INCIDENTS, "maxEvents": MAX_EVENTS}


def _guard(fn):
    @functools.wraps(fn)
    def inner(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            try:
                log.warning("Incident diagnostics skipped step=%s type=%s", fn.__name__, type(exc).__name__)
            except Exception:
                pass
            return None
    return inner


@_guard
def forget(owner):
    with _conn() as conn:
        conn.execute("DELETE FROM diagnostic_incidents WHERE owner_id=?", (owner,))


# ---------- recording ----------

def family(key):
    key = key if isinstance(key, str) else ""
    head = re.split(r"[:\[]", key, maxsplit=1)[0].lower()
    for word, name in (("validated_plan", "plan"), ("render_pdf", "render"), ("diagram", "diagram"),
                       ("review", "review"), ("substance", "review"), ("research", "research"),
                       ("source", "research"), ("adoption", "research"), ("section", "section"),
                       ("outline", "outline"), ("plan", "plan")):
        if word in head:
            return name
    return "model-call" if head == "call" else "other"


def phase_of(text, pct):
    """Map a progress message to a fixed phase. The message itself is discarded."""
    text = text if isinstance(text, str) else ""
    if text.startswith("Step 1/4"):
        return "research"
    if text.startswith("Step 2/4") or text.startswith("Preparing edited"):
        return "planning"
    if text.startswith("Step 3/4"):
        return "writing" if "Writing" in text else "verification"
    if "measurement sources" in text:
        return "claim-repair"
    if text.startswith(("Independently reviewing", "Checking evidence")):
        return "review"
    if "Saving draft" in text or text == "Ready":
        return "publishing"
    if text.startswith(("Step 4/4: Typesetting", "Waiting for another")):
        return "rendering"
    if text.startswith("Step 4/4"):
        return "layout-repair"
    return None


def _cooldown(seconds):
    seconds = _sec(seconds)
    return "none" if not seconds else "short" if seconds <= 60 else "medium" if seconds <= 3600 else "long"


class Timeline:
    def __init__(self, owner, action, mode):
        self.owner, self.action, self.mode = owner, action, mode
        self.reference = new_reference()
        self.run_id = secrets.token_hex(8)
        self.lock = threading.RLock()
        self.started = self.since = time.monotonic()
        self.phase = "prepare"
        self.events, self.minor, self.dropped = [], 0, 0
        self.phases, self.transitions, self.invalidations, self.retained = {}, {}, {}, {}
        self.by_class = {}
        self.passes = self.retries = self.repairs = self.budgeted = 0
        self.caps, self.eligible = {}, 0
        self.kind, self.disposition, self.approved = "other", None, False
        self.last_validator = self.last_findings = None
        self.seen = set()  # Digests compared in memory for this run only; never stored.
        self.job = None
        self.add("start", verdict="started")

    def add(self, kind, **fields):
        with self.lock:
            event = clean_event({"type": kind, "at": time.monotonic() - self.started, "phase": self.phase, **fields})
            if kind in _MINOR:
                if self.minor >= MAX_MINOR_EVENTS:
                    self.dropped += 1
                    return
                self.minor += 1
            if len(self.events) >= MAX_EVENTS:
                index = next((i for i, e in enumerate(self.events) if e["type"] in _MINOR), 0)
                self.events.pop(index)
                self.dropped += 1
            self.events.append(event)

    def enter(self, phase):
        with self.lock:
            if phase == self.phase:
                return
            self._close_phase()
            self.phase = phase
            self.add("phase")

    def _close_phase(self):
        now = time.monotonic()
        row = self.phases.setdefault(self.phase, {"runs": 0, "wallSeconds": 0.0})
        row["runs"] += 1
        row["wallSeconds"] += now - self.since
        self.since = now


def _active(fn):
    @functools.wraps(fn)
    def inner(*args, **kwargs):
        line = _current.get()
        if line is not None:
            with line.lock:
                return fn(line, *args, **kwargs)
    return _guard(inner)


_running = weakref.WeakKeyDictionary()


@_guard
def begin(owner, action="generate", mode="direct"):
    line = Timeline(owner, action, mode)
    _current.set(line)
    try:
        _running[asyncio.current_task()] = line
    except (RuntimeError, TypeError):
        pass
    return line


@_guard
def mark_superseded(task):
    line = _running.get(task)
    if line is not None:
        line.disposition = "superseded"


@_guard
def current_reference():
    line = _current.get()
    return line.reference if line else None


@_active
def capabilities(line, report, chain=()):
    line.eligible = len(chain or ())
    for name, row in report["capabilities"].items():
        line.caps[name] = {"state": row.get("state"), "provider": row.get("provider") or "none",
                           "cooldown": _cooldown(row.get("retryAfterSeconds"))}


@_active
def progress(line, text, pct=0):
    phase = phase_of(text, pct)
    if phase:
        line.enter(phase)


@_active
def provider_call(line, stage, outcome, seconds, provider):
    if outcome != "ok":
        line.add("provider", stage=stage, outcome=outcome, seconds=seconds, provider=provider or "none")


@_active
def checkpoint(line, transition, key=None, count=1, reason=None):
    if count <= 0:
        return
    line.transitions[transition] = line.transitions.get(transition, 0) + count
    if reason:
        line.invalidations[reason] = line.invalidations.get(reason, 0) + count
    fam = family(key) if key is not None else None
    # High-volume cache traffic is counted; only structural transitions enter the timeline.
    if transition in ("hit", "miss", "saved") and fam not in ("plan", "review", "research"):
        return
    line.add("checkpoint", transition=transition, family=fam, count=count, reason=reason)


@_active
def opened(line, job):
    line.job = job
    line.add("checkpoint", transition=job.opened, count=len(job.data),
             reason={"reset": "forced", "rejected": "inputs-changed"}.get(job.opened))
    line.transitions[job.opened] = line.transitions.get(job.opened, 0) + 1
    reason = {"reset": "forced", "rejected": "inputs-changed"}.get(job.opened)
    if reason:
        line.invalidations[reason] = line.invalidations.get(reason, 0) + 1
    if job.dropped:
        checkpoint("corrupt-dropped", count=job.dropped, reason="corrupt")


def _structure(exc):
    """(validator identity, finding count, location) read from an exception chain."""
    from .pdf_engine.recovery_engine import chain

    validator, findings, where = None, None, {}
    for item in chain(exc):
        validator = (type(item).__name__, getattr(getattr(item, "failure", None), "code", ""))
        failures = getattr(item, "failures", None)
        locations = getattr(item, "locations", None)
        if isinstance(failures, list) and failures:
            findings = len(failures)
            first = failures[0]
            if isinstance(first, tuple) and len(first) == 2:
                where["style"] = first[0]
                page = re.search(r"\bpage (\d{1,3})\b", str(first[1]), re.I)
                if page:
                    where["page"] = int(page[1])
            break
        if isinstance(locations, (dict, list, tuple, set)) and locations:
            findings = len(locations)
            first = next(iter(locations))
            if isinstance(first, tuple) and len(first) >= 2 and type(first[0]) is int and type(first[1]) is int:
                where.update(section=first[0], block=first[1])
            break
        page = re.search(r"\bpage (\d{1,3})\b", str(item), re.I)
        if page and not where:
            where["page"] = int(page[1])
    return validator, findings, where


def _compare(line, exc):
    validator, findings, where = _structure(exc)
    out = dict(where, findings=findings)
    if line.last_validator is not None:
        out["validatorChanged"] = validator != line.last_validator
        if findings is not None and line.last_findings is not None:
            out["findingsReduced"] = findings < line.last_findings
    line.last_validator, line.last_findings = validator, findings
    return out


@_active
def attempt(line):
    line.passes += 1
    line.enter("prepare")
    line.add("attempt", attempt=line.passes, verdict="started")


@_active
def failure(line, code, exc, kind, upstream="", budget=None, progressed=None, seen=None, remaining=None,
            backoff=None, limit=2, state=None):
    from .pdf_engine.recovery_budget import signature
    from .pdf_engine.recovery_engine import cause

    line.kind = kind
    line.by_class[kind] = line.by_class.get(kind, 0) + 1
    sig = signature(code, exc)
    if seen is None:
        seen = 2 if sig in line.seen else 1
    line.seen.add(sig)
    total = None
    if budget is not None:
        total, left = budget.usage()
        line.budgeted = total
        remaining = left
    line.add("failure", verdict="failed", attempt=line.passes, code=code, providerCode=upstream or None,
             signature="seen" if seen > 1 else "new", occurrences=seen, progressed=progressed,
             budgetRemaining=remaining, retriesRemaining=max(0, limit - line.retries), backoffRemaining=backoff,
             cause=cause(code, exc, state), **{"class": kind}, **_compare(line, exc))


@_active
def retry(line, kind, strategy):
    line.retries += 1
    line.add("retry", verdict="retry", retry=line.retries, strategy=strategy, **{"class": kind})


@_active
def repair(line, strategy, exc=None):
    line.repairs += 1
    line.add("repair", strategy=strategy, retry=line.repairs, **(_compare(line, exc) if exc is not None else {}))


@_active
def note(line, kind, **fields):
    line.add(kind, **fields)


@_active
def supersede(line):
    line.disposition = "superseded"


@_active
def exhausted(line, budget, blocked=False):
    line.budgeted, _ = budget.usage()
    if blocked:
        line.kind = "academic"
    line.add("budget", verdict="blocked" if blocked else "exhausted", budgetRemaining=0, count=line.budgeted)


@_guard
def attach(exc, reference):
    """Carry the incident reference to whichever boundary reports this error."""
    from .reliability import trace

    exc.safe_reference = reference
    current = trace.get()
    if current is not None:
        current.reference = reference


@_guard
def share(reference):
    from .reliability import trace

    current = trace.get()
    if current is not None and reference:
        current.reference = reference


def _disposition(line, code, category, status):
    if line.disposition:
        return line.disposition
    if code == "OK":
        return "saved"
    if code == "CANCELLED":
        return "canceled"
    if code == "RECOVERY_EXHAUSTED" or category in ("invalid-input", "permanently blocked", "unauthorized"):
        return "withheld"
    return "recoverable"


@_guard
def finish(line, metrics=None, exc=None, cancelled=False, code=None):
    """Persist the timeline when the run failed, was canceled or needed recovery. Returns its reference."""
    from .pdf_engine import checkpoints, recovery_engine

    _current.set(None)
    if line is None:
        return None
    try:
        _running.pop(asyncio.current_task(), None)
    except (RuntimeError, TypeError):
        pass
    with line.lock:
        line._close_phase()
        job = line.job
        if job is not None:
            for key in list(job.data):
                fam = family(key)
                line.retained[fam] = line.retained.get(fam, 0) + 1
            line.approved = "validated_plan" in job.data
            if job.superseded or job.fenced:
                line.disposition = "superseded"
        if cancelled:
            code, category, status = "CANCELLED", "none", 0
        elif exc is not None:
            found = classify(exc)
            code, category, status = code or found.code, found.kind.value, found.status
            if not line.by_class:
                kind, upstream = recovery_engine.classify(code, exc)
                if line.kind == "other":
                    line.kind = kind
                line.add("failure", verdict="failed", attempt=line.passes, code=code,
                         providerCode=upstream or None, cause=recovery_engine.cause(code, exc),
                         **{"class": line.kind}, **_compare(line, exc))
            ref = getattr(exc, "safe_reference", None)
            if isinstance(ref, str) and _REFERENCE.fullmatch(ref):
                line.reference = ref
            attach(exc, line.reference)
        else:
            code, category, status = "OK", "none", 200
            line.approved = True
            if not line.retries:
                return None
        line.add("end", code=code, verdict="passed" if code == "OK" else "stopped")
        snap = metrics.snapshot() if metrics is not None else {}
        record = {
            "reference": line.reference, "runId": line.run_id, "workerEpoch": WORKER_EPOCH,
            "action": line.action, "mode": line.mode, "revision": revision(), "storage": checkpoints.durability(),
            "terminal": {"code": code, "category": category, "class": line.kind, "status": status,
                         "disposition": _disposition(line, code, category, status), "phase": line.phase,
                         "approvedWorkSaved": line.approved},
            "wallSeconds": time.monotonic() - line.started,
            "attempts": {"passes": line.passes, "retries": line.retries, "repairs": line.repairs,
                         "budgetedFailures": line.budgeted, "byClass": line.by_class},
            "modelCalls": snap.get("calls"), "stageTotals": snap.get("stages"), "phaseTotals": line.phases,
            "checkpoints": {"transitions": line.transitions, "retained": line.retained},
            "invalidations": line.invalidations, "capabilities": line.caps, "eligibleProviders": line.eligible,
            "counters": snap.get("events"), "timeline": line.events, "droppedEvents": line.dropped,
        }
    if not save(line.owner, record):
        return None
    log.info("Incident recorded reference=%s code=%s class=%s disposition=%s passes=%s", line.reference,
             safe_code(code), _enum(CLASSES)(line.kind), record["terminal"]["disposition"], line.passes)
    return line.reference


@_guard
def record_standalone(owner, exc, action="generate", mode="background", code=None, phase=None):
    """Record a failure that happened outside a measured run."""
    line = Timeline(owner, action, mode)
    if phase:
        line.enter(phase)
    if code:
        line.kind = "rendering"
    return finish(line, None, exc, code=code)


def handoff(record):
    """A plain-text summary for an engineer, built only from sanitized fields."""
    r = sanitize(record)
    t, a, c, rev = r["terminal"], r["attempts"], r["modelCalls"], r["revision"]

    def pairs(d):
        return ", ".join(f"{k}={v}" for k, v in sorted(d.items())) or "none"

    lines = [
        f"Incident {r['reference']} (run {r['runId']}, worker {r['workerEpoch']})",
        f"Recorded: {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime(r['createdAt']))}",
        f"Revision: commit={rev['commit']} app={rev['app']} engine={rev['engine']}",
        f"Outcome: {t['code']} status={t['status']} class={t['class']} disposition={t['disposition']} "
        f"phase={t['phase']} approvedWorkSaved={t['approvedWorkSaved']}",
        f"Attempts: passes={a['passes']} retries={a['retries']} repairs={a['repairs']} "
        f"budgetedFailures={a['budgetedFailures']} blockedResubmissions={a['blockedResubmissions']}",
        f"Failure classes: {pairs(a['byClass'])}",
        f"Model calls: total={c['total']} ({pairs(c['byStatus'])}); providers: {pairs(c.get('byProvider', {}))}",
        "Capabilities: " + ("; ".join(f"{k}={v['state']}/{v['provider']}/cooldown:{v['cooldown']}"
                                      for k, v in r["capabilities"].items()) or "unknown")
        + f"; configured providers={r['eligibleProviders']}",
        f"Checkpoints ({r['storage']}): {pairs(r['checkpoints']['transitions'])}",
        f"Retained: {pairs(r['checkpoints']['retained'])}",
        f"Invalidations: {pairs(r['invalidations'])}",
        f"Wall time: {r['wallSeconds']}s",
        "Phases: " + (", ".join(f"{k}={v['wallSeconds']}s" for k, v in r["phaseTotals"].items()) or "none"),
        "Stages: " + (", ".join(f"{k}={v['wallSeconds']}s/{v['calls']['total']} calls"
                                for k, v in r["stageTotals"].items()) or "none"),
        f"Timeline ({r['droppedEvents']} events dropped):",
    ]
    for e in r["timeline"]:
        rest = " ".join(f"{k}={v}" for k, v in e.items() if k not in ("type", "at"))
        lines.append(f"  +{e.get('at', 0)}s {e['type']} {rest}")
    return "\n".join(lines)
