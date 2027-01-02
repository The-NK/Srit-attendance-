"""Index every recorded V15 occurrence without deduplicating any of them away.

Usage:
  python scripts/index_failure_corpus.py [capture_dir ...] [--out DIR] [--anchors FILE]
  python scripts/index_failure_corpus.py --apply-anchors [--out DIR] [--anchors FILE]

Layers: `fixture` (entries of tests/fixtures), `archive` (raw records under docs/, before the
deduplication of scripts/build_failure_corpus.py) and `capture` (optional live capture folders
holding metrics.json, logical.jsonl and calls.jsonl). From calls.jsonl only the stage, status,
error kind and duration are read.

Anchor results (default docs/live-verification-v15/accelerated/preflight-anchor-results.json):
  {"live9c": {"reconstructed_integration": "PASS", "recorded_full_flow": "FAIL"},
   "live9d": {"recorded_full_flow": "PASS", "apply_to": "all"},
   "run43/b01-rainwater": {"reconstructed_integration": "BLOCKED", "apply_to": ["report_attempt"]},
   "<occurrence_id>": {"fresh_live": "FAIL"}}
A key is an `anchor` or an `occurrence_id`. An anchor fills only its primary row (the run-level
row) unless `apply_to` is "all" or a list of scopes. An occurrence_id overrides its anchor.
`--apply-anchors` rewrites the existing index, so the capture folders are not needed again.

Per-occurrence results from scripts/replay_open_occurrences.py (preflight-open-replay.json) fill the
component columns of replayable rows that no existing test covers.
"""

import argparse
import collections
import copy
import csv
import gzip
import hashlib
import io
import json
import logging
import re
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DOCS = ROOT / "docs" / "live-verification-v15"
ACCEL = DOCS / "accelerated"
CORPUS = ROOT / "tests" / "fixtures" / "v15_failure_corpus.json.gz"
CODE_CASE = ROOT / "tests" / "fixtures" / "live9e_code_recovery.json"
INDEX_NAME = "preflight-corpus-index.json.gz"
SUMMARY_NAME = "preflight-corpus-summary.json"
ANCHOR_NAME = "preflight-anchor-results.json"
REPLAY_NAME = "preflight-open-replay.json"
LONG_WAIT = 721
EVIDENCE = ("component", "reconstructed_integration", "recorded_full_flow", "fresh_live")
ANCHOR_COLUMNS = EVIDENCE[1:]
ANCHOR_VALUES = ("PASS", "FAIL", "BLOCKED", "PARTIAL", "NOT_RUN", "NOT_APPLICABLE")
COLUMNS = ("occurrence_id", "layer", "family", "anchor", "primary", "source", "locator", "revision", "scope",
           "kind", "outcome", "category", "status", "elapsed", "tags", "dedup_group", "duplicate_of",
           "same_attempt_as", "fixture_ref", "replayable", "replay_boundary", "missing_context",
           *EVIDENCE, "component_check")
SUCCESS = {"succeeded", "passed", "accepted"}
EARLIER = {"failures": 326, "findings": 550, "source": "docs/live-verification-v15/accelerated/systemic-reliability.md"}
DISPUTED = {"live9d"}  # final-readiness.md: exports verified, independent check found academic defects

DEFINITIONS = {
    "raw": "Number of indexed occurrences. Every occurrence keeps its own row, including duplicates.",
    "deduplicated": "Number of distinct dedup_group values in the counted set. Failures and blocking findings use "
                    "the builder's key: (origin, case, message) for failures and (category, message, evidence) for "
                    "findings. Other rows group identical content of the same scope.",
    "duplicate_of": "First row of the same layer with the same dedup_group. Fixture rows never mark raw rows as duplicates.",
    "fixture_ref": "Fixture row with the same dedup_group, when one exists.",
    "same_attempt_as": "First row recording the same run and case. The builder keys failures.json by file path, so one "
                       "failed attempt can appear as two distinct corpus failures.",
    "replayable": "The recorded inputs are enough to re-execute the named replay_boundary offline. This is often a "
                  "component boundary and does not imply a full-flow replay.",
    "missing_context": "Rows that cannot be replayed at any boundary because required context is unavailable. "
                       "Equals raw minus replayable. Each row lists what is unavailable.",
    "partial_context": "Replayable rows that still lack some wider context, such as the original provider trace.",
    "control": "A recorded success at the row's own scope. A control inside a failed run is not a successful report.",
    "disputed": "The run exported a report, but an independent check recorded academic defects.",
    "response_returned": "A model returned output. Whether the pipeline accepted it is not recorded.",
    "elapsed": "Recorded seconds, or null when not recorded.",
    "component": "Result of running the existing test's check on this row while indexing. VIA_FIXTURE_* means the "
                 "existing test exercises identical content through fixture_ref. Other values come from the per-occurrence "
                 "replay in preflight-open-replay.json, which defines them. NOT_RUN means no check covers it.",
    "open_replay": "Replayable rows covered by scripts/replay_open_occurrences.py. `unreplayable` counts rows that "
                   "turned out to lack context; their missing_context names it. Stage results are not full-flow results.",
    "reconstructed_integration": "Supplied through anchor results only.",
    "recorded_full_flow": "Supplied through anchor results only.",
    "fresh_live": "Supplied through anchor results only. Historical outcomes stay in `outcome`.",
    "builder_scope": "Raw failures and blocking findings from the sources the corpus builder reads. live9e is "
                     "included here when captured, although the committed corpus predates it.",
    "long_wait_721s": f"Recorded elapsed time of at least {LONG_WAIT} seconds.",
}
EXCLUDED = {
    "key-inventory*": "credential inventory",
    "*-usage.json": "per-key usage counters",
    "run.log": "free-text log of attempts already indexed",
    "error.txt, summary.json, metrics.json inside run folders": "copies of the attempt outcome",
    "execution-ledger.json": "derived from the same attempts; used only to look up revisions",
    "custom.json, benchmark/*": "input case definitions",
    "revision files, artifact-manifest.json, scheduled-live-pin.json, openrouter-free-catalog.json": "metadata",
    "docs/v10-pages.csv": "layout measurements without outcomes",
    "drafts, exports, images, runner scripts": "artifacts of indexed attempts or tooling",
    "checkpoint outputs other than unresolved reviews": "indexed as one row per checkpoint",
    "markdown narratives": "only the curated timing and defect records listed in the indexer are included",
}

# (file, unique marker, anchor, revision, scope, kind, outcome, category, elapsed, tags)
NARRATIVE = [
    ("accelerated/release-decision.md", "The original student draft was unavailable.", "INC-00", None,
     "report_attempt", "failure", "failed", "PERFORMANCE_EVIDENCE_REQUIRED", None, ["original-draft-unavailable"]),
    ("accelerated/release-decision.md", "about 214 s for one 9-page smoke run", "smoke-9p-214s", None,
     "report_attempt", "reported", "outcome_unrecorded", "smoke-9-page", 214, ["smoke_214s", "approximate_elapsed"]),
    ("accelerated/release-decision.md", "| 272.86 s |", "live-70c2d85-9p", "70c2d85", "report_attempt", "failure",
     "failed", "ACADEMIC_VERIFICATION_INCOMPLETE", 272.86, ["later_unsuccessful"]),
    ("accelerated/release-decision.md", "| 1225.91 s |", "live-70c2d85-17p", "70c2d85", "report_attempt", "failure",
     "failed", "probe-call-cap", 1225.91, ["later_unsuccessful", "revision_uncertain"]),
    ("accelerated/release-decision.md", "| 24 | Mini project", "live-70c2d85-24p", "70c2d85", "report_attempt",
     "skipped", "not_run", "quota-exhausted", None, []),
    ("ai-agents-live-smoke.md", "The first submission created draft", "ai-agents-smoke-1", None, "report_attempt",
     "failure", "failed", "code-repair", None, []),
    ("ai-agents-live-smoke.md", "A later resume reused the saved research", "ai-agents-smoke-2", None,
     "report_resume", "failure", "failed", "review-repair-unchanged", None, []),
    ("ai-agents-live-smoke.md", "A further resume stopped", "ai-agents-smoke-3", None, "report_resume", "failure",
     "failed", "method-labelled-computed", None, []),
    ("ai-agents-live-smoke.md", "completed in 120 seconds", "ai-agents-smoke-4", None, "report_resume", "control",
     "succeeded", "resumed-draft", 120, ["resumed"]),
    ("ai-agents-evidence-closure.md", "Harness 328.04 seconds", "ai-agents-gate", "943d3d2", "report_attempt",
     "control", "succeeded", "smoke-17-page", 328.04, ["partly-lightweight-models"]),
    ("accelerated/final-readiness.md", "are the same DOI", "live9d", None, "manual_finding", "finding",
     "defect_raised", "duplicate-reference", None, ["test:plan"]),
    ("accelerated/final-readiness.md", "holds one sentence that refers to deleted text", "live9d", None,
     "manual_finding", "finding", "defect_raised", "incomplete-section", None, ["test:plan"]),
    ("accelerated/final-readiness.md", "sits in the middle of a paragraph", "live9d", None, "manual_finding",
     "finding", "defect_raised", "figure-pointer-placement", None, []),
    ("accelerated/final-readiness.md", "disappeared when unchanged text", "live9d", None, "manual_finding",
     "finding", "defect_raised", "lost-finding", None, ["test:conclusion"]),
    ("accelerated/final-readiness.md", "when the clock moves backwards", "live9d", None, "manual_finding",
     "finding", "defect_raised", "code-boundary", None, ["test:artifact"]),
    ("accelerated/final-readiness.md", "is true by construction", "live9d", None, "manual_finding", "finding",
     "defect_raised", "tautological-check", None, []),
    ("accelerated/final-readiness.md", "labels a token flow", "live9d", None, "manual_finding", "finding",
     "defect_raised", "diagram-semantics", None, ["test:artifact"]),
    ("accelerated/final-readiness.md", "Some citations overstate", "live9d", None, "manual_finding", "finding",
     "defect_raised", "citation-overstatement", None, []),
]


def load(path):
    raw = Path(path).read_bytes()
    if str(path).endswith(".gz"):
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8-sig"))


def text(path):
    raw = Path(path).read_bytes()
    if str(path).endswith(".gz"):
        raw = gzip.decompress(raw)
    return raw.decode("utf-8-sig", errors="replace")


def jsonl(path):
    return [json.loads(line) for line in text(path).splitlines() if line.strip()]


def rel(path):
    return Path(path).relative_to(ROOT).as_posix()


def files(root, pattern):
    return sorted((p for p in Path(root).rglob(pattern) if p.is_file()), key=lambda p: p.as_posix().lower())


def group(*parts):
    return "g" + hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def code(value, limit=48):
    """Short sanitized label."""
    label = re.sub(r"[^A-Za-z0-9_.:/-]+", "-", str(value if value is not None else "")).strip("-")
    label = re.sub(r"[0-9a-fA-F]{12,}", "x", label)
    return label[:limit] or "unspecified"


def revision(value):
    value = str(value or "")
    return value if re.fullmatch(r"[0-9a-f]{7,40}", value) else "unknown"


def seconds(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def run_outcome(status, error=None, ok=True, name=None):
    if error or not isinstance(status, int) or status >= 400 or ok is False:
        return "failure", "failed"
    if status != 200:
        return "reported", "outcome_unrecorded"
    if name in DISPUTED:
        return "disputed", "exported_with_defects"
    return "control", "succeeded"


class Index:
    def __init__(self):
        self.rows, self.ids, self.first, self.fixture, self.attempts = [], set(), {}, {}, {}

    def add(self, layer, family, anchor, source, locator, scope, kind, outcome, key, *, rev=None, category="",
            status=None, elapsed=None, tags=(), boundary=None, missing=(), component="NOT_RUN", check="",
            primary=False, attempt=None, oid=None):
        oid = oid or f"{layer}:{source}#{locator}"
        if oid in self.ids:
            raise ValueError(f"duplicate occurrence id {oid}")
        self.ids.add(oid)
        rev = revision(rev)
        missing = list(missing)
        if rev == "unknown" and "revision" not in missing:
            missing.append("revision")
        tags = list(tags)
        elapsed = seconds(elapsed)
        if elapsed is not None and elapsed >= LONG_WAIT:
            tags.append("long_wait_721s")
        first = self.first.setdefault((layer, key), oid)
        ref = ""
        if layer == "fixture":
            self.fixture.setdefault(key, (oid, component, check))
        elif key in self.fixture:
            ref, result, name = self.fixture[key]
            if component == "NOT_RUN" and result != "NOT_RUN":
                component, check = "VIA_FIXTURE_" + result, name
        same = self.attempts.setdefault((layer, attempt), oid) if attempt else oid
        row = dict(occurrence_id=oid, layer=layer, family=family, anchor=anchor, primary=primary, source=source,
                   locator=locator, revision=rev, scope=scope, kind=kind, outcome=outcome,
                   category=code(category) if category != "" else "", status=status, elapsed=elapsed, tags=tags,
                   dedup_group=key, duplicate_of="" if first == oid else first,
                   same_attempt_as="" if same == oid else same, fixture_ref=ref, replayable=bool(boundary),
                   replay_boundary=boundary or "none", missing_context=missing, component=component,
                   reconstructed_integration="NOT_RUN", recorded_full_flow="NOT_RUN", fresh_live="NOT_RUN",
                   component_check=check)
        self.rows.append(row)
        return row


# ------------------------------------------------------------------ component checks

def verdict(fn, *args):
    try:
        fn(*args)
    except BaseException as exc:  # pytest.fail raises a BaseException subclass
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        return "FAIL"
    return "PASS"


def check_failure(t, row):
    error = ValueError(row["message"])
    kind, _ = t.recovery_engine.classify(row["code"], error)
    passes = 0
    while t.recovery_engine.should_retry(kind, passes, False):
        passes += 1
        assert passes <= t.recovery_engine.MAX_RECOVERIES
    if kind == t.recovery_engine.ACADEMIC:
        assert not t.recovery_engine.should_retry(kind, 1, True)
        masked = ValueError(row["message"])
        masked.provider_failure, masked.provider_code = True, "AI_RATE_LIMIT"
        assert t.recovery_engine.classify(row["code"], masked)[0] == t.recovery_engine.QUOTA
    assert t.recovery_budget.signature(row["code"], error) == t.recovery_budget.signature(
        row["code"], ValueError(row["message"].upper()))


def check_finding(t, row):
    f = row["finding"]
    assert t.recurrence.key(f) == t.recurrence.key(dict(f, block="42.7", page=42))
    assert t.recurrence.recurring([f], [f]) == [f]
    assert t.review.classify_finding(f)
    assert row["kind"] in ("caseStudy", "mini", "seminar")
    f, view = t.alone(row)
    ledger = t.fl.Ledger("replay")
    first = t.passing(view)
    first[f["sectionId"]] = dict(verdict="fail", claims=[], findings=[f])
    ledger.apply(view, first, [])
    again, _ = ledger.apply(copy.deepcopy(view), t.passing(view), [])
    assert [g["message"] for g in t.blocking(again)] == [f["message"]]
    fixed = copy.deepcopy(view)
    fixed[f["sectionId"]]["blocks"][f["block"]] = t.REPLACEMENT
    after, _ = ledger.apply(fixed, t.passing(fixed), [])
    assert not t.blocking(after) and not ledger.open_entries()


def check_code(c, source, solved):
    out = c.plan.recover_code(source, solved)
    if c.plan.code_issue(out, solved, planning=True):
        return "UNRECOVERED"
    assert c.checks(out) == c.checks(c.code_layout.renamed_discards(source))
    assert ".clear()" in out
    return "RECOVERED"


# ------------------------------------------------------------------ builder-compatible extraction

class Extractor:
    """Runs the builder's own normalization and keeps every occurrence it sees."""

    def __init__(self):
        from scripts import build_failure_corpus as b
        self.b = b
        outer = self

        class Keep(b.Corpus):
            def once(self, *parts):
                outer.last = group(*parts)
                return True

            def finding(self, origin, kind, f, inventory=None):
                before = len(self.findings)
                super().finding(origin, kind, f, inventory)
                if len(self.findings) > before:
                    outer.kept.append((outer.last, self.findings[-1]))

        self.Keep, self.last, self.kept = Keep, None, []

    def failure(self, origin, case, status, error):
        corpus = self.Keep()
        corpus.failure(origin, case, status, error)
        return (self.last, corpus.failures[0]) if corpus.failures else (None, None)

    def finding(self, origin, kind, f, inventory=None):
        self.kept = []
        self.Keep().finding(origin, kind, f, inventory)
        return self.kept[0] if self.kept else (None, None)

    def checks(self, origin, kind, row, payload):
        self.kept = []
        self.b.checks(self.Keep(), origin, kind, row, payload)
        return self.kept[0] if self.kept else (None, None)


def failure_key(row):
    return group("failure", row["origin"], row["case"], row["message"])


def finding_key(f):
    return group("finding", str(f.get("category") or "other"), f.get("message"), str(f.get("evidence") or ""))


def history(record):
    for h, step in enumerate(record.get("history") or []):
        for i, f in enumerate((step.get("findings") or []) if isinstance(step, dict) else []):
            yield f"history[{h}].findings[{i}]", f
    for i, f in enumerate(record.get("findings") or []):
        yield f"findings[{i}]", f


NO_TRACE = ["draft-state-at-failure", "provider-trace"]


def attempt_of(origin, case):
    origin = str(origin)
    hit = re.search(r"run\d+", origin)
    if hit:
        return f"{hit[0]}/{case}"
    return origin if origin == case else f"{origin}/{case}"


class Builder:
    def __init__(self):
        self.ix = Index()
        self.ex = Extractor()
        self.revs, self.times, self.live = {}, {}, {}
        self.tests = {}
        for a in load(DOCS / "attempts.json"):
            self.times[f"{a['run']}/{a['case']}"] = a.get("seconds")
            if a.get("commit"):
                self.revs[a["run"]] = a["commit"]
        for run, entry in (load(DOCS / "execution-ledger.json").get("runs") or {}).items():
            if entry.get("commit"):
                self.revs.setdefault(run, entry["commit"])
        for p in files(DOCS, "*revision*"):
            hit = re.search(r"run\d+", rel(p))
            if hit:
                self.revs.setdefault(hit[0], load(p).get("commit"))
        for p in files(DOCS, "response-run*-h03.json"):
            self.times.setdefault(re.search(r"run\d+", p.name)[0] + "/h03-green-revolution", load(p).get("seconds"))
        for p in files(ACCEL, "live-9*-metrics.json"):
            data = load(p)
            entries = [(data["name"], "", data)] if "status" in data else [(k, k + ".", v) for k, v in data.items()]
            for name, prefix, m in entries:
                self.live[name] = (p, prefix, m)
                self.revs[name] = m.get("commit")
                self.times[name] = m.get("seconds")

    def rev(self, name):
        hit = re.search(r"run\d+|live9[a-z]", str(name))
        return self.revs.get(hit[0]) if hit else None

    # ---------------------------------------------------------- fixtures
    def fixtures(self):
        from tests import test_v15_code_recovery as c, test_v15_failure_replay as t
        from tests.legacy_pipeline import pipeline_for
        corpus, src, ix = load(CORPUS), rel(CORPUS), self.ix
        with pipeline_for("test_v15_failure_replay"):
            for i, row in enumerate(corpus["failures"]):
                anchor = attempt_of(row["origin"], row["case"])
                ix.add("fixture", "fixture_failure", anchor, src, f"failures[{i}]", "report_attempt", "failure",
                       "failed", failure_key(row), rev=self.rev(row["origin"]),
                       category=row["code"] or "no-code", status=row["status"], elapsed=self.times.get(anchor),
                       boundary="recovery-classification", missing=NO_TRACE, attempt=anchor,
                       component=verdict(check_failure, t, row), check="bounded-recovery")
            for i, row in enumerate(corpus["findings"]):
                f = row["finding"]
                ix.add("fixture", "fixture_finding", row["origin"], src, f"findings[{i}]", "review_finding",
                       "finding", "defect_raised", finding_key(f), rev=self.rev(row["origin"]),
                       category=f["category"], tags=[code(f["severity"])],
                       boundary="finding-ledger" if row["content"] is not None else None,
                       missing=["surrounding-sections", "cited-sources"] + ([] if row["content"] is not None else ["block-content"]),
                       component=verdict(check_finding, t, row), check="ledger-and-identity")
            self.tests["conclusion"] = (verdict(t.test_live9d_conclusion_defect_stays_open), "conclusion-stays-open")
            self.tests["plan"] = (verdict(t.test_live9d_report_defects_are_caught), "report-defects")
            arts = [verdict(t.test_live9d_code_and_diagram_are_enforced_in_review, k) for k in ("caseStudy", "mini", "seminar")]
            self.tests["artifact"] = ("PASS" if set(arts) == {"PASS"} else "FAIL", "code-and-diagram")
            for i, run in enumerate(corpus["liveRounds"]):
                name = run["origin"]
                result = verdict(t.test_live_review_sequence_keeps_every_untouched_defect, run)
                common = dict(rev=self.rev(name), component=result, check="live-review-sequence",
                              missing=["cited-sources", "minor-findings"])
                base = f"liveRounds[{i}]"
                ix.add("fixture", "fixture_review_sequence", name, src, base, "review_sequence", "sequence",
                       "recorded", group("seq", name), boundary="finding-ledger-sequence", primary=True, **common)
                for j, step in enumerate(run["rounds"]):
                    loc = f"{base}.rounds[{j}]"
                    ix.add("fixture", "fixture_review_round", name, src, loc, "review_round",
                           "finding" if step["findings"] else "control",
                           "defect_raised" if step["findings"] else "passed", group("round", name, j),
                           boundary="finding-ledger-sequence", **common)
                    for k, f in enumerate(step["findings"]):
                        ix.add("fixture", "fixture_round_finding", name, src, f"{loc}.findings[{k}]",
                               "round_finding", "finding", "defect_raised", group("round", name, j, k),
                               category=f.get("category"), tags=[code(f.get("severity"))],
                               boundary="finding-ledger-sequence", **common)
            for i, plan in enumerate(corpus["plans"]):
                name = plan["origin"]
                result, check = "NOT_RUN", ""
                if name == "live9d":
                    result = "PASS" if self.tests["plan"][0] == self.tests["artifact"][0] == "PASS" else "FAIL"
                    check = "report-defects+code-and-diagram"
                ix.add("fixture", "fixture_plan", name, src, f"plans[{i}]", "saved_plan", "disputed",
                       "exported_with_defects", group("plan", name), rev=self.rev(name),
                       boundary="plan-integrity-checks", missing=["full-evidence-contract", "draft-input"],
                       component=result, check=check)

        case = load(CODE_CASE)
        src, rev = rel(CODE_CASE), self.rev("live9e")
        with pipeline_for("test_v15_code_recovery"):
            solved = c.analysis_chain.solve(case["answer"]["analysis"])
            both = [verdict(c.test_replay_rejects_the_availability_claim_and_completes),
                    verdict(c.test_replay_code_repair_path)]
            ix.add("fixture", "fixture_code_case", "live9e", src, "answer", "planning_case", "failure", "failed",
                   group("case", "live9e"), rev=rev, category="GENERATED_CODE_REPAIR_INCOMPLETE", primary=True,
                   boundary="planning-with-stand-in", missing=["live-repair-model"],
                   component="PASS" if set(both) == {"PASS"} else "FAIL", check="planning-replay")
            spec = case["answer"]["analysis"]
            ix.add("fixture", "fixture_analysis", "live9e", src, "answer.analysis", "analysis_spec", "finding",
                   "defect_raised", group("analysis", spec), rev=rev, category="availability-ratio",
                   boundary="plan-validation", component=both[0], check="analysis-rejected")
            self.aggregate_code = verdict(c.test_replay_recovers_most_recorded_examples)
            variants = [("answer.code.source", case["answer"]["code"]["source"])]
            variants += [(f"repairs[{i}]", s) for i, s in enumerate(case["repairs"])]
            for loc, source in variants:
                try:
                    result = check_code(c, source, solved)
                except Exception:
                    result = "FAIL"
                ix.add("fixture", "fixture_code_variant", "live9e", src, loc, "code_variant", "failure", "rejected",
                       group("code", source), rev=rev, category="code-size-or-guard", boundary="code-recovery",
                       component=result, check="deterministic-code-recovery")

    # ---------------------------------------------------------- archive
    def fail_row(self, layer, family, origin, case, status, error, src, loc, **kw):
        key, row = self.ex.failure(origin, case, status, error)
        anchor = kw.pop("anchor", None) or attempt_of(origin, case)
        if row:
            kw.setdefault("category", row["code"] or "no-code")
            kw.setdefault("boundary", "recovery-classification")
            status = row["status"]
            short = failure_key(row)
            if key not in self.ix.fixture and short in self.ix.fixture:
                key = short
        else:
            key = group("failure-empty", origin, case)
        kw.setdefault("missing", NO_TRACE)
        kw.setdefault("rev", self.rev(origin))
        return self.ix.add(layer, family, anchor, src, loc, "report_attempt", "failure", "failed", key,
                           status=status, attempt=anchor, **kw)

    def finding_row(self, layer, family, anchor, src, loc, origin, kind, f, inv, rev):
        key, row = self.ex.finding(origin, kind, f, inv)
        if row:
            has = row["content"] is not None
            return self.ix.add(layer, family, anchor, src, loc, "review_finding", "finding", "defect_raised", key,
                               rev=rev, category=row["finding"]["category"], tags=[code(f.get("severity"))],
                               boundary="finding-ledger" if has else None,
                               missing=["surrounding-sections", "cited-sources"] + ([] if has else ["block-content"]))
        f = f if isinstance(f, dict) else {}
        return self.ix.add(layer, family, anchor, src, loc, "review_finding", "advisory", "advisory_raised",
                           group("advisory", f.get("category"), f.get("message"), f.get("evidence")), rev=rev,
                           category=f.get("category") or "other", tags=[code(f.get("severity"))],
                           missing=["no-offline-check-for-nonblocking-finding"])

    def archive(self):
        ix, b = self.ix, self.ex.b
        src = rel(DOCS / "attempts.json")
        for i, a in enumerate(load(DOCS / "attempts.json")):
            anchor = f"{a['run']}/{a['case']}"
            common = dict(rev=a.get("commit"), elapsed=a.get("seconds"), primary=True)
            if a.get("error") or (a.get("status") or 200) >= 400:
                self.fail_row("archive", "attempts", a.get("run"), a.get("case"), a.get("status"), a.get("error"),
                              src, f"[{i}]", **common)
            else:
                kind, outcome = run_outcome(a.get("status"), ok=bool(a.get("exported")))
                saved = (DOCS / a["run"] / f"{a['case']}-response.json.gz").exists()
                ix.add("archive", "attempts", anchor, src, f"[{i}]", "report_attempt", kind, outcome,
                       group("control", anchor), status=a.get("status"), attempt=anchor,
                       boundary="saved-plan-provenance" if saved else None, missing=["provider-trace"], **common)
        for p in files(DOCS, "*failures*"):
            origin = p.relative_to(DOCS).as_posix()
            for case, error in load(p).items():
                anchor = attempt_of(origin, case)
                self.fail_row("archive", "failure_files", origin, case, None, error, rel(p), code(case),
                              elapsed=self.times.get(anchor), primary=anchor not in self.times)
        for p in files(DOCS, "*-response.json.gz"):
            rec = load(p)
            origin, case = p.parent.name, p.name.removesuffix("-response.json.gz")
            anchor, resp = f"{origin}/{case}", rec.get("response") or {}
            common = dict(rev=self.rev(origin), elapsed=rec.get("seconds"))
            if (rec.get("status") or 200) >= 400:
                self.fail_row("archive", "responses", origin, case, rec.get("status"), resp, rel(p), "$", **common)
            else:
                kind, outcome = run_outcome(rec.get("status"), ok=bool(resp.get("ok")))
                ix.add("archive", "responses", anchor, rel(p), "$", "report_attempt", kind, outcome,
                       group("control", anchor), status=rec.get("status"), attempt=anchor,
                       boundary="saved-plan-provenance" if resp.get("reportPlan") else None,
                       missing=["provider-trace"], **common)
            plan = resp.get("reportPlan") if isinstance(resp, dict) else None
            if plan and isinstance(plan.get("independentReview"), dict):
                inv, kind = b.inventory(plan), b.kind_of(plan)
                for loc, f in history(plan["independentReview"]):
                    self.finding_row("archive", "response_findings", anchor, rel(p), "independentReview." + loc,
                                     anchor, kind, f, inv, self.rev(origin))
        for p in files(DOCS, "checkpoints/*.json.gz"):
            origin = p.relative_to(DOCS).as_posix()
            outputs = load(p).get("outputs") or {}
            ix.add("archive", "checkpoints", origin, rel(p), "$", "checkpoint", "artifact", "saved",
                   group("checkpoint", origin), primary=True, boundary="checkpoint-restore",
                   missing=["signing-secret", "originating-run"])
            for n, (name, value) in enumerate(outputs.items()):
                if "unresolved" in name:
                    rec = b.unpack(value)
                    if isinstance(rec, dict):
                        plan = rec.get("plan") or {}
                        inv, kind = b.inventory(plan), b.kind_of(plan)
                        for loc, f in history(rec):
                            self.finding_row("archive", "checkpoint_findings", origin, rel(p),
                                             f"outputs[{n}].{loc}", origin, kind, f, inv, None)
        self.traces()
        self.other()
        self.accelerated()

    def traces(self):
        ix = self.ix
        for p in files(DOCS, "model-responses*"):
            run = p.parent.name
            for i, r in enumerate(jsonl(p)):
                out = r.get("response")
                ix.add("archive", "model_responses", run, rel(p), f"line[{i}]", "model_response", "response",
                       "response_returned", group("response", out), rev=self.rev(run),
                       category=r.get("stage") or "stage-unrecorded", elapsed=r.get("seconds"),
                       missing=["request-payload", "full-prompt", "acceptance-verdict"])
        for p in files(DOCS, "invalid-responses*"):
            run = p.parent.name
            parts = re.split(r"^=== (\S+) (\S+) ===\r?$", text(p), flags=re.M)
            for i in range(1, len(parts), 3):
                ix.add("archive", "invalid_responses", run, rel(p), f"block[{i // 3}]", "model_response", "failure",
                       "rejected", group("invalid", parts[i + 2].strip()), rev=self.rev(run),
                       category="invalid-json", tags=[code(parts[i + 1])], boundary="json-validation", missing=["request-payload"])
        for p in files(DOCS, "unsupported-*.txt"):
            run, case = p.parent.name, p.stem.removeprefix("unsupported-")
            blocks = [x for x in re.split(r"(?m)^(?=MISSING )", text(p)) if x.strip()]
            for i, block in enumerate(blocks):
                ix.add("archive", "unsupported_quantities", f"{run}/{case}", rel(p), f"block[{i}]",
                       "quantity_check", "finding", "defect_raised", group("unsupported", block.strip()),
                       rev=self.rev(run), category="unsupported-quantity",
                       missing=["full-plan", "evidence-contract"])

    def check_row(self, family, anchor, p, loc, scope, ok, **kw):
        kw.setdefault("missing", ["recorded-inputs"])
        return self.ix.add("archive", family, anchor, rel(p), loc, scope, "control" if ok else "failure",
                           "passed" if ok else "failed", group(family, anchor, loc, rel(p)), **kw)

    def other(self):
        ix = self.ix
        for p in files(DOCS, "*"):
            top = p.relative_to(DOCS).parts[0]
            if not top.startswith("pause") or "failures" in p.name or "revision" in p.name:
                continue
            data, hit = load(p), re.search(r"run\d+", p.name)
            run = hit[0] if hit else top
            if "response" in p.name:
                anchor = f"{run}/h03-green-revolution"
                origin = next((q.relative_to(DOCS).as_posix() for q in files(p.parent, f"failures-{run}-*")), run)
                self.fail_row("archive", "pause_records", origin, "h03-green-revolution", data.get("status"),
                              data.get("response"), rel(p), "$", elapsed=data.get("seconds"))
            elif "attempted" in data:
                case = p.name.split("summary.json-")[-1] if "summary.json-" in p.name else \
                    ((data.get("failed") or ["h03-green-revolution"])[0])
                ok = data["passed"] == data["attempted"] and not data.get("failed")
                self.check_row("pause_records", f"{run}/{case}", p, "$", "report_summary", ok, rev=self.rev(run),
                               primary=ok, attempt=f"{run}/{case}")
            elif "metrics" in p.name:
                for k, v in data.items():
                    self.check_row("pause_records", f"{run}/{k.rsplit('-', 1)[0]}", p, code(k), "export_metrics", bool(v.get("ok")),
                                   rev=self.rev(run))
            else:
                self.rerender(p, data)
        self.rerender(DOCS / "milestone38/b02-h02-rerender.json", load(DOCS / "milestone38/b02-h02-rerender.json"))

        for p in files(DOCS, "regression*/results.json"):
            data = load(p)
            for name, c in data["checks"].items():
                self.check_row("regression_checks", p.parent.name, p, f"checks.{name}", "regression_suite",
                               c.get("exitCode") == 0, rev=data.get("commit"), category=name,
                               elapsed=c.get("seconds"), missing=["historical-checkout"])
        for p in (DOCS / "student-tools-live/results.json",
                  DOCS / "milestone39/student-tools-before-notation-fix/results.json"):
            for name, c in load(p).items():
                self.check_row("student_tools", p.parent.name, p, name, "student_tool_check",
                               c.get("status") == "passed", category=name, elapsed=c.get("seconds"),
                               missing=["live-provider"])
        for p in files(DOCS / "fill-offline-matrix", "*.json"):
            rev = p.name.split("-")[1]
            for name, c in load(p).items():
                self.check_row("fill_matrix", p.stem, p, code(name), "export_metrics", bool(c.get("ok")), rev=rev,
                               missing=["historical-checkout"])
        for p in files(DOCS / "milestone38", "earlier-exports-scan*.json"):
            data = load(p)
            for case, c in (data.get("cases") or data).items():
                self.screen("export_screens", f"{c.get('run')}/{case}", p, case, c.get("findings") or [],
                            data.get("commit"))
        p = DOCS / "milestone39/earlier-exports-reaudit.json"
        data = load(p)
        for case, c in data["cases"].items():
            self.screen("export_reaudit", f"{c.get('run')}/{case}", p, f"cases.{case}", c.get("findings") or [],
                        data.get("commit"))
        p = DOCS / "milestone38/h03-draft-audit.json"
        for run, c in load(p).items():
            for cat, n in (c.get("categories") or {}).items():
                for i in range(n):
                    ix.add("archive", "draft_audit", f"{run}/h03-green-revolution", rel(p),
                           f"{run}.categories.{code(cat)}[{i}]", "audit_finding", "finding", "defect_raised",
                           group("draft-audit", run, cat, i), rev=self.rev(run), category=cat,
                           missing=["finding-text", "block-content"])
        p = DOCS / "milestone39/checkpoint-restore.json"
        for case, c in load(p).items():
            self.check_row("checkpoint_restore", case, p, case, "checkpoint_restore",
                           not c.get("signaturesInvalid") and not c.get("badChecksums"),
                           category="signature-check", missing=["signing-secret"])
        p = DOCS / "milestone39/model-probe.json"
        for i, c in enumerate(load(p)):
            self.check_row("model_probes", "milestone39-probe", p, f"[{i}]", "provider_call", c.get("http") == 200,
                           category=c.get("kind") or c.get("http"), status=c.get("http"),
                           elapsed=c.get("seconds"), missing=["live-provider"])
        for p in files(DOCS, "audit.json"):
            for case, c in load(p).items():
                anchor = f"{p.parent.name}/{case}"
                rev = (c.get("revision") or {}).get("commit")
                if (c.get("status") or 200) >= 400:
                    self.fail_row("archive", "run_audits", p.parent.name, case, c.get("status"), c.get("error"),
                                  rel(p), case, rev=rev, elapsed=c.get("seconds"))
                    continue
                errs = [e for s in (c.get("styles") or {}).values() for e in (s.get("auditErrors") or [])]
                self.check_row("run_audits", anchor, p, case, "export_audit",
                               c.get("reviewStatus") == "passed" and not errs, rev=rev)
                self.screen("run_audits", anchor, p, f"{case}.currentChecks",
                            (c.get("currentChecks") or {}).get("findings") or [], rev, clean=False)
        p = ROOT / "docs/live-verification/results.json"
        old = load(p)
        for i, a in enumerate(old["attempts"]):
            kind, outcome = run_outcome(a.get("httpStatus"), a.get("error"))
            anchor = f"pre-v15/{a['run']}/{a['case']}"
            ix.add("archive", "pre_v15", anchor, rel(p), f"attempts[{i}]", "report_attempt", kind, outcome,
                   group("pre-v15", i), rev=a.get("commit"), status=a.get("httpStatus"), elapsed=a.get("seconds"),
                   primary=True, tags=["pre-v15"],
                   boundary="recovery-classification" if a.get("error") else None, missing=NO_TRACE)
        for name, c in (old.get("studentTools") or {}).items():
            self.check_row("pre_v15", "pre-v15/student-tools", p, f"studentTools.{name}", "student_tool_check",
                           c.get("status") == "passed", category=name, elapsed=c.get("seconds"),
                           missing=["live-provider"])

    def rerender(self, p, data):
        for case, styles in data.items():
            for style, c in styles.items():
                self.check_row("rerenders", case, p, f"{case}.{style}", "export_metrics", bool(c.get("ok")),
                               missing=["historical-checkout"])

    def screen(self, family, anchor, p, loc, findings, rev, clean=True):
        if not findings and clean:
            self.check_row(family, anchor, p, loc, "export_screen", True, rev=rev,
                           missing=["historical-screen-code"])
        for i, f in enumerate(findings):
            f = f if isinstance(f, dict) else {"message": str(f)}
            sev = f.get("severity")
            minor = sev is not None and sev not in ("critical", "major")
            self.ix.add("archive", family, anchor, rel(p), f"{loc}.findings[{i}]", "audit_finding",
                        "advisory" if minor else "finding", "advisory_raised" if minor else "defect_raised",
                        group("screen", f.get("category"), f.get("message") or f.get("finding"), f.get("evidence")),
                        rev=rev, category=f.get("category") or "other", tags=[code(sev)] if sev else [],
                        missing=["historical-screen-code"])

    def live_row(self, layer, family, name, src, loc, m, captured):
        kind, outcome = run_outcome(m.get("status"), m.get("error"), ok=m.get("verified"), name=name)
        common = dict(rev=m.get("commit"), elapsed=m.get("seconds"), primary=True)
        if captured:
            common.update(boundary="recorded-call-replay", missing=["live-provider"])
        if kind == "failure":
            err = m.get("error")
            if isinstance(err, str) and re.fullmatch(r"[A-Z0-9_]+", err):
                return self.ix.add(layer, family, name, src, loc, "report_attempt", kind, outcome,
                                   group("live", name), category=err, status=m.get("status"), attempt=name,
                                   tags=["later_unsuccessful"],
                                   missing=common.pop("missing", ["error-message", "private-review-capture"]), **common)
            return self.fail_row(layer, family, name, name, m.get("status"), err, src, loc,
                                 tags=["later_unsuccessful"], **common)
        common.setdefault("missing", ["private-review-capture"])
        return self.ix.add(layer, family, name, src, loc, "report_attempt", kind, outcome, group("live", name),
                           status=m.get("status"), attempt=name,
                           tags=["later_unsuccessful"] if kind == "disputed" else [], **common)

    def accelerated(self):
        ix = self.ix
        for name, (p, prefix, m) in self.live.items():
            self.live_row("archive", "live_metrics", name, rel(p), prefix.rstrip(".") or "$", m, False)
            for status, n in (m.get("statuses") or {}).items():
                ok = str(status) == "200"
                for i in range(n):
                    ix.add("archive", "live_status_counts", name, rel(p), f"{prefix}statuses.{code(status)}[{i}]",
                           "provider_call", "control" if ok else "failure", "passed" if ok else "failed",
                           group("status-count", name, status, i), rev=m.get("commit"), category=status,
                           status=int(status) if str(status).isdigit() else code(status),
                           tags=["expanded-from-count"], missing=["per-call-record"])
            ev = m.get("reviewEvidence") or {}
            for i in range(ev.get("falseMissingFigureFindings") or 0):
                ix.add("archive", "live_review_evidence", name, rel(p),
                       f"{prefix}reviewEvidence.falseMissingFigureFindings[{i}]", "review_finding", "finding",
                       "defect_raised", group("false-figure", name, i), rev=m.get("commit"),
                       category="false-missing-figure", tags=["expanded-from-count"],
                       missing=["private-review-capture"])
        p = ACCEL / "replay-9b.json"
        data = load(p)
        for i, r in enumerate(data["runs"]):
            ok = r.get("status") == 200 and bool(r.get("exportsVerified"))
            ix.add("archive", "offline_replays", "live9b", rel(p), f"runs[{i}]", "offline_replay",
                   "replay" if ok else "failure", "completed_with_stand_in" if ok else "failed",
                   group("replay", "live9b", r.get("mode")), rev=data.get("revision"), category=r.get("mode"),
                   status=r.get("status"), missing=["private-capture"])
        p = ACCEL / "sparse-pages.csv"
        for i, r in enumerate(csv.DictReader(io.StringIO(text(p)))):
            state = "resolved" if r["status"].startswith("resolved") else "accepted-exception"
            ix.add("archive", "sparse_pages", code(r["artifact"]), rel(p), f"row[{i}]", "layout_page", "advisory",
                   "advisory_raised", group("sparse", r["artifact"], r["page"]), category="sparse-page",
                   tags=[state], boundary="offline-fixture-render")
        for name, marker, anchor, rev, scope, kind, outcome, cat, elapsed, tags in NARRATIVE:
            p = DOCS / name
            line = next((n for n, s in enumerate(text(p).splitlines(), 1) if marker in s), None)
            if line is None:
                raise ValueError(f"narrative marker missing in {name}: {marker}")
            test = next((x[5:] for x in tags if x.startswith("test:")), None)
            result, check = self.tests[test] if test else ("NOT_RUN", "")
            ix.add("archive", "narrative", anchor, rel(p), f"L{line}:{cat}", scope, kind, outcome,
                   group("narrative", anchor, cat), rev=rev or self.rev(anchor), category=cat, elapsed=elapsed,
                   tags=["from-prose"] + [x for x in tags if not x.startswith("test:")],
                   primary=scope.startswith("report"), component=result, check=check,
                   boundary="saved-plan-checks" if test else None,
                   missing=["live-provider"] if test else ["machine-readable-record"])

    # ---------------------------------------------------------- captures
    def capture(self, folder):
        ix, b = self.ix, self.ex.b
        folder = Path(folder)
        m = load(folder / "metrics.json")
        name = code(m.get("name") or folder.name)
        rev, kind = m.get("commit"), m.get("kind") or "caseStudy"
        src = lambda f: f"capture/{name}/{f}"  # noqa: E731
        has_calls = (folder / "logical.jsonl").exists()
        self.live_row("capture", "capture_run", name, src("metrics.json"), "$", m, has_calls)
        if (folder / "out/failures.json").exists():
            for case, err in load(folder / "out/failures.json").items():
                self.fail_row("capture", "capture_failure_files", name, case, None, err, src("out/failures.json"),
                              code(case), rev=rev, anchor=name, elapsed=m.get("seconds"))
        if (folder / "response.json").exists():
            plan = load(folder / "response.json").get("reportPlan")
            if plan:
                ix.add("capture", "capture_plan", name, src("response.json"), "reportPlan", "saved_plan",
                       "disputed" if name in DISPUTED else "artifact",
                       "exported_with_defects" if name in DISPUTED else "saved", group("plan", name), rev=rev,
                       boundary="saved-plan-provenance", missing=["live-provider"])
                if isinstance(plan.get("independentReview"), dict):
                    inv = b.inventory(plan)
                    for loc, f in history(plan["independentReview"]):
                        self.finding_row("capture", "capture_response_findings", name, src("response.json"),
                                         "independentReview." + loc, name, b.kind_of(plan), f, inv, rev)
        if (folder / "calls.jsonl").exists():
            for i, c in enumerate(jsonl(folder / "calls.jsonl")):
                status, ok = c.get("s"), c.get("s") == 200
                ix.add("capture", "capture_transport", name, src("calls.jsonl"), f"line[{i}]", "provider_call",
                       "control" if ok else "failure", "passed" if ok else "failed", group("call", name, i),
                       rev=rev, category=c.get("kind") or status,
                       status=status if isinstance(status, int) else code(status), elapsed=c.get("sec"),
                       tags=[code(c.get("stage"))] + (["search"] if c.get("search") else []),
                       missing=["request-body", "live-provider"])
        if not has_calls:
            return
        lsrc, rnd = src("logical.jsonl"), 0
        rows = jsonl(folder / "logical.jsonl")
        for i, r in enumerate(rows):
            stage, out, loc = code(r.get("stage")), r.get("out"), f"line[{i}]"
            payload = r.get("payload")
            if isinstance(payload, str):
                try:
                    payload = json.loads(payload)
                except ValueError:
                    payload = {}
            payload = payload if isinstance(payload, dict) else {}
            common = dict(rev=rev, category=stage, elapsed=r.get("sec"))
            if not isinstance(out, dict):
                err = str(r.get("err") or "")
                ix.add("capture", "capture_logical", name, lsrc, loc, "logical_call", "failure", "failed",
                       group("logical", name, i), rev=rev, elapsed=r.get("sec"), tags=[stage],
                       category=err if re.fullmatch(r"[A-Z0-9_]+", err) else "error", missing=["model-output"])
                continue
            rejected = name == "live9e" and stage in ("planning", "analysis-repair")
            ix.add("capture", "capture_logical", name, lsrc, loc, "logical_call",
                   "failure" if rejected else "response", "rejected" if rejected else "response_returned",
                   group("logical", stage, payload, out), boundary="recorded-call-replay",
                   missing=[] if rejected else ["acceptance-verdict"], **common)

            def item(sub, ok, cat, content, scope="check_item"):
                ix.add("capture", "capture_checks", name, lsrc, f"{loc}.{sub}", scope,
                       "control" if ok else "finding", "accepted" if ok else "defect_raised",
                       group("item", stage, ok, content), rev=rev, category=cat, tags=[stage],
                       boundary="recorded-call-replay", missing=["live-judge"])

            if stage == "review":
                inv = {s["id"]: dict(s, chapter=s["section"]) for s in payload.get("context") or []}
                index = {}
                for sid, s in payload["sections"].items():
                    inv[sid] = {k: s[k] for k in ("id", "page", "section", "chapter", "blocks", "codeBlocks") if k in s}
                    index.update(s.get("statementIndex") or {})
                found = []
                for sid, ans in (out.get("reviews") or {}).items():
                    if sid not in inv or not isinstance(ans, dict):
                        continue
                    blocking = False
                    for k, f in enumerate(ans.get("findings") or []):
                        floc = f"{loc}.reviews.{code(sid)}.findings[{k}]"
                        if not isinstance(f, dict) or f.get("severity") not in b.BLOCKING:
                            self.finding_row("capture", "capture_findings", name, lsrc, floc, name, kind, f, inv, rev)
                            continue
                        blocking = True
                        proof = str(f.get("evidence") or "")
                        hit = index.get(proof) or {}
                        block = str(hit.get("block") or f.get("block") or next(iter(inv[sid]["blocks"])))
                        if block not in inv[sid]["blocks"]:
                            block = next(iter(inv[sid]["blocks"]))
                        fnd = b.review._finding(inv[sid], block, f.get("category") or "other", f["severity"],
                                                f.get("message") or "", hit.get("text") or proof)
                        found.append(fnd)
                        self.finding_row("capture", "capture_findings", name, lsrc, floc, name, kind, fnd, inv, rev)
                    if ans.get("verdict") == "pass" and not blocking:
                        item(f"reviews.{code(sid)}", True, "section-pass", inv[sid], "review_section")
                    elif not blocking:
                        item(f"reviews.{code(sid)}", False, "fail-without-blocking-finding", inv[sid], "review_section")
                ix.add("capture", "capture_rounds", name, lsrc, f"{loc}.round", "review_round",
                       "finding" if found else "control", "defect_raised" if found else "passed",
                       group("round", name, rnd), rev=rev, boundary="finding-ledger-sequence")
                rnd += 1
            elif stage == "substance-review":
                defects = out.get("defects") or []
                for k, f in enumerate(defects):
                    key, row = self.ex.checks(name, kind, dict(r, out={"defects": [f]}), payload)
                    self.captured(name, lsrc, f"{loc}.defects[{k}]", key, row, rev, stage, f)
                if not defects:
                    item("defects", True, "no-defects", payload.get("report"))
            elif stage in ("technical-check", "coherence-check", "entailment-check", "analysis-check"):
                inputs = {str(s.get("id")): s.get("text") or s.get("claim")
                          for s in (payload.get("statements") or payload.get("claims") or []) if isinstance(s, dict)}
                for k, res in enumerate(out.get("results") or []):
                    if not isinstance(res, dict):
                        continue
                    ok = res.get("supported") if stage == "entailment-check" else res.get("correct")
                    if not isinstance(ok, bool):
                        continue
                    sub = f"results[{k}]"
                    content = inputs.get(str(res.get("id"))) or [payload, res.get("symbol") or res.get("id")]
                    if not ok and stage in ("technical-check", "coherence-check"):
                        key, row = self.ex.checks(name, kind, dict(r, out={"results": [res]}), payload)
                        self.captured(name, lsrc, f"{loc}.{sub}", key, row, rev, stage, res)
                    else:
                        item(sub, ok, stage, content)
            if name == "live9e" and stage in ("planning", "analysis-repair"):
                c = out.get("code")
                source = c.get("source") if isinstance(c, dict) else None
                if source:
                    ix.add("capture", "capture_code_variants", name, lsrc, f"{loc}.code", "code_variant", "failure",
                           "rejected", group("code", source), rev=rev, category="code-size-or-guard",
                           elapsed=r.get("sec"), boundary="code-recovery")
                if out.get("analysis"):
                    ix.add("capture", "capture_analysis", name, lsrc, f"{loc}.analysis", "analysis_spec", "finding",
                           "defect_raised", group("analysis", out["analysis"]), rev=rev,
                           category="availability-ratio", boundary="plan-validation")

    def captured(self, name, src, loc, key, row, rev, stage, raw):
        if row:
            self.ix.add("capture", "capture_findings", name, src, loc, "review_finding", "finding", "defect_raised",
                        key, rev=rev, category=row["finding"]["category"], tags=["major", stage],
                        boundary="finding-ledger", missing=["surrounding-sections"])
        else:
            self.ix.add("capture", "capture_findings", name, src, loc, "review_finding", "finding", "defect_raised",
                        group("unmapped", stage, raw), rev=rev, category="unmapped-" + stage, tags=[stage],
                        missing=["matching-input-or-reason"])


# ------------------------------------------------------------------ anchors and summary

def apply_anchors(rows, mapping):
    for r in rows:
        for col in ANCHOR_COLUMNS:
            r[col] = "NOT_RUN"
    by_anchor, by_id = collections.defaultdict(list), {r["occurrence_id"]: r for r in rows}
    for r in rows:
        by_anchor[r["anchor"]].append(r)
    for key in sorted(mapping, key=lambda k: (k in by_id, k)):
        entry = mapping[key]
        unknown = set(entry) - set(ANCHOR_COLUMNS) - {"apply_to", "note"}
        if unknown:
            raise ValueError(f"{key}: unknown fields {sorted(unknown)}")
        values = {c: entry[c] for c in ANCHOR_COLUMNS if c in entry}
        for c, v in values.items():
            if v not in ANCHOR_VALUES:
                raise ValueError(f"{key}: {c}={v!r} is not one of {ANCHOR_VALUES}")
        if key in by_id:
            targets = [by_id[key]]
        elif key in by_anchor:
            scope = entry.get("apply_to", "primary")
            targets = [r for r in by_anchor[key] if scope == "all" or
                       (r["primary"] if scope == "primary" else r["scope"] in scope)]
        else:
            raise ValueError(f"unknown anchor {key}")
        if not targets:
            raise ValueError(f"{key}: no matching rows; set apply_to")
        for r in targets:
            r.update(values)
    return rows


def apply_replay(rows, replayed):
    """Fill open rows from per-occurrence replay results. Existing test results are kept."""
    results = (replayed or {}).get("results") or {}
    for r in rows:
        got = results.get(r["occurrence_id"])
        if not got or not r["replayable"] or (r["component"] != "NOT_RUN"
                                              and not r["component_check"].startswith("replay:")):
            continue
        if "missing" in got:
            r["replayable"], r["replay_boundary"] = False, "none"
            r["missing_context"] = r["missing_context"] + [m for m in got["missing"] if m not in r["missing_context"]]
            r["tags"] = r["tags"] + ["replay-context-missing"]
        else:
            r["component"], r["component_check"] = got["outcome"], "replay:" + got["check"]
    return rows


def counts(rows):
    n = len(rows)
    ok = sum(r["replayable"] for r in rows)
    return dict(raw=n, deduplicated=len({r["dedup_group"] for r in rows}), replayable=ok, missing_context=n - ok,
                partial_context=sum(1 for r in rows if r["replayable"] and r["missing_context"]))


def grouped(rows, field):
    out = collections.defaultdict(list)
    for r in rows:
        out[r[field]].append(r)
    return {k: counts(v) for k, v in sorted(out.items())}


def tally(rows, field):
    return dict(sorted(collections.Counter(r[field] for r in rows).items()))


BUILDER_FAMILIES = {"attempts", "failure_files", "responses", "response_findings", "checkpoint_findings",
                    "capture_run", "capture_findings"}


def summarize(rows, captures, aggregate_code, anchors):
    raw = [r for r in rows if r["layer"] != "fixture"]
    built = [r for r in raw if r["family"] in BUILDER_FAMILIES and r["kind"] in ("failure", "finding")
             and r["category"] and not r["category"].startswith("unmapped-")]
    linked = {r["fixture_ref"] for r in built if r["fixture_ref"]}
    fixture = [r for r in rows if r["family"] in ("fixture_failure", "fixture_finding")]
    archived = {r["anchor"] for r in rows if r["family"] == "live_metrics"}
    notable = [r for r in rows if not (r["layer"] == "capture" and r["anchor"] in archived) and r["layer"] != "fixture" and not r["duplicate_of"] and not r["same_attempt_as"]
               and {"long_wait_721s", "smoke_214s", "later_unsuccessful"} & set(r["tags"])]
    keep = ("occurrence_id", "anchor", "source", "revision", "scope", "kind", "outcome", "elapsed", "tags")
    return dict(
        schema=1, columns=list(COLUMNS), captures=captures, definitions=DEFINITIONS, excluded_sources=EXCLUDED,
        earlier_record=dict(EARLIER, note="Historical reference only. Not a target and not a passing result."),
        total=counts(rows), by_layer=grouped(rows, "layer"), by_kind=grouped(rows, "kind"),
        by_family=grouped(rows, "family"),
        by_layer_kind={layer: grouped([r for r in rows if r["layer"] == layer], "kind")
                       for layer in sorted({r["layer"] for r in rows})},
        builder_scope=dict(by_kind=grouped(built, "kind"),
                           distinct_failed_attempts=len({r["anchor"] for r in built if r["kind"] == "failure"}),
                           fixture_entries=len(fixture), fixture_entries_traced=len(linked),
                           untraced_by_anchor=tally([r for r in fixture if r["occurrence_id"] not in linked], "anchor")),
        outcomes=tally(rows, "outcome"), replay_boundaries=tally(rows, "replay_boundary"),
        missing_context_reasons=dict(sorted(collections.Counter(m for r in rows for m in r["missing_context"]).items())),
        evidence={c: tally(rows, c) for c in EVIDENCE},
        open_replay=dict(
            file=f"docs/live-verification-v15/accelerated/{REPLAY_NAME}",
            replayed=sum(r["component_check"].startswith("replay:") for r in rows),
            unreplayable=sum("replay-context-missing" in r["tags"] for r in rows),
            still_open=sum(r["replayable"] and r["component"] == "NOT_RUN" for r in rows),
            by_family={f: tally([r for r in rows if r["family"] == f and r["component_check"].startswith("replay:")],
                                "component")
                       for f in sorted({r["family"] for r in rows if r["component_check"].startswith("replay:")})}),
        aggregate_checks={"test_replay_recovers_most_recorded_examples": aggregate_code},
        notable_runs=[{k: r[k] for k in keep} for r in notable],
        anchor_results=dict(file=f"docs/live-verification-v15/accelerated/{ANCHOR_NAME}", applied=sorted(anchors),
                            columns=list(ANCHOR_COLUMNS), values=list(ANCHOR_VALUES),
                            example={"live9c": {"reconstructed_integration": "PASS", "recorded_full_flow": "FAIL"}},
                            apply="python scripts/index_failure_corpus.py --apply-anchors"),
    )


def build(captures=()):
    logging.disable(logging.CRITICAL)
    warnings.filterwarnings("ignore")
    try:
        b = Builder()
        b.fixtures()
        b.archive()
        names = []
        for folder in sorted(map(Path, captures), key=lambda p: p.name):
            b.capture(folder)
            names.append(code(load(folder / "metrics.json").get("name") or folder.name))
        return b.ix.rows, names, b.aggregate_code
    finally:
        logging.disable(logging.NOTSET)
        warnings.resetwarnings()


def write(out, rows, summary):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    raw = ("[\n" + ",\n".join(json.dumps(r, ensure_ascii=True, separators=(",", ":")) for r in rows) + "\n]\n")
    (out / INDEX_NAME).write_bytes(gzip.compress(raw.encode(), 9, mtime=0))
    (out / SUMMARY_NAME).write_bytes((json.dumps(summary, indent=1, ensure_ascii=True) + "\n").encode())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("captures", nargs="*", type=Path)
    ap.add_argument("--out", type=Path, default=ACCEL)
    ap.add_argument("--anchors", type=Path)
    ap.add_argument("--apply-anchors", action="store_true", help="update the existing index in --out")
    args = ap.parse_args(argv)
    path = args.anchors or ACCEL / ANCHOR_NAME
    anchors = load(path) if args.anchors or path.exists() else {}
    if args.apply_anchors:
        rows, old = load(args.out / INDEX_NAME), load(args.out / SUMMARY_NAME)
        names, agg = old["captures"], old["aggregate_checks"]["test_replay_recovers_most_recorded_examples"]
    else:
        rows, names, agg = build(args.captures)
    if (ACCEL / REPLAY_NAME).exists():
        apply_replay(rows, load(ACCEL / REPLAY_NAME))
    apply_anchors(rows, anchors)
    summary = summarize(rows, names, agg, anchors)
    write(args.out, rows, summary)
    print(json.dumps({k: summary[k] for k in ("total", "by_layer", "by_kind", "builder_scope", "evidence")}, indent=1))


if __name__ == "__main__":
    main()
