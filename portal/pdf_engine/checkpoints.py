"""Private resumable PDF stages. Only JSON data, never pickle or executable code."""

import asyncio, base64, contextvars, hashlib, json, os, tempfile, threading, uuid
from pathlib import Path
from weakref import WeakValueDictionary
from contextlib import contextmanager
from portal import db, incidents

current = contextvars.ContextVar("pdf_job", default=None)
# A cancelled executor can outlive its request. Only the latest scope may
# publish a checkpoint for this path in the single-worker Render process.
_writers = WeakValueDictionary()
_writer_lock = threading.RLock()


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode()
    ).hexdigest()


def pack(x):
    if isinstance(x, bytes):
        return ["bytes", base64.b64encode(x).decode()]
    if isinstance(x, dict):
        return ["map", [[k, pack(v)] for k, v in x.items()]]
    if isinstance(x, (tuple, list)):
        return ["tuple" if isinstance(x, tuple) else "list", [pack(v) for v in x]]
    return x


def unpack(x):
    if not isinstance(x, list):
        if isinstance(x, dict):
            raise ValueError("Unpacked checkpoint object.")
        return x
    tag, value = x
    if tag not in ("bytes", "map", "tuple", "list") or (
        not isinstance(value, str if tag == "bytes" else list)
    ):
        raise ValueError("Invalid checkpoint encoding.")
    if tag == "bytes":
        return base64.b64decode(value, validate=True)
    if tag == "map":
        return {k: unpack(v) for k, v in value}
    return (tuple if tag == "tuple" else list)(unpack(v) for v in value)


def draft_folder(owner, draft):
    return Path(db.get_db_path()).parent / "pdf_jobs" / digest((owner, draft))


def remove_draft(owner, draft):
    from . import recovery_budget

    folder = draft_folder(owner, draft)
    with _writer_lock:
        for path, job in list(_writers.items()):
            if path.parent == folder:
                job.superseded = True
        for path in [*folder.glob("*.json"), *folder.glob("*" + SPARE)]:
            path.unlink(missing_ok=True)
    recovery_budget.forget(folder)


def _intact(entry):
    try:
        checksum, value = entry
        if checksum != digest(value):
            return False
        unpack(value)
        return True
    except (ValueError, TypeError, RecursionError):
        return False


SPARE = ".spare"
PENDING = "independent-review-unresolved-v15"
# Verified research is the only state restored from a wholly unreadable checkpoint.
_RESTORABLE = ("verified-research-", "expanded-research-", "source-credibility-", "rejected-sources")
# Records of open findings. Losing one must revoke every verdict that relies on it.
_FINDINGS = ("finding-ledger-", "substance-open-", "independent-review-open-", "independent-review-unresolved-")
_VERDICTS = ("independent-review-", "substance-", "technical-check-", "absolute-check-", "statistic-check-",
             "coherence-", "fidelity-", "entailment-v")


def _consistent(outputs):
    data = {k: v for k, v in outputs.items() if _intact(v)}
    if any(k.startswith(_FINDINGS) for k in outputs.keys() - data.keys()):
        data = {k: v for k, v in data.items()
                if k.startswith(_FINDINGS) or not k.startswith(_VERDICTS)}
    return data


def durability():
    """Describe where checkpoints live. Only an operator-declared persistent disk survives redeploys."""
    declared = os.environ.get("SRIT_PERSISTENT_DISK", "").strip().lower() in ("1", "true", "yes")
    return "persistent-disk" if declared else "local-disk"


class Job:
    def __init__(self, job_id, inputs, force=False):
        folder = Path(db.get_db_path()).parent / "pdf_jobs"
        if isinstance(job_id, tuple) and len(job_id) == 3:
            folder = draft_folder(*job_id[:2])
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.binding = digest(job_id)
        self.path = folder / (self.binding + ".json")
        self.key = digest(inputs)
        self.writer = uuid.uuid4().hex
        self.superseded = False
        self.data = {}
        self.lock = threading.RLock()
        self.pending = {}
        self.closed = False
        self.opened, self.dropped, self.fenced = "fresh", 0, False
        self.spare, self.spared = self.path.with_suffix(SPARE), None
        with _writer_lock:
            _writers[self.path] = self
        self.stamp = self._stamp()
        if not force:
            try:
                state = json.loads(self.path.read_text())
                # State copied from another owner, draft or job is never adopted.
                if (state.get("schema", 1) == 1 and state["input"] == self.key
                        and state.get("binding", self.binding) == self.binding
                        and isinstance(state["outputs"], dict)):
                    self.data = _consistent(state["outputs"])
                    self.opened, self.dropped = "resumed", len(state["outputs"]) - len(self.data)
                else:
                    self.opened = "rejected"
            except FileNotFoundError:
                pass
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                self.opened, self.dropped = "rejected", 1
                self.data = self._restore()
                if self.data:
                    self.opened = "resumed"
        else:
            if self.stamp is not None:
                self.opened = "reset"
            self.spare.unlink(missing_ok=True)
            self.save()

    def _restore(self):
        try:
            state = json.loads(self.spare.read_text())
            if state.get("schema") == 1 and state["input"] == self.key and state["binding"] == self.binding:
                return {k: v for k, v in state["outputs"].items() if k.startswith(_RESTORABLE) and _intact(v)}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            pass
        return {}

    def _keep_spare(self):
        kept = {k: v for k, v in self.data.items() if k.startswith(_RESTORABLE)}
        mark = digest(sorted((k, v[0]) for k, v in kept.items()))
        if mark == self.spared:
            return
        try:
            if kept:
                from portal.reliability import atomic_write
                atomic_write(self.spare, json.dumps({"schema": 1, "input": self.key, "binding": self.binding,
                                                     "outputs": kept}).encode())
            else:
                self.spare.unlink(missing_ok=True)
            self.spared = mark
        except OSError:
            pass  # The primary checkpoint is already safe.

    def _stamp(self):
        try:
            info = self.path.stat()
            return info.st_mtime_ns, info.st_size, info.st_ino
        except OSError:
            return None

    def active(self):
        """Whether this worker may still publish, including against another process."""
        with _writer_lock:
            if self.closed or self.superseded or _writers.get(self.path) is not self:
                return False
            stamp = self._stamp()
            if stamp is None and self.stamp is not None:
                # Another worker completed or removed this work.
                self.superseded = True
                return False
            if stamp is not None and stamp != self.stamp:
                try:
                    other = json.loads(self.path.read_text()).get("writer")
                except (OSError, ValueError, AttributeError, RecursionError):
                    other = None
                if other and other != self.writer:
                    self.superseded = True
                    return False
            return True

    def save(self):
        with self.lock:
            tmp = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", dir=self.path.parent, suffix=".tmp", delete=False
                ) as f:
                    tmp = Path(f.name)
                    json.dump({"schema": 1, "input": self.key, "binding": self.binding,
                               "writer": self.writer, "outputs": self.data}, f)
                    f.flush()
                    os.fsync(f.fileno())
                with _writer_lock:
                    if self.active():
                        os.replace(tmp, self.path)
                        self.stamp = self._stamp()
                        self._keep_spare()
                    elif not self.closed:
                        self.fenced = True
                        incidents.checkpoint("fenced")
            finally:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)

    def complete(self):
        with self.lock, _writer_lock:
            owner = self.active() or (not self.superseded and _writers.get(self.path) is self)
            self.closed = True
            if owner:
                self.path.unlink(missing_ok=True)
                self.spare.unlink(missing_ok=True)
                incidents.checkpoint("completed")

    def review_history(self):
        """The pending review record when it holds failed runs or withdrawn statements."""
        held = self.get(PENDING)
        if not (isinstance(held, dict) and isinstance(held.get("plan"), dict) and "failedRuns" in held):
            return None
        return held if held.get("history") or held.get("failedRuns") or held.get("removed") else None

    def commit_repair(self, plan, *, draft=None, keep_draft=False, fit=False):
        # Research, independently validated sections and unrelated provider
        # results stay available. Render keys already depend on the whole plan.
        # Review history outlives the repair. By default `plan` derives from the reviewed draft;
        # `keep_draft` (or a separately repaired `draft`) applies when only the base plan changed.
        with self.lock:
            stale = (PENDING, "independent-review-passed-v15")
            held, also = self.review_history(), {}
            if held is not None:
                if keep_draft and draft is None:
                    draft = held["plan"]
                target = plan if draft is None else draft
                held = dict(held, plan=target, layoutPending=bool(held.get("layoutPending") or fit or draft is not None))
                if draft is None or not keep_draft:
                    held["findings"] = []  # They describe text that has changed.
                also[PENDING] = pack(held)
                stale = stale[1:]
            dropped = sum(1 for key in stale if key in self.data)
            self._commit("validated_plan", pack(plan), stale, also)
        incidents.checkpoint("repaired", "validated_plan")
        incidents.checkpoint("invalidated", stale[0], dropped, "repair-committed")

    def _commit(self, key, packed, discard=(), also=None):
        if self.closed:
            return
        previous = self.data
        self.data = {k: v for k, v in previous.items() if k not in discard}
        self.data[key] = [digest(packed), packed]
        for other, value in (also or {}).items():
            self.data[other] = [digest(value), value]
        try:
            self.save()
        except BaseException:
            self.data = previous
            incidents.checkpoint("write-failed", key)
            raise
        incidents.checkpoint("saved", key)

    def get(self, key):
        with self.lock:
            try:
                checksum, value = self.data[key]
                if checksum == digest(value):
                    return unpack(value)
            except (KeyError, ValueError, TypeError, RecursionError):
                pass

    def put(self, key, value):
        packed = pack(value)
        with self.lock:
            self._commit(key, packed)
        return value


@contextmanager
def scope(job_id, inputs, force=False):
    token = current.set(Job(job_id, inputs, force))
    incidents.opened(current.get())
    try:
        yield
    finally:
        with _writer_lock:
            current.get().closed = True
        current.reset(token)


async def stage(key, fn, *args, **kwargs):
    job = current.get()
    if job is None:
        return await fn(*args, **kwargs)
    async with job.pending.setdefault(key, asyncio.Lock()):
        if getattr(job, "closed", False):
            raise asyncio.CancelledError()  # The request that owned this work has ended.
        value = job.get(key)
        incidents.checkpoint("miss" if value is None else "hit", key)
        if value is not None:
            return value
        value = await fn(*args, **kwargs)
        if value:
            job.put(key, value)
        return value


_renderer = None


def renderer_fingerprint():
    """Digest of the PDF engine source, so saved renders are redrawn after any layout change."""
    global _renderer
    if _renderer is None:
        sources = sorted(Path(__file__).parent.glob("*.py"))
        _renderer = hashlib.sha256(b"".join(p.name.encode() + p.read_bytes() for p in sources)).hexdigest()[:16]
    return _renderer


class InvalidRender(ValueError):
    """A local export can be regenerated without requesting new content."""


def render(fn, d, plan, template):
    job = current.get()
    if job is None:
        return fn(d, plan, template=template)
    key = "render_pdf:" + d["style"] + digest(plan) + ":" + renderer_fingerprint()
    value = job.get(key)
    if isinstance(value, bytes) and value.startswith(b"%PDF-"):
        incidents.checkpoint("hit", key)
        return value
    incidents.checkpoint("miss", key)
    rendered = fn(d, plan, template=template)
    with job.lock:
        # Renders from another engine revision can never be reused, and every save rewrites them.
        suffix = ":" + renderer_fingerprint()
        renders = [k for k in job.data if k.startswith("render_pdf:")]
        live = [k for k in renders if k.endswith(suffix)]
        for old in [k for k in renders if not k.endswith(suffix)] + live[:max(0, len(live) - 23)]:
            job.data.pop(old, None)
        incidents.checkpoint("invalidated", key, len(renders) - len(live), "engine-revision")
        incidents.checkpoint("invalidated", key, max(0, len(live) - 23), "render-eviction")
    # A malformed renderer response must never poison a retry.
    if not isinstance(rendered, bytes) or not rendered.startswith(b"%PDF-"):
        raise InvalidRender("The renderer returned an incomplete PDF.")
    return job.put(key, rendered)


class Drawing:
    """Record vector operations without capturing document-specific font subsets."""

    def __init__(self, canvas):
        self.stringWidth = canvas.stringWidth
        self.ops = []

    def beginPath(self):
        path = Drawing(self)
        return path

    def __getattr__(self, name):
        def record(*args, **kwargs):
            if name in ("setStrokeColor", "setFillColor"):
                args = (args[0].hexval(),)
            if name in ("drawPath", "clipPath"):
                args = (args[0].ops,)
            self.ops.append((name, args, kwargs))

        return record


def replay(canvas, ops):
    for name, args, kwargs in ops:
        if name in ("drawPath", "clipPath"):
            path = canvas.beginPath()
            replay(path, args[0])
            args = (path,)
        if name in ("setStrokeColor", "setFillColor"):
            from reportlab.lib.colors import HexColor

            args = (HexColor(args[0]),)
        if (
            name
            not in "drawPath clipPath setStrokeColor setFillColor setFont setLineWidth moveTo lineTo arc circle line rect restoreState roundRect saveState scale translate drawCentredString drawString drawRightString".split()
        ):
            raise ValueError("Invalid drawing command")
        getattr(canvas, name)(*args, **kwargs)


def diagram(fn):
    def draw(canvas, *args, **kwargs):
        job = current.get()
        if job is None:
            return fn(canvas, *args, **kwargs)
        # Saved drawing commands are valid only for the engine revision that produced them.
        suffix = "]:" + renderer_fingerprint()
        key = "diagrams[" + digest((args, kwargs)) + suffix
        ops = job.get(key)
        incidents.checkpoint("miss" if ops is None else "hit", key)
        if ops is None:
            with job.lock:
                stale = [k for k in job.data if k.startswith("diagrams[") and not k.endswith(suffix)]
                for old in stale:
                    job.data.pop(old, None)
            incidents.checkpoint("invalidated", key, len(stale), "engine-revision")
            recorder = Drawing(canvas)
            fn(recorder, *args, **kwargs)
            ops = job.put(key, recorder.ops)
        replay(canvas, ops)

    return draw
