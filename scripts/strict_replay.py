"""Strict offline replay of model responses.

Every response is bound to one case, stage, schema, set of content IDs, candidate revision,
evidence basis, reviewer criteria and attempt. A request that matches no binding fails the
replay. Nothing is ever synthesized here.

    python scripts/strict_replay.py cassette.json      # validate a cassette
    python scripts/strict_replay.py --capture DIR      # convert a live capture into a cassette

A replayed verdict exercises how the engine processes that verdict. It says nothing about how a
fresh reviewer would judge new material.
"""

import argparse
import copy
import gzip
import hashlib
import ipaddress
import json
import re
import socket
import sys
import threading
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PROVENANCE = ("recorded", "reconstructed", "synthetic")
EVIDENCE_KEYS = ("sources", "reading", "verifiedResults", "verifiedAssumptions", "verifiedSensitivity",
                 "calculatedAnalysis", "verifiedAnalysis", "studentNotes", "notes", "standardEquations",
                 "sourceMaterial", "variedCases", "variedInputs")


class ReplayViolation(AssertionError):
    """A strict replay rule was broken. Not a ValueError, so engine retry handlers do not treat it as model output."""

    def __init__(self, kind, message):
        super().__init__(f"{kind}: {message}")
        self.kind = kind


def digest(value, size=16):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:size]


# ------------------------------------------------------------------ request description

# (kind, marker in the prompt head, response field, item id field in the response)
KINDS = (
    ("plan", "ACADEMIC PREWRITING PLAN", "sections", None),
    ("analysis-repair", "ACADEMIC ANALYSIS REPAIR", None, None),
    ("code-repair", "ACADEMIC CODE REPAIR", "code", None),
    ("formula", "ANALYSIS FORMULA CHECK", "results", "symbol"),
    ("realism", "ANALYSIS REALISM CHECK", "results", "symbol"),
    ("validity", "ANALYSIS VALIDITY CHECK", "sound", None),
    ("objection", "ANALYSIS OBJECTION REVIEW", None, None),
    ("range", "ASSUMED INPUT RANGE", None, None),
    ("equations", "FOUNDATIONAL EQUATION REVIEW", "equations", "id"),
    ("credibility", "SOURCE CREDIBILITY CHECK", "results", "citation"),
    ("research-plan", "RESEARCH SEARCH PLAN", "queries", None),
    ("screen", "SOURCE RELEVANCE SCREEN", "results", "id"),
    ("indicator", "OFFICIAL INDICATOR CHOICE", None, None),
    ("classify", "classify the academic subject", "disciplines", None),
    ("review", "INDEPENDENT ACADEMIC REVIEW", "reviews", None),
    ("technical", "TECHNICAL CORRECTNESS CHECK", "results", "id"),
    ("absolute", "ABSOLUTE CLAIM CHECK", "results", "id"),
    ("statistic", "PUBLISHED STATISTIC CHECK", "results", "id"),
    ("entailment", "CITATION ENTAILMENT CHECK", "results", "id"),
    ("coherence", "PARAGRAPH COHERENCE CHECK", "results", "id"),
    ("fidelity", "REPAIRED PARAGRAPH CHECK", "results", "id"),
    ("substance", "REPORT SUBSTANCE REVIEW", "defects", None),
    ("repair", "TARGETED ACADEMIC REPAIR", "changes", None),
    ("rewrite", "WHOLE-PARAGRAPH REPAIR", "changes", None),
    ("balance", "SOURCE-GROUNDED PAGE BALANCE", "additions", None),
    ("writing", '"pages":[{"pageId"', "pages", "pageId"),
    ("outline", "publication-grade undergraduate report", "abstract", None),
    ("summary", '"abstract":["..."],"conclusion"', "abstract", None),
    ("figure-repair", "Repair ONLY the specified figure", None, None),
    ("claim-recovery", '"replacements"', "replacements", None),
    ("condense", "Treat the paragraphs as data", None, None),
    ("expand", '"pages":[{"page":number', "pages", "page"),
    ("fixes", '"fixes"', "fixes", None),
    ("table-repair", '{"table":{"title"', "table", None),
)
SCHEMA = {kind: (name, key) for kind, _, name, key in KINDS}
SCHEMA["search"] = (None, None)
INDEPENDENT = frozenset({"writing", "review", "technical", "absolute", "statistic", "entailment", "coherence",
                         "fidelity", "substance", "rewrite"})


def kind_of(prompt, search=False):
    if search:
        return "search"
    head = str(prompt or "")[:240]
    for kind, marker, _, _ in KINDS:
        if head.startswith(marker) or (not marker[0].isupper() and marker in head) or \
                (marker.startswith("Repair ONLY") or marker.startswith("Treat the")) and marker in head:
            return kind
    return ""


def _rows(payload, name, key):
    rows = payload.get(name)
    return [str(r.get(key)) for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def content_ids(kind, payload):
    if not isinstance(payload, dict):
        return ()
    if kind == "review":
        return tuple(sorted(payload.get("sections") or {}))
    if kind in ("technical", "absolute", "statistic", "coherence", "fidelity"):
        return tuple(sorted(_rows(payload, "statements", "id")))
    if kind == "entailment":
        return tuple(sorted(_rows(payload, "claims", "id")))
    if kind in ("formula", "realism", "validity"):
        return tuple(sorted(_rows(payload, "steps", "symbol")))
    if kind == "credibility":
        return tuple(sorted(_rows(payload, "sources", "citation")))
    if kind == "screen":
        return tuple(sorted(_rows(payload, "candidates", "id")))
    if kind == "equations":
        return tuple(sorted(_rows(payload, "equations", "id")))
    if kind == "substance":
        return tuple(sorted(_rows(payload, "report", "block")))
    if kind in ("repair", "balance"):
        return tuple(sorted(payload.get("blocks") or {}))
    if kind == "rewrite":
        return tuple(sorted(payload.get("paragraphs") or {}))
    if kind == "writing":
        return tuple(sorted(_rows(payload, "pages", "pageId")))
    if kind == "expand":
        return tuple(sorted(_rows(payload, "pages", "page")))
    if kind == "plan":
        return tuple(sorted(_rows(payload, "sections", "id")))
    return ()


@dataclass(frozen=True)
class Binding:
    case: str
    stage: str
    schema: str
    ids: tuple
    revision: str
    evidence: str
    criteria: str
    attempt: int = 0

    def scope(self):
        return (self.case, self.stage, self.schema, self.ids)

    def content(self):
        return (self.case, self.stage, self.schema, self.ids, self.revision, self.evidence, self.criteria)

    @classmethod
    def load(cls, row):
        missing = [k for k in cls.__dataclass_fields__ if k not in row]
        if missing:
            raise ReplayViolation("malformed", f"binding lacks {missing}")
        return cls(**{**row, "ids": tuple(row["ids"])})


def describe(case, prompt, payload, search=False, attempt=0):
    kind = kind_of(prompt, search)
    if not kind:
        raise ReplayViolation("unrecognized", f"no known request kind for {str(prompt)[:80]!r}")
    body = payload if isinstance(payload, dict) else {"value": payload}
    evidence = {k: body[k] for k in EVIDENCE_KEYS if k in body}
    candidate = {k: v for k, v in body.items() if k not in EVIDENCE_KEYS}
    return Binding(case=case, stage=kind, schema=f"{kind}/{SCHEMA[kind][0] or 'object'}",
                   ids=content_ids(kind, body), revision=digest(candidate), evidence=digest(evidence),
                   criteria=digest(str(prompt)), attempt=attempt)


def check_response(binding, payload, response):
    """Refuse a response that does not answer exactly the request it is bound to."""
    kind = binding.stage
    if kind == "search":
        if not isinstance(response, list):
            raise ReplayViolation("schema", "search response must be a list")
        return
    if not isinstance(response, dict):
        raise ReplayViolation("schema", f"{kind} response must be an object")
    name, key = SCHEMA[kind]
    if name and name not in response:
        raise ReplayViolation("schema", f"{kind} response lacks '{name}'")
    wanted = set(binding.ids)
    if key:
        rows = response[name]
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ReplayViolation("schema", f"{kind}.{name} must be a list of objects")
        got = [str(r.get(key)) for r in rows]
        if len(got) != len(set(got)):
            raise ReplayViolation("duplicated", f"{kind} answers one id twice")
        if set(got) - wanted:
            raise ReplayViolation("wrong-scope", f"{kind} answers unrequested ids {sorted(set(got) - wanted)}")
        if wanted - set(got):
            raise ReplayViolation("missing", f"{kind} omits ids {sorted(wanted - set(got))}")
    elif kind == "review":
        snapshot = payload.get("snapshot")
        if snapshot and response.get("snapshot") != snapshot:
            raise ReplayViolation("stale", "review response names another snapshot")
        got = set(response["reviews"]) if isinstance(response["reviews"], dict) else set()
        if got - wanted:
            raise ReplayViolation("wrong-scope", f"review answers unrequested sections {sorted(got - wanted)}")
        if wanted - got:
            raise ReplayViolation("missing", f"review omits sections {sorted(wanted - got)}")
        for sid, answer in response["reviews"].items():
            for claim in (answer or {}).get("claims") or []:
                ref = str(claim.get("statement") or "")
                if snapshot and "@" in ref and ref.rsplit("@", 1)[1] != snapshot:
                    raise ReplayViolation("stale", f"claim in {sid} names another snapshot")
    elif kind in ("repair", "rewrite", "balance"):
        got = set(response[name]) if isinstance(response[name], dict) else set()
        allowed = wanted | {b for s in (payload.get("dependentSummaries") or {}).values() for b in s.get("blocks", {})}
        if got - allowed:
            raise ReplayViolation("wrong-scope", f"{kind} changes unrequested blocks {sorted(got - allowed)}")
    elif kind == "substance":
        got = {str(d.get("block")) for d in response["defects"] if isinstance(d, dict)}
        if got - wanted:
            raise ReplayViolation("wrong-scope", f"substance names unknown blocks {sorted(got - wanted)}")
    elif kind == "claim-recovery" and isinstance(payload.get("items"), list):
        if len(response["replacements"]) != len(payload["items"]):
            raise ReplayViolation("missing", "claim recovery needs one replacement per item")


@dataclass
class Entry:
    binding: Binding
    response: object
    provenance: str = "synthetic"
    group: str = ""          # entries of one group may be served in any order
    optional: str = ""       # reason this later response may stay unused after early recovery
    malformed: bool = False  # deliberately invalid response, served without the shape check
    error: str = ""          # provider error code to raise instead of answering


@dataclass
class StrictReplay:
    case: str
    entries: list = field(default_factory=list)
    ordered: bool = True

    def __post_init__(self):
        self._index, self._used, self._seen = {}, set(), {}
        self.trace, self.violations = [], []
        self._lock = threading.Lock()
        for n, entry in enumerate(self.entries):
            b = entry.binding
            if b.case != self.case:
                raise ReplayViolation("wrong-scope", f"entry {n} belongs to case {b.case!r}")
            if entry.provenance not in PROVENANCE:
                raise ReplayViolation("malformed", f"entry {n} has provenance {entry.provenance!r}")
            if b.stage not in SCHEMA:
                raise ReplayViolation("unrecognized", f"entry {n} has unknown stage {b.stage!r}")
            if entry.response is None and not entry.error:
                raise ReplayViolation("missing", f"entry {n} has no response")
            if b in self._index:
                raise ReplayViolation("duplicated", f"entries {self._index[b]} and {n} share one binding")
            self._index[b] = n

    # -------------------------------------------------------------- serving
    def fail(self, kind, message):
        self.violations.append(f"{kind}: {message}")
        raise ReplayViolation(kind, message)

    def _ready(self, n):
        if not self.ordered:
            return True
        group = self.entries[n].group
        for m in range(n):
            other = self.entries[m]
            if m in self._used or other.optional or (group and other.group == group):
                continue
            return False
        return True

    def _explain(self, want):
        same = [e.binding for e in self.entries if e.binding.scope() == want.scope()]
        label = f"{want.stage}{list(want.ids)[:6]}"
        if any(b.content() == want.content() for b in same):
            return "duplicated", f"{label} requested again (attempt {want.attempt}) with no further response"
        for b in same:
            if b.revision == want.revision and b.evidence != want.evidence:
                return "wrong-scope", f"{label}: recorded response rests on another evidence basis"
            if b.revision == want.revision and b.criteria != want.criteria:
                return "wrong-scope", f"{label}: recorded response used other reviewer criteria"
        if same:
            return "stale", f"{label}: recorded responses cover another candidate revision"
        if any(e.binding.stage == want.stage for e in self.entries):
            return "wrong-scope", f"{label}: no response is bound to these content ids"
        return "unrecognized", f"{label}: this case expects no such request"

    def serve(self, prompt, payload, search=False):
        with self._lock:
            try:
                base = describe(self.case, prompt, payload, search)
            except ReplayViolation as exc:
                self.fail(exc.kind, str(exc))
            attempt = self._seen.get(base.content(), 0)
            want = Binding(**{**asdict(base), "attempt": attempt})
            n = self._index.get(want)
            if n is None:
                self.fail(*self._explain(want))
            entry = self.entries[n]
            if not self._ready(n):
                self.fail("out-of-order", f"{want.stage} (entry {n}) arrived before an earlier required call")
            if not entry.error and not entry.malformed:
                try:
                    check_response(want, payload, entry.response)
                except ReplayViolation as exc:
                    self.fail(exc.kind, str(exc))
            self._used.add(n)
            self._seen[base.content()] = attempt + 1
            self.trace.append(dict(entry=n, stage=want.stage, ids=list(want.ids), revision=want.revision,
                                   attempt=attempt, provenance=entry.provenance, error=entry.error))
        if entry.error:
            raise provider_error(entry.error)
        return copy.deepcopy(entry.response)

    async def __call__(self, prompt, payload, search=False, timeout=60.0):
        return self.serve(prompt, payload, search)

    # -------------------------------------------------------------- completion
    def finish(self, recovered_early=False):
        """Raise unless every required call happened and no violation was swallowed."""
        if self.violations:
            raise ReplayViolation("violations", "; ".join(self.violations[:8]))
        unused = [n for n in range(len(self.entries)) if n not in self._used]
        required = [n for n in unused if not (self.entries[n].optional and recovered_early)]
        if required:
            raise ReplayViolation("missing", "expected calls never made: " + ", ".join(
                f"{n}:{self.entries[n].binding.stage}" for n in required[:10]))
        return dict(case=self.case, mode="strict", calls=len(self.trace),
                    provenance=sorted({t["provenance"] for t in self.trace}),
                    unused=[dict(entry=n, stage=self.entries[n].binding.stage, reason=self.entries[n].optional)
                            for n in unused],
                    limitation="Replayed verdicts test verdict processing only.")

    def dump(self, path):
        rows = [dict(asdict(e), binding=asdict(e.binding)) for e in self.entries]
        raw = json.dumps(dict(case=self.case, ordered=self.ordered, entries=rows), ensure_ascii=False).encode()
        Path(path).write_bytes(gzip.compress(raw, mtime=0) if str(path).endswith(".gz") else raw)

    @classmethod
    def load(cls, path):
        raw = Path(path).read_bytes()
        data = json.loads(gzip.decompress(raw) if str(path).endswith(".gz") else raw)
        return cls(data["case"], [Entry(**{**r, "binding": Binding.load(r["binding"])}) for r in data["entries"]],
                   data.get("ordered", True))


def provider_error(code):
    error = ValueError(f"Replayed provider failure {code}.")
    error.provider_failure, error.provider_code = True, code
    return error


class Recorder:
    """Authoring aid: freezes the answers of a scenario author into a cassette. Its own run is not evidence."""

    def __init__(self, case, author, provenance="synthetic"):
        self.case, self.author, self.provenance = case, author, provenance
        self.entries, self._seen, self._group = [], {}, 0

    def add(self, prompt, payload, response, search=False, **extra):
        base = describe(self.case, prompt, payload, search)
        attempt = self._seen.get(base.content(), 0)
        self._seen[base.content()] = attempt + 1
        if base.stage not in INDEPENDENT:
            self._group += 1
        group = f"g{self._group}" if base.stage in INDEPENDENT else ""
        self.entries.append(Entry(Binding(**{**asdict(base), "attempt": attempt}), copy.deepcopy(response),
                                  extra.pop("provenance", self.provenance), group=group, **extra))

    async def __call__(self, prompt, payload, search=False, timeout=60.0):
        try:
            response = await (self.author(prompt, payload, search=True) if search else self.author(prompt, payload))
        except ValueError as exc:
            if getattr(exc, "provider_code", ""):
                self.add(prompt, payload, None, search, error=exc.provider_code)
            raise
        self.add(prompt, payload, response, search)
        return response

    def cassette(self):
        return StrictReplay(self.case, list(self.entries))


def from_capture(folder):
    """A cassette of the recorded logical calls of one live capture. Prompts there are truncated to 300
    characters, so `criteria` is compared on that prefix by `CapturedReplay`."""
    folder = Path(folder)
    rec = Recorder(folder.name, None, "recorded")
    skipped, payloads = 0, []
    for line in (folder / "logical.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        payload = json.loads(row["payload"]) if isinstance(row["payload"], str) else row["payload"]
        prompt = row["ins"][:240]
        if not kind_of(prompt):
            skipped += 1
            continue
        payloads.append(payload)
        if row.get("err"):
            rec.add(prompt, payload, None, error=row["err"])
        else:
            # Recorded answers keep their real defects; the engine must judge them.
            rec.add(prompt, payload, row.get("out") if row.get("out") is not None else {}, malformed=True)
    replay = CapturedReplay(folder.name, rec.entries, ordered=False)
    replay.payloads = payloads
    return replay, skipped


class CapturedReplay(StrictReplay):
    def serve(self, prompt, payload, search=False):
        payload = json.loads(json.dumps(payload, default=str))
        try:
            return super().serve(str(prompt)[:240], payload, search)
        except ReplayViolation:
            kind = kind_of(prompt, search)
            old = next((p for e, p in zip(self.entries, getattr(self, "payloads", [])) if e.binding.stage == kind),
                       None)
            if isinstance(old, dict) and isinstance(payload, dict) and not hasattr(self, "changed"):
                self.changed = sorted(k for k in set(old) | set(payload) if old.get(k) != payload.get(k))
            raise


# ------------------------------------------------------------------ isolation

def _local(address):
    host = address[0] if isinstance(address, tuple) else address
    if not isinstance(host, str):
        return True
    if host in ("localhost", "testserver", ""):
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


@contextmanager
def no_network():
    """Refuse every non-loopback connection and fail on exit if one was attempted."""
    attempts = []
    connect, connect_ex, resolve = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def guard(real):
        def wrapped(self, address):
            if not _local(address):
                attempts.append(str(address))
                raise OSError("outbound network access is blocked in replay")
            return real(self, address)
        return wrapped

    def lookup(host, *args, **kwargs):
        name = host.decode() if isinstance(host, bytes) else host
        if name is not None and not _local(name):
            attempts.append(str(name))
            raise socket.gaierror("name resolution is blocked in replay")
        return resolve(host, *args, **kwargs)

    socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = guard(connect), guard(connect_ex), lookup
    try:
        yield attempts
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, resolve
    if attempts:
        raise ReplayViolation("network", f"unexpected outbound attempts: {sorted(set(attempts))[:5]}")


class VirtualClock:
    """Deterministic monotonic clock."""

    def __init__(self, start=1000.0):
        self.now = float(start)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds
        return self.now

    async def sleep(self, seconds, result=None):
        self.advance(max(0.0, seconds))
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cassette", nargs="?", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    skipped = 0
    if args.capture:
        replay, skipped = from_capture(args.capture)
        if args.out:
            replay.dump(args.out)
    elif args.cassette:
        replay = StrictReplay.load(args.cassette)
    else:
        parser.error("give a cassette or --capture")
    stages = {}
    for e in replay.entries:
        stages[e.binding.stage] = stages.get(e.binding.stage, 0) + 1
    print(json.dumps(dict(case=replay.case, entries=len(replay.entries), unrecognized=skipped, stages=stages),
                     indent=1))
    return 1 if skipped else 0


if __name__ == "__main__":
    raise SystemExit(main())
