"""Persisted bound on repeated generator failures for one draft and one set of content inputs.

The ledger lives beside the checkpoints, so a reload, a process restart on the same disk, a
new job ID or a forced restart cannot reset it. It is only as durable as that disk. Only digests and counters are stored, never report text.
"""

import json
import re
import threading
import time
import unicodedata

from portal.reliability import atomic_write, new_reference

from . import checkpoints

POLICY = 1
FILENAME = "recovery.ledger"
TTL_SECONDS = 24 * 3600
MAX_INPUTS = 4
MAX_HISTORY = 12
# One submission makes up to three attempts, so an unchanged failure allows one manual resume.
MAX_UNCHANGED = 4
MAX_SAME_SIGNATURE = 6
MAX_TOTAL = 9
MAX_REGENERATIONS = 1
MAX_FRESH_STARTS = 1

CONTENT_FIELDS = (
    "kind", "source", "modeInput", "input", "branch", "customBranch", "customSpecialization",
    "customDepartment", "pages", "course", "courseCode", "notes", "userRefs",
)
_lock = threading.RLock()


def normalize(text):
    """Ignore case, spacing, punctuation and citation numbering."""
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    text = re.sub(r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]", " ", text)
    return " ".join(re.findall(r"\w+(?:\.\d+)?", text))


def _short(value):
    return checkpoints.digest(value)[:20]


def input_key(d):
    def clean(value):
        if isinstance(value, str):
            return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).strip(" .")
        return value
    return _short([clean(d.get(name)) for name in CONTENT_FIELDS])


def signature(code, exc):
    cause = exc.__cause__ or exc
    defects = defects_of(exc)
    if defects:
        # The same defects in other words, or at other positions, are one failure.
        return _short([code, "defects", sorted(defects)])
    locations = getattr(cause, "locations", None)
    shape = ""
    if isinstance(locations, dict):
        shape = sorted(
            (str(key[0]) if isinstance(key, tuple) and key else "", sorted(map(str, value))
             if isinstance(value, (set, frozenset, list, tuple)) else "")
            for key, value in locations.items()
        )
    elif locations:
        shape = len(locations) if hasattr(locations, "__len__") else ""
    return _short([code, type(cause).__name__, normalize(str(cause)), shape])


def _marked(exc, name):
    from .recovery_engine import chain

    return next((getattr(item, name) for item in chain(exc) if getattr(item, name, None)), None)


def defects_of(exc):
    return list(_marked(exc, "defects") or [])


def unrepairable(exc):
    return bool(_marked(exc, "unrepairable"))


def content_state(job):
    """Digest of the saved academic content, insensitive to cosmetic edits."""
    if job is None:
        return ""
    pending = job.get("independent-review-unresolved-v15")
    plan = pending.get("plan") if isinstance(pending, dict) and isinstance(pending.get("plan"), dict) \
        else job.get("validated_plan")
    if not isinstance(plan, dict):
        return ""
    return _short(normalize(json.dumps([plan.get("abstract"), plan.get("body"), plan.get("refs")],
                                       default=str, ensure_ascii=False)))


def progress_state(job):
    if job is None:
        return ""
    with job.lock:
        return _short(sorted(
            (key, value[0] if isinstance(value, list) and value else "")
            for key, value in job.data.items() if not key.startswith(("render_pdf:", "diagrams["))
        ))


def _path(owner, draft):
    return checkpoints.draft_folder(owner, draft) / FILENAME


def _load(path):
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        body = state["body"]
        if state["checksum"] != checkpoints.digest(body) or body["policy"] != POLICY \
                or body.get("binding", path.parent.name) != path.parent.name \
                or body["engine"] != checkpoints.renderer_fingerprint():
            return {}
        now = time.time()
        return {k: v for k, v in body["inputs"].items() if now - v["updated"] < TTL_SECONDS}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}


def _store(path, inputs):
    try:
        if not inputs:
            path.unlink(missing_ok=True)
            return
        kept = dict(sorted(inputs.items(), key=lambda kv: kv[1]["updated"])[-MAX_INPUTS:])
        body = {"policy": POLICY, "engine": checkpoints.renderer_fingerprint(),
                "binding": path.parent.name, "inputs": kept}
        atomic_write(path, json.dumps({"checksum": checkpoints.digest(body), "body": body}).encode())
    except OSError:
        # Per-submission limits still apply when storage is unavailable.
        pass


class Budget:
    def __init__(self, owner, draft, d):
        self.path = _path(owner, draft)
        self.key = input_key(d)
        from .claim_recovery import requires_own_data

        self.own_data = requires_own_data(f"{d.get('input') or ''}\n{d.get('notes') or ''}")

    def _entry(self, inputs):
        return inputs.setdefault(self.key, {
            "history": [], "total": 0, "regenerations": 0, "exhausted": False,
            "reference": new_reference(), "updated": time.time(),
        })

    def exhausted(self):
        """The opaque incident reference when no further attempt is allowed."""
        with _lock:
            entry = _load(self.path).get(self.key)
        return entry["reference"] if entry and entry.get("exhausted") else None

    def usage(self):
        """(failures recorded, failures left before the tightest limit)."""
        with _lock:
            entry = _load(self.path).get(self.key)
        if not entry:
            return 0, MAX_UNCHANGED
        history = entry["history"]
        if entry.get("exhausted"):
            return entry["total"], 0
        left = MAX_TOTAL - entry["total"]
        for row in history:
            left = min(left, MAX_UNCHANGED - history.count(row),
                       MAX_SAME_SIGNATURE - sum(1 for s, _ in history if s == row[0]))
        return entry["total"], max(0, left)

    def record(self, sig, content, kind="academic", token=None):
        """Record one failure. Returns (occurrences of this signature, exhausted).

        A token makes the record idempotent when the same attempt is reported twice.
        """
        with _lock:
            inputs = _load(self.path)
            entry = self._entry(inputs)
            if token and entry.get("token") == token:
                return sum(1 for s, _ in entry["history"] if s == sig), entry["exhausted"]
            classes = entry.setdefault("classes", {})
            classes[kind] = classes.get(kind, 0) + 1
            entry["token"] = token
            history = (entry["history"] + [[sig, content]])[-MAX_HISTORY:]
            entry.update(history=history, total=entry["total"] + 1, updated=time.time())
            same = sum(1 for s, _ in history if s == sig)
            unchanged = sum(1 for row in history if row == [sig, content])
            entry["exhausted"] = bool(
                entry["exhausted"] or unchanged >= MAX_UNCHANGED
                or same >= MAX_SAME_SIGNATURE or entry["total"] >= MAX_TOTAL
            )
            _store(self.path, inputs)
            return same, entry["exhausted"]

    def stop(self, sig):
        """End attempts on a draft that cannot be repaired and allow one fresh start."""
        with _lock:
            inputs = _load(self.path)
            entry = self._entry(inputs)
            entry.update(exhausted=True, updated=time.time(), stuck=sig,
                         fresh=entry.get("freshStarts", 0) < MAX_FRESH_STARTS)
            _store(self.path, inputs)
            return entry["fresh"]

    def can_start_fresh(self):
        with _lock:
            entry = _load(self.path).get(self.key)
        return bool(entry and entry.get("exhausted") and entry.get("fresh"))

    def take_fresh_start(self):
        """Grant the one fresh start offered for these inputs."""
        with _lock:
            inputs = _load(self.path)
            entry = inputs.get(self.key)
            if not (entry and entry.get("exhausted") and entry.get("fresh")):
                return False
            entry.update(history=[], total=0, regenerations=0, exhausted=False, fresh=False, token=None,
                         freshStarts=entry.get("freshStarts", 0) + 1, updated=time.time())
            _store(self.path, inputs)
            return True

    def take_regeneration(self):
        if self.own_data:
            return False
        with _lock:
            inputs = _load(self.path)
            entry = self._entry(inputs)
            if entry["regenerations"] >= MAX_REGENERATIONS:
                return False
            entry.update(regenerations=entry["regenerations"] + 1, updated=time.time())
            _store(self.path, inputs)
            return True

    def clear(self):
        with _lock:
            if not self.path.exists():
                return
            inputs = _load(self.path)
            inputs.pop(self.key, None)
            _store(self.path, inputs)
