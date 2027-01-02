"""Persisted bound on repeated generator failures for one draft and one set of content inputs.

The ledger lives beside the checkpoints, so a reload, a process restart on the same disk, a
new job ID or a forced restart cannot reset it. It is only as durable as that disk. Only digests and counters are stored, never report text.
"""

import copy
import json
import os
import re
import threading
import time
import unicodedata
from contextlib import contextmanager

from portal.reliability import atomic_write, new_reference

from . import checkpoints

POLICY = 1
FILENAME = "recovery.ledger"
MIRROR = "recovery.mirror"
LOCKFILE = "recovery.lock"
TTL_SECONDS = 24 * 3600
MAX_INPUTS = 4
MAX_EXHAUSTED_INPUTS = 32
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
_held = threading.local()
_unsaved = {}  # Ledgers that storage refused, kept for the life of this process.

_SYMBOLS = {"%": " pct ", "‰": " permille ", "$": " usd ", "€": " eur ", "£": " gbp ", "₹": " inr ", "¥": " jpy ",
            "°": " deg ", "≤": " le ", "≥": " ge ", "≠": " ne ", "<=": " le ", ">=": " ge ", "!=": " ne ",
            "<": " lt ", ">": " gt ", "^": " pow ", "±": " plusminus ", "×": " times "}
_SYMBOL = re.compile("|".join(map(re.escape, sorted(_SYMBOLS, key=len, reverse=True))))


def normalize(text):
    """Ignore case, spacing, punctuation and citation numbering. Keep signs, units and comparisons."""
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    text = re.sub(r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]", " ", text)
    text = re.sub(r"[’‘`]", "'", text)
    text = re.sub(r"\bcan't\b", "can not", text)
    text = re.sub(r"\bcannot\b", "can not", text)
    text = re.sub(r"\bwon't\b", "will not", text)
    text = re.sub(r"n't\b", " not", text)
    text = re.sub(r"[−‒–]", "-", text)
    text = re.sub(r"(?<![\w.)\]])-\s?(?=\.?\d)", " neg ", text)
    text = re.sub(r"(?<=\d)\s*-\s*(?=\d)", " to ", text)
    text = re.sub(r"(?<=[\w)])\s*/\s*(?=[\w(])", " per ", text)
    text = re.sub(r"(?<=\w)\s*\*\s*(?=\w)", " times ", text)
    text = _SYMBOL.sub(lambda m: _SYMBOLS[m[0]], text)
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
    from .recovery_engine import chain

    cause = exc.__cause__ or next((item for item in list(chain(exc))[1:2] if getattr(exc, "failure", None)), exc)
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
                                       default=str, ensure_ascii=False, sort_keys=True)))


def progress_state(job):
    if job is None:
        return ""
    with job.lock:
        return _short(sorted(
            (key, value[0] if isinstance(value, list) and value else "")
            for key, value in job.data.items()
            if not key.startswith(("render_pdf:", "diagrams[", "independent-review-progress-"))
        ))


def _path(owner, draft):
    return checkpoints.draft_folder(owner, draft) / FILENAME


def _read(path, binding):
    """(inputs, damaged)."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return {}, False
    except OSError:
        return {}, True
    try:
        state = json.loads(raw.decode("utf-8"))
        body = state["body"]
        if state["checksum"] != checkpoints.digest(body):
            return {}, True
        if body["policy"] != POLICY or body.get("binding", binding) != binding \
                or body["engine"] != checkpoints.renderer_fingerprint():
            return {}, False
        now = time.time()
        return {k: v for k, v in body["inputs"].items() if now - v["updated"] < TTL_SECONDS}, False
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}, True


def _load(path):
    if path in _unsaved:
        now = time.time()
        return {k: copy.deepcopy(v) for k, v in _unsaved[path].items() if now - v["updated"] < TTL_SECONDS}
    inputs, damaged = _read(path, path.parent.name)
    # A damaged ledger must not hand back spent attempts.
    return _read(path.with_name(MIRROR), path.parent.name)[0] if damaged else inputs


def _store(path, inputs):
    mirror, kept = path.with_name(MIRROR), inputs
    try:
        if not inputs:
            path.unlink(missing_ok=True)
            mirror.unlink(missing_ok=True)
            _unsaved.pop(path, None)
            return
        ordered = sorted(inputs.items(), key=lambda kv: kv[1]["updated"])
        # Spent inputs outlive fresh ones, so rotating inputs cannot evict them.
        spent = [kv for kv in ordered if kv[1].get("exhausted") or kv[1].get("freshStarts")]
        live = [kv for kv in ordered if not (kv[1].get("exhausted") or kv[1].get("freshStarts"))]
        kept = dict(spent[-MAX_EXHAUSTED_INPUTS:] + live[-MAX_INPUTS:])
        body = {"policy": POLICY, "engine": checkpoints.renderer_fingerprint(),
                "binding": path.parent.name, "inputs": kept}
        data = json.dumps({"checksum": checkpoints.digest(body), "body": body}).encode()
        atomic_write(path, data)
        _unsaved.pop(path, None)
        atomic_write(mirror, data)
    except OSError:
        # Per-submission limits still apply, and this process remembers what it could not save.
        if inputs and _read(path, path.parent.name)[0] != kept:
            _unsaved[path] = copy.deepcopy(kept)


@contextmanager
def _locked(path, create=True):
    """Serialize ledger updates across threads and across processes sharing this disk."""
    with _lock:
        if getattr(_held, "on", False) or not (create or path.parent.is_dir()):
            yield
            return
        handle = None
        try:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            handle = open(path.with_name(LOCKFILE), "a+b")
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX)
        except OSError:
            if handle:
                handle.close()
            handle = None
        _held.on = True
        try:
            yield
        finally:
            _held.on = False
            if handle:
                try:
                    if os.name == "nt":
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                finally:
                    handle.close()


def forget(folder):
    with _lock:
        _unsaved.pop(folder / FILENAME, None)
        for name in (FILENAME, MIRROR, LOCKFILE):
            try:
                (folder / name).unlink(missing_ok=True)
            except PermissionError:
                pass


def sketch(exc):
    """Hashed concepts of an unmarked failure, enough to recognise a paraphrase."""
    from . import recurrence

    cause = exc.__cause__ or exc
    text = re.sub(r"^.*?(?:Your completed research is saved[;.]?(?: retry to continue\.)?|"
                  r"Your work is saved for recovery\.)\s*", "", str(cause), flags=re.S)
    terms = recurrence._terms(text)
    if len(terms) < 6:
        return None
    return {"t": sorted(_short(t)[:8] for t in terms)[:40], "m": _short(recurrence.meaning(text)),
            "k": type(cause).__name__}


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
        with _locked(self.path, create=False):
            entry = _load(self.path).get(self.key)
        return entry["reference"] if entry and entry.get("exhausted") else None

    def usage(self):
        """(failures recorded, failures left before the tightest limit)."""
        with _locked(self.path, create=False):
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
        with _locked(self.path):
            inputs = _load(self.path)
            entry = self._entry(inputs)
            tokens = entry.get("tokens") or []
            if token and (entry.get("token") == token or token in tokens):
                return sum(1 for s, _ in entry["history"] if s == sig), entry["exhausted"]
            classes = entry.setdefault("classes", {})
            classes[kind] = classes.get(kind, 0) + 1
            entry["token"] = token
            if token:
                entry["tokens"] = (tokens + [token])[-MAX_HISTORY:]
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
        with _locked(self.path):
            inputs = _load(self.path)
            entry = self._entry(inputs)
            entry.update(exhausted=True, updated=time.time(), stuck=sig,
                         fresh=entry.get("freshStarts", 0) < MAX_FRESH_STARTS)
            _store(self.path, inputs)
            return entry["fresh"]

    def can_start_fresh(self):
        with _locked(self.path, create=False):
            entry = _load(self.path).get(self.key)
        return bool(entry and entry.get("exhausted") and entry.get("fresh"))

    def take_fresh_start(self):
        """Grant the one fresh start offered for these inputs."""
        with _locked(self.path):
            inputs = _load(self.path)
            entry = inputs.get(self.key)
            if not (entry and entry.get("exhausted") and entry.get("fresh")):
                return False
            entry.update(history=[], total=0, regenerations=0, exhausted=False, fresh=False, token=None,
                         tokens=[], cycles=[],
                         freshStarts=entry.get("freshStarts", 0) + 1, updated=time.time())
            _store(self.path, inputs)
            return True

    def can_regenerate(self):
        if self.own_data:
            return False
        with _locked(self.path, create=False):
            entry = _load(self.path).get(self.key) or {}
        return entry.get("regenerations", 0) < MAX_REGENERATIONS

    def take_regeneration(self):
        if self.own_data:
            return False
        with _locked(self.path):
            inputs = _load(self.path)
            entry = self._entry(inputs)
            if entry["regenerations"] >= MAX_REGENERATIONS:
                return False
            entry.update(regenerations=entry["regenerations"] + 1, updated=time.time())
            _store(self.path, inputs)
            return True

    def remember(self, defects, content, sig="", shape=None, run=""):
        """Keep what failed, so that a later process recognises a cycle."""
        row = {"d": sorted({_short(d) for d in defects or ()}), "c": content, "s": sig, "p": shape, "r": run}
        with _locked(self.path):
            inputs = _load(self.path)
            entry = self._entry(inputs)
            entry["cycles"] = ((entry.get("cycles") or []) + [row])[-MAX_HISTORY:]
            entry["updated"] = time.time()
            _store(self.path, inputs)

    def cycled(self, defects, content, sig="", shape=None, run=""):
        """Whether an earlier submission already failed this way."""
        now = {_short(d) for d in defects or ()}
        with _locked(self.path, create=False):
            rows = (_load(self.path).get(self.key) or {}).get("cycles") or []
        earlier = [row for row in rows if not run or row.get("r") != run]
        for row in earlier:
            if now:
                if now <= set(row.get("d") or ()):
                    return True
            elif row.get("d"):
                continue
            elif content and row.get("c") == content and row.get("s") == sig:
                return True
            elif shape and row.get("p") and row.get("s") != sig and content and row.get("c"):
                old = row["p"]
                a, b = set(shape["t"]), set(old["t"])
                if shape["m"] == old["m"] and shape["k"] == old["k"] and len(a & b) / min(len(a), len(b)) >= 0.75:
                    return True
        return False

    def forget_cycles(self):
        with _locked(self.path):
            inputs = _load(self.path)
            if (inputs.get(self.key) or {}).pop("cycles", None):
                _store(self.path, inputs)

    def clear(self):
        if not self.path.exists() and self.path not in _unsaved:
            return
        with _locked(self.path):
            inputs = _load(self.path)
            inputs.pop(self.key, None)
            _store(self.path, inputs)
