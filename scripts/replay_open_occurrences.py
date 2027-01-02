"""Replay every replayable corpus occurrence that no existing test covers, at its deepest boundary.

Usage:
  python scripts/replay_open_occurrences.py CAPTURE_DIR ... [--verify-dir DIR] [--out FILE] [--detail FILE]

Each recorded call is handed to the production consumer of its stage with the input that was
recorded for it. A request the capture cannot answer is refused, so no verdict is invented.
Results are per occurrence and per stage. None of them is a full-flow replay.

The output holds labels and counts only. scripts/index_failure_corpus.py applies it to the index.
"""

import argparse
import ast
import asyncio
import collections
import contextlib
import copy
import csv
import io
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
import warnings
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import index_failure_corpus as ic  # noqa: E402

OUTCOMES = {
    "PASS": "The deterministic check at this boundary passed.",
    "FAIL": "The deterministic check failed or the production code raised an unexpected error.",
    "ACCEPTED": "The production consumer accepted the recorded response or kept the recorded approval.",
    "REJECTED": "The production consumer refused the recorded response or kept the recorded objection.",
    "RECOVERED": "Current production code accepts or repairs what was rejected when it was recorded.",
    "OVERRIDDEN": "A current deterministic guard overruled the recorded approval.",
    "PARTIAL": "Some items of the response were accepted and others refused.",
    "NEEDS_JUDGE": "Deterministic checks passed; only a model judge that was not recorded can decide.",
    "UNRESOLVED": "The consumer needs a further model response that was not recorded.",
    "DIVERGED": "The current consumer asks a different question, so the recorded answer does not apply.",
}


class Missing(Exception):
    """The context this boundary needs was not recorded."""

    def __init__(self, *what):
        super().__init__(", ".join(what))
        self.what = list(what)


class Unrecorded(BaseException):
    """Stops a consumer that asks for a response the capture does not hold."""


def result(outcome, check, detail="", **counts):
    assert outcome in OUTCOMES, outcome
    return dict(outcome=outcome, check=check, detail=str(detail)[:600], counts=counts)


def run(coro):
    return asyncio.run(coro)


def same(a, b):
    return json.loads(json.dumps(a, default=str)) == json.loads(json.dumps(b, default=str))


# ------------------------------------------------------------------ archive boundaries

def parse_response(body, finish="STOP"):
    """The provider adapter's own envelope and JSON parsing."""
    import httpx
    from portal import ai_provider

    envelope = {"candidates": [{"finishReason": finish, "content": {"parts": [{"text": body}]}}]}
    return ai_provider._gemini_object(httpx.Response(200, json=envelope))


def invalid_blocks(path):
    parts = re.split(r"^=== (\S+) (\S+) ===\r?$", ic.text(path), flags=re.M)
    return [(parts[i], parts[i + 1], parts[i + 2].strip()) for i in range(1, len(parts), 3)]


def replay_invalid(body, finish="STOP"):
    check = "provider-envelope-parse"
    try:
        json.loads(body)
        strict = True
    except ValueError:
        strict = False
    try:
        parsed = parse_response(body, finish)
    except (ValueError, RecursionError) as exc:
        reason = "ambiguous" if type(exc).__name__ == "_Ambiguous" else \
            "malformed" if isinstance(exc, json.JSONDecodeError) else "not-an-object"
        return result("REJECTED", f"{check}:{reason}", f"{type(exc).__name__}: {exc}")
    return result("RECOVERED", f"{check}:{'strict' if strict else 'repaired'}", ",".join(sorted(parsed))[:200])


def current_code(message, status):
    """The code the generation route gives a failure that was recorded without one."""
    from portal import routes_assignments as routes
    from portal.pdf_engine import academic_plan

    if "The AI returned an incomplete section" in message:
        error = ValueError(message)
        error.provider_failure, error.provider_code = True, "AI_INVALID_SCHEMA"
        return routes._service_error(error).failure.code, error
    error = ValueError(routes._student_safe_academic_detail(message))
    if academic_plan.enabled() and status in (422, 503):
        return "ACADEMIC_VERIFICATION_INCOMPLETE", error
    return f"HTTP_{status}", error


def replay_failure(row):
    from portal.pdf_engine import recovery_engine
    from tests import test_v15_failure_replay as t

    code, error, mapped = row["code"], ValueError(row["message"]), ""
    if not code:
        code, error = current_code(row["message"], row["status"])
        mapped = "mapped-"
    try:
        ic.check_failure(t, dict(row, code=code))
    except AssertionError:
        return result("FAIL", "bounded-recovery", "recovery is not bounded")
    kind, _ = recovery_engine.classify(code, error)
    cause = recovery_engine.cause(code, error)
    passes = 0
    while recovery_engine.should_retry(kind, passes, False):
        passes += 1
    return result("PASS", f"bounded-recovery:{mapped}{ic.code(kind, 20)}:{cause}", code, retries=passes)


def replay_checkpoint(state):
    """Open an archived checkpoint with the production Job in a private folder."""
    from portal.pdf_engine import checkpoints

    outputs = state.get("outputs") or {}
    if not outputs:
        raise Missing("checkpoint-outputs")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
            patch.dict(os.environ, {"PORTAL_DB_PATH": str(Path(tmp) / "replay.db")}):
        inputs = {"replay": "checkpoint"}
        probe = checkpoints.Job("replay", inputs)
        probe.path.write_text(json.dumps(state))
        foreign = checkpoints.Job("replay", inputs)
        if foreign.opened != "rejected" or foreign.data:
            return result("FAIL", "checkpoint-restore", "state bound to other inputs was adopted")
        # The originating inputs are unknown, so only the input digest is rebound.
        bound = {"input": checkpoints.digest(inputs), "outputs": outputs}
        probe.path.write_text(json.dumps(bound))
        job = checkpoints.Job("replay", inputs)
        if job.opened != "resumed" or job.dropped:
            return result("FAIL", "checkpoint-restore", f"{job.opened}, dropped {job.dropped}", dropped=job.dropped)
        restored = 0
        for key, (_, packed) in outputs.items():
            value = job.get(key)
            if checkpoints.pack(value) != packed:
                return result("FAIL", "checkpoint-restore", "restored value differs")
            if key.startswith("render_pdf:") and not (isinstance(value, bytes) and value.startswith(b"%PDF-")):
                return result("FAIL", "checkpoint-restore", "saved render is not a PDF")
            restored += 1
        key = next((k for k in outputs if job.get(k) is not None), None)
        if key is None:
            raise Missing("non-empty-checkpoint-output")

        async def never():
            raise AssertionError("restored stage was recomputed")

        async def resume():
            token = checkpoints.current.set(job)
            try:
                return await checkpoints.stage(key, never)
            finally:
                checkpoints.current.reset(token)

        run(resume())
        victim = next(iter(outputs))
        broken = dict(outputs, **{victim: ["0" * 64, outputs[victim][1]]})
        probe.path.write_text(json.dumps(dict(bound, outputs=broken)))
        damaged = checkpoints.Job("replay", inputs)
        if victim in damaged.data or damaged.dropped < 1:
            return result("FAIL", "checkpoint-restore", "damaged entry was adopted")
    return result("PASS", "checkpoint-restore", "", stages=restored)


def replay_provenance(response):
    from scripts import replay_saved_provenance as saved

    plan = response.get("reportPlan") if isinstance(response, dict) else None
    if not isinstance(plan, dict):
        raise Missing("saved-plan")
    absent = [k for k in ("evidenceContract", "generatedFor") if not isinstance(plan.get(k), dict)]
    if not isinstance(response.get("draft"), dict):
        absent.append("draft")
    if absent:
        raise Missing(*[f"saved-{k}" for k in absent])
    try:
        saved.check(copy.deepcopy(response))
    except ValueError as exc:
        return result("FAIL", f"saved-plan-provenance:{type(exc).__name__}", exc)
    return result("PASS", "saved-plan-provenance")


def sparse_rows():
    return list(csv.DictReader(io.StringIO(ic.text(ic.ACCEL / "sparse-pages.csv"))))


def sparse_cases():
    return sorted({r["artifact"].rsplit("-", 1)[0] for r in sparse_rows()})


def render_sparse(folder):
    subprocess.run([sys.executable, str(ROOT / "scripts/verify_assignment_pdfs.py"), str(folder),
                    "--cases", ",".join(sparse_cases())], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def replay_sparse(row):
    state = row["state"]
    if state == "absent":
        raise Missing("rendered-page")
    outcome = {"retained": "PASS", "resolved": "PASS", "changed": "PASS"}.get(state, "FAIL")
    return result(outcome, f"sparse-page-recount:{state}", f"fill {row['fill']}")


# ------------------------------------------------------------------ recorded calls

def head(prompt):
    return str(prompt or "")[:40]


class Tape:
    """Serves one recorded response once, then refuses."""

    def __init__(self, payload, out, prompt=None, exact=True, others=()):
        self.payload, self.out, self.prompt = payload, out, prompt
        self.exact, self.others = exact, list(others)
        self.served, self.asked, self.refused = 0, [], []

    async def __call__(self, prompt, payload, *args, **kwargs):
        self.asked.append((prompt, payload))
        mine = self.prompt is None or head(prompt) == head(self.prompt)
        if mine and not self.served and (not self.exact or same(payload, self.payload)):
            self.served += 1
            return copy.deepcopy(self.out)
        if not mine:
            for other in self.others:
                if head(other["ins"]) == head(prompt) and same(other["p"], payload):
                    return copy.deepcopy(other["out"])
        self.refused.append((prompt, payload))
        raise Unrecorded(str(prompt)[-400:])

    def drive(self, coro):
        """(value, error) of a consumer. error is 'unrecorded' or the consumer's ValueError."""
        try:
            return run(coro), None
        except Unrecorded:
            return None, "unrecorded"
        except (ValueError, asyncio.TimeoutError) as exc:
            return None, exc

    def gap(self, check):
        if not self.served:
            return result("DIVERGED", check, "current request differs from the recorded one"
                          if self.asked else "current code does not ask")
        return result("UNRESOLVED", check, str(self.refused[-1][0])[-300:] if self.refused else "")


def lift(module, name, **scope):
    """A nested production function, bound to recorded inputs in place of its closure."""
    tree = _tree(module.__file__)
    node = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    space = dict(vars(module), **scope)
    exec(compile(ast.Module(body=[node], type_ignores=[]), module.__file__, "exec"), space)
    return space[name]


_TREES = {}


def _tree(path):
    if path not in _TREES:
        _TREES[path] = ast.parse(Path(path).read_text(encoding="utf-8"))
    return _TREES[path]


class Capture:
    def __init__(self, folder):
        from portal.pdf_engine import checkpoints, entailment, evidence, paragraph_repair, reliability
        from portal.pdf_engine import independent_review as review

        self.folder = Path(folder)
        self.metrics = ic.load(self.folder / "metrics.json")
        self.name = ic.code(self.metrics.get("name") or self.folder.name)
        self.calls = ic.jsonl(self.folder / "logical.jsonl")
        for i, c in enumerate(self.calls):
            c["i"] = i
            c["p"] = json.loads(c["payload"]) if isinstance(c.get("payload"), str) else (c.get("payload") or {})
        path = self.folder / "checkpoint.json"
        raw = ic.load(path).get("outputs", {}) if path.exists() else {}
        self.saved = {k: checkpoints.unpack(v[1]) for k, v in raw.items()
                      if not k.startswith(("render_pdf", "diagrams", "call:")) and checkpoints._intact(v)}
        self.kind = self.metrics.get("kind") or "caseStudy"
        self.topic = self.metrics.get("topic") or ""
        self.d = dict(input=self.topic, kind=self.kind, pages=self.metrics.get("pages"), notes="",
                      source="ai", modeInput="title")
        self.plan = self.saved.get("validated_plan")
        self.academic = self.first("academic-plan")
        self.sources, self.analysis = {}, None
        self.contract = dict(entailment=entailment.VERSION, coherence=paragraph_repair.VERSION,
                             academicVersion=15, **{reliability.FIELD: reliability.VERSION})
        if self.plan:
            self.plan = copy.deepcopy(self.plan)
            self.contract = dict(self.plan["evidenceContract"], **{reliability.FIELD: reliability.VERSION})
            self.contract.pop("signature", None)
            self.plan["evidenceContract"] = evidence.seal(self.contract)
            _, self.sources, self.analysis = review.source_evidence(self.plan, self.d)
        seen = next((c["p"]["sources"] for c in self.calls if c["stage"] == "review"), None)
        if seen:
            self.sources = seen
        self.judged = collections.defaultdict(list)
        for c in self.calls:
            if c["stage"] == "entailment-check" and isinstance(c.get("out"), dict):
                claims = {str(x["id"]): x for x in c["p"]["claims"]}
                for row in c["out"].get("results") or []:
                    claim = claims.get(str(row.get("id")))
                    if claim:
                        src = c["p"]["sources"][str(claim["source"])]
                        self.judged[self.claim_key(src, claim["claim"])].append((c["i"], row, src))
        self.partial = {}
        self.retained = None

    def first(self, prefix):
        return next((v for k, v in self.saved.items() if k.startswith(prefix) and v), None)

    @staticmethod
    def claim_key(src, claim):
        from portal.pdf_engine import entailment
        return (src.get("title"), entailment._key(claim))

    @contextlib.contextmanager
    def scope(self):
        from portal.pdf_engine import entailment, evidence, reliability, review_speed

        token = evidence.active.set(self.contract)
        try:
            with entailment.scope(self.contract), reliability.scope(self.contract), review_speed.scope(None):
                yield
        finally:
            evidence.active.reset(token)

    def judge_call(self, limit=None, only=None):
        """Answer entailment requests from recorded verdicts on the same claim and source sentences."""
        missed = []

        async def call(prompt, payload):
            rows = []
            for claim in payload["claims"]:
                src = payload["sources"][claim["source"]]
                known = [r for i, r, old in self.judged.get(self.claim_key(src, claim["claim"]), [])
                         if (only is None or i == only) and (limit is None or i <= limit)
                         and old["sentences"] == src["sentences"]]
                if known:
                    rows.append(dict(copy.deepcopy(known[-1]), id=claim["id"]))
                else:
                    missed.append(claim["claim"])
            return {"results": rows}
        call.missed = missed
        return call

    def judge(self, texts, limit=None, only=None, sources=None):
        """Judge with recorded verdicts. Returns the claims that have none."""
        from portal.pdf_engine import entailment
        from portal.pdf_engine.academic_plan import RecoverableAcademicError

        call = self.judge_call(limit, only)
        try:
            run(entailment.judge(list(texts), sources or self.sources, call, self.topic))
        except RecoverableAcademicError:
            pass
        return list(dict.fromkeys(call.missed))

    def research_for(self, sources):
        titles = [s.get("title") for s in sources]
        for k, v in self.saved.items():
            if "research" in k and isinstance(v, dict) and [e.get("title") for e in v.get("entries") or []] == titles:
                return v
        return dict(entries=copy.deepcopy(sources))


# ------------------------------------------------------------------ stage consumers

def stage_research_plan(cap, c):
    from portal.pdf_engine import research_expansion as rx

    p, tape = c["p"], Tape(c["p"], c["out"], rx.PLAN_PROMPT, exact=False)
    seen = []

    class Stop(BaseException):
        pass

    async def gather(client, queries, topic, *a):
        seen.extend(queries)
        raise Stop()

    async def nothing(*a, **k):
        return []

    async def no_overview(*a, **k):
        return None, []

    d = dict(cap.d, input=p["topic"], course=p.get("course", ""))
    with patch.object(rx, "gather_candidates", gather), patch.object(rx.background, "textbook", nothing), \
            patch.object(rx.background, "overview", no_overview):
        try:
            value, error = tape.drive(rx.expand(d, {"entries": []}, p.get("disciplines") or [], tape, client=object()))
        except Stop:
            return result("ACCEPTED", "research-expand:queries", "; ".join(seen), queries=len(seen))
    if error == "unrecorded":
        return tape.gap("research-expand:queries")
    return result("REJECTED", "research-expand:queries", error or (value.get("evidenceBudget") or {}).get("status"))


def stage_screen(cap, c):
    from portal.pdf_engine import research_expansion as rx

    p, tape = c["p"], Tape(c["p"], c["out"], rx.SCREEN_PROMPT, exact=False)
    pool = [dict(x, abstract=x.get("text") or "") for x in p["candidates"]]
    central = p.get("central") or ""
    screen = lift(rx, "screen", pool=pool, call=tape, topic=p["topic"], d={"course": p.get("course", "")},
                  central=central, window=rx._screen_window())
    answer, error = tape.drive(screen())
    if error == "unrecorded":
        return tape.gap("source-screen")
    if not answer:
        return result("REJECTED", "source-screen", error)
    plan = next((x["p"] for x in cap.calls if x["stage"] == "research-plan"), {})
    need = rx.budget(cap.d, plan.get("disciplines") or [])
    if isinstance(answer.get("central"), str):
        central = rx.clean_text(answer["central"])[:160]
    rows = {str(r.get("id")): r for r in answer["results"] if isinstance(r, dict)}
    allowed = ("core",) if all(str(x["id"]).startswith("w") for x in pool) else ("core", "supporting")
    kept = sum(1 for x in pool if rx.graded_fit(r := rows.get(x["id"]) or {}, x, central, need) in allowed
               and r.get("credible") is not False)
    return result("ACCEPTED", "source-screen", "", candidates=len(pool), kept=kept)


def stage_credibility(cap, c):
    from portal.pdf_engine import academic_plan as ap

    tape = Tape(c["p"], c["out"], ap.CREDIBILITY_PROMPT)
    value, error = tape.drive(ap.credibility_check(c["p"]["sources"], c["p"]["topic"], tape))
    if error == "unrecorded":
        return tape.gap("credibility-check")
    if error:
        return result("REJECTED", "credibility-check", error)
    return result("ACCEPTED", "credibility-check", "", excluded=len(value["rejected"]))


def stage_classification(cap, c):
    from portal.pdf_engine import evidence

    p, out = c["p"], c["out"]
    src = [tuple(s) for s in p.get("sources") or []]
    found, _ = evidence.classify(p["subject"], str(p.get("course") or ""), notes=p.get("notes") or "")
    if found:
        return result("DIVERGED", "subject-classification", "classified without a model: " + ",".join(found))
    inferred = [x for x in out["disciplines"] if isinstance(x, str)] if isinstance(out.get("disciplines"), list) else None
    contract = evidence.build_contract(dict(cap.d, input=p["subject"], course=p.get("course", ""),
                                            notes=p.get("notes") or ""), src, p.get("reading") or "", inferred=inferred)
    used = [x for x in contract["disciplines"] if x in (inferred or [])]
    return result("ACCEPTED" if used else "REJECTED", "subject-classification",
                  f"{contract['classification']}: {','.join(contract['disciplines'])}")


def _validate_plan(cap, base, answer):
    from portal.pdf_engine import academic_plan as ap, analysis_chain, verified_analysis

    research = cap.research_for(base["sources"])
    answer = copy.deepcopy(answer)
    if ap.SENSITIVITY_GUIDANCE in (base.get("guidance") or []) and isinstance(answer.get("analysis"), dict):
        answer["analysis"] = analysis_chain.with_sensitivity(answer["analysis"], answer["analysis"].get("sensitivity"))
    checked = ap.validate(answer, base["sections"], research["entries"], base["topic"], base["disciplines"],
                          base.get("notes") or "")
    spec = checked.get("analysisSpec")
    if isinstance(spec, dict) and spec.get("type") == "chain":
        cited = {str(e["citation"]): e for e in research["entries"] if e.get("citation")}
        issue = verified_analysis.preflight(spec, dict(cap.d, input=base["topic"]), cited, coherence=True)
        if issue:
            raise ValueError(issue)
        return "NEEDS_JUDGE"
    return "ACCEPTED"


PLAN_ERRORS = (ValueError, TypeError, KeyError, ArithmeticError)


def _plan_result(cap, c, base, answer, check):
    try:
        outcome = _validate_plan(cap, base, answer)
    except PLAN_ERRORS as exc:
        return result("REJECTED", f"{check}:{type(exc).__name__}", exc)
    if c.get("rejected"):
        return result("RECOVERED", check, "current validation accepts the recorded answer")
    return result(outcome, check)


def stage_planning(cap, c):
    cap.retained = (c["p"], copy.deepcopy(c["out"]))
    return _plan_result(cap, c, c["p"], c["out"], "plan-validation")


def stage_analysis_repair(cap, c):
    from portal.pdf_engine import metric_dependents

    if not cap.retained:
        raise Missing("retained-plan")
    base, held = cap.retained
    p = c["p"]
    held = dict(held, analysis=p.get("previousAnalysis"), code=p.get("previousCode"))
    answer = dict(held, **{k: c["out"][k] for k in ("analysis", "code") if k in c["out"]})
    answer = metric_dependents.update(answer, p.get("previousAnalysis"))
    cap.retained = (base, copy.deepcopy(answer))
    return _plan_result(cap, c, base, answer, "plan-validation")


def stage_code_repair(cap, c):
    from portal.pdf_engine import academic_plan as ap, analysis_chain, assertion_repair

    p, check = c["p"], "code-repair-validation"
    code = c["out"].get("code")
    if not isinstance(code, dict):
        return result("REJECTED", check, "no code object")
    before = str((p.get("previousCode") or {}).get("source") or "")
    guard = assertion_repair.repair_guard(before, str(code.get("source") or ""), p.get("verifiedAnalysis"))
    if guard:
        return result("REJECTED", f"{check}:guard", guard)
    if not cap.retained:
        raise Missing("retained-plan")
    base, held = cap.retained
    answer = assertion_repair.reconcile_answer(dict(held, analysis=p.get("verifiedAnalysis"), code=copy.deepcopy(code)))
    cap.retained = (base, copy.deepcopy(answer))
    try:
        _validate_plan(cap, base, answer)
    except PLAN_ERRORS as exc:
        if isinstance(exc, ap.CodeIssue) or not c.get("rejected"):
            return result("REJECTED", f"{check}:{type(exc).__name__}", exc)
        # The analysis this repair was bound to is itself refused now; judge the code on its own.
        solved = analysis_chain.solve(p["verifiedAnalysis"]) if p.get("verifiedAnalysis") else None
        source = str(answer["code"].get("source") or "")
        issue = ap.code_issue(source, solved, planning=True)
        if issue:
            fixed = ap.recover_code(source, solved)
            if ap.code_issue(fixed, solved, planning=True):
                return result("REJECTED", "code-issue", issue)
            return result("RECOVERED", "code-issue:deterministic-recovery", issue)
        return result("RECOVERED", "code-issue", "code passes; bound analysis refused: " + str(exc))
    return result("RECOVERED" if c.get("rejected") else "ACCEPTED", check)


def _spec(cap):
    spec = (cap.academic or {}).get("analysisSpec")
    if not spec:
        raise Missing("analysis-spec")
    return spec


def _analysis_stage(cap, c, check, make, prompt):
    others = [x for x in cap.calls if x["stage"] == "analysis-check" and isinstance(x.get("out"), dict)]
    tape = Tape(c["p"], c["out"], prompt, others=others)
    value, error = tape.drive(make(tape))
    if error == "unrecorded":
        return tape.gap(check)
    if error:
        return result("REJECTED", check, error)
    if not tape.served:
        return tape.gap(check)
    issue = value.get("issue") if isinstance(value, dict) else value
    return result("REJECTED" if issue else "ACCEPTED", check, issue or "")


def stage_formula(cap, c):
    from portal.pdf_engine import academic_plan as ap, analysis_validity as av
    spec, topic = _spec(cap), c["p"]["topic"]
    whole = _analysis_stage(cap, c, "formula-check", lambda t: ap.formula_check(spec, topic, t), ap.FORMULA_PROMPT)
    if whole["outcome"] not in ("ACCEPTED", "REJECTED"):
        return whole, {}
    symbols = {s.get("symbol") for s in spec.get("steps") or [] if isinstance(s, dict)}
    others = [x for x in cap.calls if x["stage"] == "analysis-check" and isinstance(x.get("out"), dict)]
    items = {}
    for k, row in enumerate(c["out"].get("results") or []):
        row = row if isinstance(row, dict) else {}
        if row.get("symbol") not in symbols:
            items[f"results[{k}]"] = Missing("matching-analysis-step")
        elif row["correct"]:
            items[f"results[{k}]"] = result("ACCEPTED", "formula-check")
        else:
            tape = Tape(None, None, ap.FORMULA_PROMPT, others=others)
            reason = str(row.get("reason") or "")
            kept, error = tape.drive(av.upheld(spec, topic, reason, tape, row["symbol"]))
            items[f"results[{k}]"] = result("UNRESOLVED", "formula-check") if error else \
                result("REJECTED" if kept else "ACCEPTED", "formula-check", reason)
    return whole, items


def stage_realism(cap, c):
    from portal.pdf_engine import academic_plan as ap
    return _analysis_stage(cap, c, "realism-check", lambda t: ap.realism_issue(_spec(cap), c["p"]["topic"], t),
                           ap.REALISM_PROMPT)


def stage_range(cap, c):
    from portal.pdf_engine import analysis_validity as av
    return _analysis_stage(cap, c, "range-check", lambda t: av.range_issue(_spec(cap), c["p"]["topic"], t),
                           av.RANGE_PROMPT)


def stage_validity(cap, c):
    from portal.pdf_engine import analysis_validity as av
    p = c["p"]
    prompt = av.METHOD_PROMPT if "declaredMethod" in p else av.PROMPT
    return _analysis_stage(cap, c, "validity-check", lambda t: av.check(
        _spec(cap), p["topic"], t, p.get("studentNotes") or "", p.get("declaredMethod")), prompt)


def _writer_scope(cap, p):
    from portal.pdf_engine import analysis_chain, attempt_need, formula_recovery, provenance, subject_review

    src = [tuple(s) for s in p.get("sources") or []]
    return dict(max_src=len(src), k=p["kind"], src=src, raw=p["subject"], analysis=cap.analysis,
                analysis_text=analysis_chain.evidence_text(cap.analysis) if cap.analysis else "",
                verify_claims=provenance.verify_claims, attempt_need=attempt_need,
                layout=p.get("allPagesOverview") or [], subject_contract=cap.contract,
                resolve_formula=formula_recovery.resolve_formula,
                RequiredFormulaError=formula_recovery.RequiredFormulaError,
                validate_example=subject_review.validate_example)


def stage_outline(cap, c):
    from portal.pdf_engine import planner

    p = c["p"]
    earlier = [x for x in cap.calls[:c["i"]] if x["stage"] == "outline" and x["p"] == p and x.get("out")]
    queue = [x["out"] for x in earlier[-1:]] + [c["out"]]
    reasons = []

    async def call(prompt, payload, *a, **k):
        if "REPAIR REQUIRED" in prompt:
            reasons.append(prompt.split("REPAIR REQUIRED: ", 1)[1][:300])
        if not queue:
            raise Unrecorded(prompt)
        return copy.deepcopy(queue.pop(0))

    scope = _writer_scope(cap, p)
    d = dict(cap.d, input=p["subject"], modeInput=p.get("mode"), kind=p["kind"])
    checked = lift(planner, "checked_outline", **scope, prompt=c["ins"], payload=p, provider_call=call,
                   _cached_call=call, d=d, teaching=p.get("serverExample") or "", supplied_notes="",
                   required=False, quantitative=False, facts=p.get("reading") or "", consistency_clause="")
    check = "outline-validation" + (":retry" if earlier else "")
    try:
        run(checked())
    except Unrecorded:
        return result("REJECTED", check, reasons[-1] if reasons else "follow-up needed")
    except ValueError as exc:
        return result("REJECTED", check, exc)
    if queue:
        return result("DIVERGED", check, "the earlier outline now passes")
    return result("ACCEPTED", check)


def stage_writing(cap, c):
    from portal.pdf_engine import planner

    p = c["p"]
    scope = _writer_scope(cap, p)
    first = next(x["p"] for x in cap.calls if x["stage"] == "outline")
    mapping = lift(planner, "_map_batch_response", analysis=cap.analysis)
    defect = lift(planner, "_page_defect_reason", **scope, m=p.get("outlineSummary") or {},
                  title=p.get("finalTitle"), proposal=None, supplied_notes=first.get("notes") or "",
                  teaching=p.get("serverExample") or "")
    mapped = mapping(copy.deepcopy(c["out"]), p["pages"])
    bad = [r for sp in p["pages"] if (r := defect(mapped.get(sp["pageId"]), sp))]
    return _tally("page-validation", len(p["pages"]) - len(bad), len(bad), "; ".join(bad))


def stage_claim_recovery(cap, c):
    from portal.pdf_engine import claim_recovery

    items = c["p"].get("items") or []
    blocks = []
    for item in items:
        if item.get("kind") == "label":
            blocks.append(("fig", "flow", item["text"]))
        elif item.get("kind") == "sentence":
            blocks.append(("p", item["text"]))
        else:
            raise Missing("table-around-cell")
    plan = {"body": [("Body", "", blocks)], "refs": [], "numericEvidence": []}
    tape = Tape(c["p"], c["out"], c["ins"], exact=False)
    writer = next((x["p"] for x in cap.calls if x["stage"] == "writing"), {})
    _, error = tape.drive(claim_recovery._verify_quantities(
        plan, "", writer.get("serverExample") or "", [], c["p"].get("reading") or "", tape))
    if tape.asked and not same(tape.asked[0][1].get("items"), items):
        return result("DIVERGED", "claim-recovery", "current code asks for other items")
    if error == "unrecorded":
        return tape.gap("claim-recovery")
    if error:
        return result("REJECTED", "claim-recovery", error)
    if not tape.served:
        return tape.gap("claim-recovery")
    return result("ACCEPTED", "claim-recovery", "", items=len(items))


def _tally(check, good, bad, detail="", pending=0):
    counts = dict(accepted=good, rejected=bad)
    if pending:
        counts["pending"] = pending
    if good and bad:
        return result("PARTIAL", check, detail, **counts)
    if bad:
        return result("REJECTED", check, detail, **counts)
    if pending:
        return result("NEEDS_JUDGE", check, detail, **counts)
    return result("ACCEPTED" if good else "REJECTED", check, detail or ("" if good else "nothing returned"), **counts)


def _cited(claim, n):
    claim = claim.strip()
    return f"{claim[:-1]} [{n}]{claim[-1]}" if claim[-1:] in ".!?" else f"{claim} [{n}]."


def stage_entailment(cap, c):
    from portal.pdf_engine import entailment

    p = c["p"]
    claims = {str(x["id"]): x for x in p["claims"]}
    items, good, bad = {}, 0, 0
    with cap.scope():
        cap.judge([_cited(x["claim"], x["source"]) for x in claims.values()], only=c["i"])
        for k, row in enumerate(c["out"].get("results") or []):
            claim = claims.get(str(row.get("id")))
            if not claim:
                items[f"results[{k}]"] = Missing("matching-claim")
                continue
            n = str(claim["source"])
            source = cap.sources.get(n)
            if not source or source.get("title") != p["sources"][n].get("title"):
                items[f"results[{k}]"] = Missing("cited-source-passage")
                continue
            text = _cited(claim["claim"], n)
            got = entailment.verdict(text, source)
            if got is None:
                asked = bool(entailment._claims([text], cap.sources))
                items[f"results[{k}]"] = result("UNRESOLVED" if asked else "DIVERGED", "entailment-judge",
                                                "verdict unusable" if asked else "claim is no longer judged")
                continue
            if got["ok"]:
                good += 1
                items[f"results[{k}]"] = result("ACCEPTED", "entailment-judge")
            else:
                bad += 1
                items[f"results[{k}]"] = result("OVERRIDDEN" if row.get("supported") else "REJECTED",
                                                "entailment-judge", got.get("reason", ""))
    return _tally("entailment-judge", good, bad), items


def _texts(sections):
    return [v for s in sections.values() for k, v in s["blocks"].items()
            if isinstance(v, str) and k not in s.get("codeBlocks", [])]


def stage_review(cap, c):
    from portal.pdf_engine import independent_review as review, review_integrity as ri

    p = c["p"]
    sources, snap = p["sources"], p.get("snapshot")
    d = dict(cap.d, input=p.get("topic", ""), kind=p.get("reportType") or cap.kind, notes=p.get("studentNotes") or "")
    interpretive = "interpretive" in (p.get("disciplines") or []) and not cap.analysis
    args = (sources, d, cap.analysis, interpretive)
    items, good, bad, why = {}, 0, 0, []
    with cap.scope():
        unknown = set(cap.judge(_texts(p["sections"]), limit=c["i"], sources=sources))
        answer, refused = ri.unbind(copy.deepcopy(c["out"]), snap, True)
        if not isinstance(answer.get("reviews"), dict):
            return result("REJECTED", "review-validation", "no section reviews"), {}
        for sid, given in p["sections"].items():
            section = {k: v for k, v in given.items() if k not in ("requiredCitations", "statementIndex", "retry")}
            sub, check = f"reviews.{ic.code(sid)}", "review-validation"
            index = given.get("statementIndex")
            if index and not same(ri.bind_index(review._statement_index(section), snap), index):
                items[sub] = result("DIVERGED", check, "statement index changed")
                continue
            row, error = answer["reviews"].get(sid), refused.get(sid, "")
            state = cap.partial.get((snap, sid))
            if "retry" in given:
                check += ":retry"
                if state is None:
                    items[sub] = result("DIVERGED", check, "current validation needs no retry here")
                    continue
            else:
                state = None
                cap.partial.pop((snap, sid), None)
            if state is not None and not error and isinstance(row, dict):
                row = state.absorb(row, True)
                error = state.error()
            valid = None
            if not error:
                accepted, errors = review._validate_reviews({"reviews": {sid: row}}, {sid: section}, *args)
                valid, error = accepted.get(sid), errors[0].partition(": ")[2] if errors else ""
                if valid and review._review_quote_mismatch(valid, sources):
                    valid, error = None, "quote is not an exact excerpt from the cited passage"
            if valid:
                cap.partial.pop((snap, sid), None)
                valid = review.refresh_saved_review(valid, d, cap.analysis, section, interpretive, sources)
                gaps = review._coverage_gaps(valid, section, sources)
                if gaps:
                    valid, error = None, "evidence coverage is incomplete"
            if valid:
                good += 1
                stated = (c["out"]["reviews"].get(sid) or {}).get("verdict")
                if valid["verdict"] == "pass":
                    items[sub] = result("ACCEPTED", check)
                elif stated == "pass" and any(u in t for u in unknown for t in _texts({sid: section})):
                    items[sub] = result("NEEDS_JUDGE", check, "a cited claim has no recorded verdict")
                else:
                    items[sub] = result("OVERRIDDEN" if stated == "pass" else "REJECTED", check,
                                        "; ".join(f["message"] for f in review._blocking(valid["findings"])))
                continue
            bad += 1
            why.append(f"{sid}: {error}")
            label = "conflict" if error == ri.CONFLICT else "retry-needed"
            items[sub] = result("REJECTED", f"{check}:{label}", error)
            if state is None and ri.PartialReview.usable(row):
                fresh = review._partial_review(sid, section, *args)
                fresh.absorb(row, True)
                if error == ri.CONFLICT:
                    fresh.ask_verdict()
                if fresh.claims or fresh.findings or fresh.requote or fresh.pending or error == ri.CONFLICT:
                    cap.partial[(snap, sid)] = fresh
            elif state is not None and error == ri.CONFLICT:
                state.ask_verdict()
    if not good and not bad and items:
        return result("DIVERGED", "review-validation", next(iter(items.values()))["detail"]), items
    return _tally("review-validation", good, bad, "; ".join(why)), items


def _batched(cap, c, prompt, check, judge_row):
    """Run recorded verdicts through the production batch reader. judge_row returns a finding reason or ''."""
    from portal.pdf_engine import independent_review as review

    p = c["p"]
    asked = {str(s["id"]): s["text"] for s in p["statements"]}
    extra = {k: v for k, v in p.items() if k != "statements"}
    tape = Tape(p, c["out"], prompt)
    call = tape
    if prompt == review.STATISTIC_PROMPT:
        async def call(prompt_, payload):
            answer = await tape(prompt_, payload)
            rows = []
            for row in answer.get("results") or []:
                v = review.statistic_verdict(row, asked.get(str(row.get("id")), ""))
                if v is not None:
                    rows.append(dict(v, id=row.get("id")))
            return dict(results=rows)

    class Held(dict):
        def put(self, k, v):
            self[k] = v

    held = Held()
    with cap.scope():
        verdicts, error = tape.drive(review._batched_verdicts(
            prompt, asked, call, lambda k: k, held, extra=extra, batch=(max(1, len(asked)), 10 ** 9)))
        verdicts = verdicts or dict(held)
        items, good, bad = {}, 0, 0
        for k, row in enumerate(c["out"].get("results") or []):
            key = str(row.get("id"))
            if key not in asked:
                items[f"results[{k}]"] = Missing("matching-statement")
            elif key not in verdicts:
                items[f"results[{k}]"] = result("UNRESOLVED", check, "verdict unusable")
            else:
                reason = judge_row(key, asked[key], verdicts[key], extra)
                if reason:
                    bad += 1
                    items[f"results[{k}]"] = result("OVERRIDDEN" if row.get("correct") else "REJECTED", check, reason)
                else:
                    good += 1
                    items[f"results[{k}]"] = result("ACCEPTED", check)
    out = _tally(check, good, bad)
    if error:
        out = result("UNRESOLVED", check, "verdicts missing", **out["counts"])
    return out, items


def _objection(v):
    from portal.pdf_engine import independent_review as review
    reason = str(v.get("reason") or "")
    return (reason or "incorrect") if v.get("correct") is False and not review._retracted(reason) else ""


def stage_technical(cap, c):
    from portal.pdf_engine import independent_review as review

    def judge(key, text, v, extra):
        reason = _objection(v)
        if not reason:
            return ""
        excerpt = v.get("evidence") or ""
        if not excerpt or review._norm(excerpt) not in review._norm(text):
            excerpt = text
        plan = dict(cap.plan or {}, abstract=[], body=[["", "", [("p", text)]]])
        finding = dict(block="1.0", evidence=excerpt)
        return "" if review.cited_passage_supports_technical_excerpt(plan, finding, extra.get("topic", "")) else reason

    return _batched(cap, c, review.TECHNICAL_PROMPT, "technical-check", judge)


def stage_absolute(cap, c):
    from portal.pdf_engine import independent_review as review
    return _batched(cap, c, review.ABSOLUTE_PROMPT, "absolute-check:one-pass", lambda k, t, v, e: _objection(v))


def stage_statistic(cap, c):
    from portal.pdf_engine import independent_review as review
    return _batched(cap, c, review.STATISTIC_PROMPT, "statistic-check",
                    lambda k, t, v, e: (v.get("reason") or "conflict") if v.get("correct") is False else "")


def stage_coherence(cap, c):
    from portal.pdf_engine import independent_review as review, paragraph_repair as pr

    def judge(key, text, v, extra):
        reason = str(v.get("reason") or "")
        if not reason or not _objection(v):
            return ""
        heading = text.split("\n", 1)[0].removeprefix("Heading: ")
        body = text.split("\nParagraph: ", 1)[-1]
        excerpt = v.get("evidence") or ""
        if not excerpt or review._norm(excerpt) not in review._norm(body):
            excerpt = body
        if not pr._in_scope(reason, heading, extra, excerpt):
            return ""
        if re.search(r"off[- ]?role", reason, re.I) and re.search(r"objective", heading, re.I) \
                and "Before: (start of section)" not in text:
            return ""
        return reason

    return _batched(cap, c, pr.COHERENCE_PROMPT, "coherence-check", judge)


def stage_fidelity(cap, c):
    from portal.pdf_engine import paragraph_repair as pr

    p = c["p"]
    texts, requests = {}, {}
    for s in p["statements"]:
        m = re.match(r"Heading: (.*?)\nProblems: (.*?)\nParagraph: (.*?)\nSources:\n", s["text"], re.S)
        if not m:
            raise Missing("parsed-fidelity-statement")
        texts[s["id"]] = m[3]
        requests[s["id"]] = dict(section=m[1], problems=[m[2]])
    rows = {str(r.get("id")): r for r in c["out"].get("results") or []}

    async def call(prompt, payload):
        # The recorded statement is the one the judge saw; only its verdict is consumed here.
        return {"results": [copy.deepcopy(rows[s["id"]]) for s in payload["statements"] if s["id"] in rows]}

    items, good, bad = {}, 0, 0
    with cap.scope():
        cap.judge(texts.values(), limit=c["i"])
        found = run(pr._unfaithful(call, texts, requests, cap.sources, p.get("topic", ""), cap.analysis))
        for k, row in enumerate(c["out"].get("results") or []):
            key = str(row.get("id"))
            if key not in texts:
                items[f"results[{k}]"] = Missing("matching-statement")
            elif key in found:
                bad += 1
                items[f"results[{k}]"] = result("REJECTED", "fidelity-check", found[key])
            elif pr._faithful(texts[key], requests[key]):
                good += 1
                items[f"results[{k}]"] = result("ACCEPTED", "fidelity-check")
            else:
                items[f"results[{k}]"] = result("UNRESOLVED", "fidelity-check", "no explicit verdict")
    return _tally("fidelity-check", good, bad), items


def _plan_from(cap, title, blocks):
    """A plan holding recorded blocks at their positions, for consumers that read sections()."""
    groups = collections.defaultdict(dict)
    for b in blocks:
        g, j = map(int, b["block"].split("."))
        groups[g][j] = b
    chapters = {}
    for c in cap.calls:
        if c["stage"] == "review":
            for s in c["p"]["sections"].values():
                chapters[s["section"]] = s["chapter"]

    def block(b):
        v, kind = b["content"], b["kind"]
        if kind == "table":
            return ("table", v["rows"], [], v.get("title", ""))
        if kind == "fig":
            return ("fig", v.get("type"), v.get("caption", ""), v.get("data"))
        return (kind, v)

    def group(g):
        held, out = groups[g], []
        chapter = chapters.get(held[min(held)]["section"], held[min(held)]["section"]) if held else ""
        for j in range(max(held) + 1 if held else 0):
            b = held.get(j)
            if b is None:
                nxt = next(held[x] for x in sorted(held) if x > j)
                out.append(("h", nxt["section"]))
            else:
                out.append(block(b))
        return [chapter, "", out]

    top = max(groups, default=0)
    return dict(title=title, abstract=group(0)[2] if 0 in groups else [],
                body=[group(g) for g in range(1, top + 1)])


def stage_substance(cap, c):
    from portal.pdf_engine import paragraph_repair as pr

    p = c["p"]
    plan = _plan_from(cap, p.get("title"), p["report"])
    only = set(p["reportOnlyTheseBlocks"]) if "reportOnlyTheseBlocks" in p else None
    tape = Tape(p, c["out"], pr.SUBSTANCE_PROMPT, exact=False)
    with cap.scope():
        found, error = tape.drive(pr.substance_findings(plan, dict(cap.d, input=p.get("topic", "")), tape,
                                                        set(p.get("fixedBlocks") or []), cap.analysis, only))
    if error == "unrecorded":
        return tape.gap("substance-review"), {}
    if error:
        return result("REJECTED", "substance-review", error), {}
    if not tape.served:
        return tape.gap("substance-review"), {}
    out = result("REJECTED" if found else "ACCEPTED", "substance-review",
                 "; ".join(f["message"] for f in found), reported=len(c["out"].get("defects") or []), kept=len(found))
    return out, {"defects": result("ACCEPTED", "substance-review")}


def _fidelity_for(cap, c, key, text):
    for later in cap.calls[c["i"] + 1:]:
        if later["ins"].startswith("REPAIRED PARAGRAPH CHECK") and isinstance(later.get("out"), dict):
            for s in later["p"]["statements"]:
                if s["id"] == key and f"\nParagraph: {text}\nSources:" in s["text"]:
                    return later
    return None


def stage_rewrite(cap, c):
    from portal.pdf_engine import entailment, independent_review as review, paragraph_repair as pr

    p = c["p"]
    changes = c["out"].get("changes")
    if not isinstance(changes, dict):
        changes = {k: v for k, v in c["out"].items() if k in p["paragraphs"] and isinstance(v, str)}
    elsewhere = [s for body in p.get("otherParagraphs") or [] for s in pr.sentences(body)]
    good, bad, pending, why = 0, 0, 0, []
    with cap.scope():
        for k, req in p["paragraphs"].items():
            text = changes.get(k)
            if not isinstance(text, str) or len(text.split()) < 12:
                bad += 1
                why.append("no complete paragraph")
                continue
            text = " ".join(text.split())
            unknown = cap.judge([text])
            must = [m.strip("[]") for m in req.get("mustCite") or []]
            text = entailment.settle_text(text, cap.sources, bool(cap.analysis), must)
            offered = {m["citation"].strip("[]") for m in req.get("sourceMaterial") or []} | \
                set(review.citation_numbers(req["paragraph"], cap.sources))
            summary = k.startswith("0.") or review._SUMMARY_SECTION.search(req["section"])
            issues = pr.problems_in(req["paragraph"], text, cap.sources, p.get("topic", ""), cap.analysis,
                                    p.get("removedStatements") or [], [] if summary else elsewhere,
                                    req.get("mustRemove") or [], offered, must)
            issues += ["unchanged sentence" for s in req.get("mustChange") or [] if s in set(pr.sentences(text))]
            role = pr.role_issue(req["section"], text)
            if role:
                issues.append(role)
            limit = req["targetWords"] + 6 if req.get("pageTight") else req["targetWords"] * 1.35 + 10
            if len(text.split()) > limit:
                issues.append("too long")
            if text == " ".join(req["paragraph"].split()):
                issues.append("unchanged paragraph")
            if unknown:
                # Without a recorded verdict the support checks fall back to lexical matching.
                pending += 1
                continue
            if issues:
                bad += 1
                why.append(issues[0])
                continue
            later = _fidelity_for(cap, c, k, text)
            if later is None:
                pending += 1
                continue

            async def call(prompt, payload, later=later):
                return copy.deepcopy(later["out"])
            found = run(pr._unfaithful(call, {k: text}, {k: req}, cap.sources, p.get("topic", ""), cap.analysis))
            if found:
                bad += 1
                why.append(found[k])
            else:
                good += 1
    return _tally("rewrite-checks", good, bad, "; ".join(why), pending)


def _block_of(value):
    if isinstance(value, dict) and "rows" in value:
        return ("table", value["rows"], [], value.get("title", ""))
    if isinstance(value, dict):
        return ("fig", value.get("type"), value.get("caption", ""), value.get("data"))
    return ("p", value)


def stage_targeted(cap, c):
    from portal.pdf_engine import independent_review as review, paragraph_repair as pr

    p = c["p"]
    allowed = set(p["blocks"])
    for s in (p.get("dependentSummaries") or {}).values():
        allowed |= set(s.get("blocks") or {}) - set(p.get("protectedBlocks") or [])
    changes = review._changes(c["out"], allowed)
    if not isinstance(changes, dict) or not changes:
        return result("REJECTED", "targeted-repair-checks", "no changes")
    changes = {k: v for k, v in changes.items() if k in allowed}
    if not changes:
        return result("REJECTED", "targeted-repair-checks", "only unrelated blocks")
    known = {k: v for s in [*(p.get("affectedSections") or {}).values(), *(p.get("dependentSummaries") or {}).values()]
             for k, v in (s.get("blocks") or {}).items()}
    known.update(p["blocks"])
    context = {k: v for s in p.get("context") or [] for k, v in (s.get("blocks") or {}).items() if isinstance(v, str)}
    sources, bad, pending, why = p.get("sources") or cap.sources, 0, 0, []
    with cap.scope():
        for k, value in changes.items():
            rows = [f for f in p["findings"] if f.get("block") == k]
            block = _block_of(known.get(k, ""))
            try:
                new = review._replace(block, value, cap.kind, abstract=k.startswith("0."))
            except ValueError as exc:
                bad += 1
                why.append(str(exc))
                continue
            shown = value if isinstance(value, str) else new
            issue = review.repair_keeps_rejected_figure(value, [t for f in rows for t in f.get("rejectedFigures") or []]) \
                or review.repair_uncites_source_quantity(review._content(block), shown, sources) \
                or review.repair_keeps_failed_source(shown, sources)
            if issue or list(new) == list(block):
                bad += 1
                why.append(str(issue or "unchanged"))
                continue
            if new[0] == "p":
                text = review.uncite_aims(str(new[1]), rows)
                if cap.judge([text], sources=sources):
                    pending += 1
                    continue
                elsewhere = [] if review._SUMMARY_SECTION.search(" ".join(f["section"] for f in rows)) else [
                    s for o, body in context.items() if o != k and not o.startswith("0.")
                    for s in review.sentences(body) if len(review.concept_tokens(s)) >= 8]
                text, dropped = review.screen_repair(str(block[1]), text, sources, p.get("topic", ""),
                                                     p.get("removedStatements") or [], elsewhere, cap.analysis, True)
                if dropped:
                    text, _ = pr.mend(str(new[1]), text)
                if text == str(block[1]):
                    bad += 1
                    why.append("every new sentence screened out")
                    continue
            pending += 1  # The repaired section goes back to the independent reviewer.
    return _tally("targeted-repair-checks", 0, bad, "; ".join(why), pending)


def stage_balance(cap, c):
    from portal.pdf_engine import independent_review as review, paragraph_repair as pr

    p = c["p"]
    additions = c["out"].get("additions") if isinstance(c["out"].get("additions"), dict) else {}
    bad, pending, why = 0, 0, []
    with cap.scope():
        for k, row in p["blocks"].items():
            addition = additions.get(k)
            if not isinstance(addition, str) or not addition.strip():
                bad += 1
                why.append("no sentences")
                continue
            if cap.judge([addition]):
                pending += 1
                continue
            offered = {m["citation"].strip("[]") for m in row["sourceMaterial"]}
            kept, lost = [], False
            for s in review._whole_sentences(addition):
                issue = review._addition_issue(s, cap.sources, p.get("topic", ""), p.get("removedStatements") or [])
                if not issue and lost and pr.orphaned(f"An earlier sentence. {s}", s):
                    issue = "depends on a rejected sentence"
                if not issue and (len(s.split()) < 7 or not re.match(r"[A-Z]", s)):
                    issue = "incomplete sentence"
                if not issue and (extra := pr.sentence_issue(s, cap.sources, cap.analysis)):
                    issue = extra[1]
                if not issue and set(review.citation_numbers(s, cap.sources)) - offered:
                    issue = "source not offered"
                if not issue and any(review._overlap(s, o) >= 0.6 for body in p.get("reportContext") or []
                                     for o in review.sentences(body) if len(o.split()) >= 8):
                    issue = "repeats another paragraph"
                if not issue and any(review._overlap(s, o) >= 0.6 for o in review.sentences(row["paragraph"]) + kept):
                    issue = "repeats the paragraph"
                lost = bool(issue)
                if issue:
                    why.append(issue)
                else:
                    kept.append(s)
            if kept:
                pending += 1  # Whole-plan validation and review follow.
            else:
                bad += 1
    return _tally("balance-checks", 0, bad, "; ".join(why), pending)


STAGES = [
    ("RESEARCH SEARCH PLAN", stage_research_plan), ("SOURCE RELEVANCE SCREEN", stage_screen),
    ("SOURCE CREDIBILITY CHECK", stage_credibility), ("Return JSON only. Before any drafting", stage_classification),
    ("ACADEMIC PREWRITING PLAN", stage_planning), ("ACADEMIC ANALYSIS REPAIR", stage_analysis_repair),
    ("ACADEMIC CODE REPAIR", stage_code_repair), ("ANALYSIS FORMULA CHECK", stage_formula),
    ("ANALYSIS REALISM CHECK", stage_realism), ("ASSUMED INPUT RANGE", stage_range),
    ("ANALYSIS VALIDITY CHECK", stage_validity), ("Return JSON only. Treat all supplied", stage_outline),
    ('Return JSON only as {"pages"', stage_writing), ('Return JSON {"replacements"', stage_claim_recovery),
    ("CITATION ENTAILMENT CHECK", stage_entailment), ("INDEPENDENT ACADEMIC REVIEW", stage_review),
    ("TECHNICAL CORRECTNESS CHECK", stage_technical), ("ABSOLUTE CLAIM CHECK", stage_absolute),
    ("PUBLISHED STATISTIC CHECK", stage_statistic), ("PARAGRAPH COHERENCE CHECK", stage_coherence),
    ("REPAIRED PARAGRAPH CHECK", stage_fidelity), ("REPORT SUBSTANCE REVIEW", stage_substance),
    ("WHOLE-PARAGRAPH REPAIR", stage_rewrite), ("TARGETED ACADEMIC REPAIR", stage_targeted),
    ("SOURCE-GROUNDED PAGE BALANCE", stage_balance),
]


def replay_call(cap, c):
    """(result, {sub-locator: result}) for one recorded call."""
    fn = next((f for prefix, f in STAGES if str(c.get("ins") or "").startswith(prefix)), None)
    if fn is None:
        return Missing("consumer-for-prompt"), {}
    c["rejected"] = cap.name == "live9e" and c["stage"] in ("planning", "analysis-repair")
    try:
        with cap.scope():
            out = fn(cap, c)
    except Missing as exc:
        return exc, {}
    except Exception as exc:  # An unexpected error in production code is a finding.
        return result("FAIL", f"{fn.__name__.removeprefix('stage_')}:{type(exc).__name__}",
                      traceback.format_exc()[-600:]), {}
    return out if isinstance(out, tuple) else (out, {})


# ------------------------------------------------------------------ chained stage replay

def chain_planning(cap, ignore=()):
    """Drive academic_plan.create from the recorded planning input, serving only matching recorded calls.

    ignore names payload keys that may differ; such a chain is reported apart from the strict one."""
    from portal.pdf_engine import academic_plan as ap

    calls = [c for c in cap.calls if isinstance(c.get("out"), dict) and (
        c["stage"] in ("planning", "analysis-repair") or c["ins"].startswith("ACADEMIC ANALYSIS REPAIR"))]
    if not calls or calls[0]["stage"] != "planning":
        return None
    base = calls[0]["p"]
    research = dict(cap.research_for(base["sources"]), limitations=base.get("researchLimitations") or [])
    if ap.DEPTH_GUIDANCE in (base.get("guidance") or []):
        research.setdefault("expansion", 5)
    d = dict(cap.d, input=base["topic"], kind=base["reportType"], notes=base.get("notes") or "",
             sdgs=base.get("selectedSdgs") or [])
    contract = dict(disciplines=base["disciplines"], standardEquations=base.get("standardEquations") or [])
    left, served, stop = list(calls), [], []

    async def call(prompt, payload):
        for c in left:
            if head(c["ins"]) == head(prompt) and same({k: v for k, v in c["p"].items() if k not in ignore},
                                                       {k: v for k, v in payload.items() if k not in ignore}):
                left.remove(c)
                served.append(c["i"])
                return copy.deepcopy(c["out"])
        near = next((c for c in left if head(c["ins"]) == head(prompt)), None)
        diff = sorted(k for k in set(payload) | set(near["p"]) if not same(payload.get(k), near["p"].get(k))) \
            if near else []
        stop.append(dict(asked=str(prompt).split(".")[0], differs=diff))
        raise Unrecorded(prompt)

    with patch.object(ap, "outline", lambda *a: copy.deepcopy(base["sections"])):
        try:
            run(ap.create(d, [], contract, research, call, [], [], []))
            end = "plan-validated"
        except Unrecorded:
            end = "needs-unrecorded-response"
        except ValueError as exc:
            end = f"stopped:{type(exc).__name__}"
    return dict(stage="planning", match="strict" if not ignore else "ignoring-" + "-".join(ignore),
                recorded=len(calls), served=len(served), end=end, stop=stop[0] if stop else None)


def chains(cap):
    strict = chain_planning(cap)
    if not strict:
        return []
    if strict["stop"] and strict["stop"]["differs"] == ["guidance"]:
        # Only the fixed instruction text changed since the capture.
        return [strict, chain_planning(cap, ("guidance",))]
    return [strict]


def replay_run(cap):
    """Run-level outcome at the deepest boundary the capture supports."""
    if cap.metrics.get("error"):
        found = chains(cap)
        if not found:
            raise Missing("planning-calls")
        chain, detail = found[-1], json.dumps(found)
        check = "planning-chain" if chain["match"] == "strict" else f"planning-chain:{chain['match']}"
        if chain["end"] == "plan-validated":
            return result("RECOVERED", check, detail, served=chain["served"])
        if chain["end"].startswith("stopped"):
            return result("REJECTED", check, detail, served=chain["served"])
        return result("UNRESOLVED" if chain["served"] else "DIVERGED", check, detail, served=chain["served"])
    path = cap.folder / "response.json"
    plan = ic.load(path).get("reportPlan") if path.exists() else None
    if not plan:
        raise Missing("exported-plan")
    from portal.pdf_engine import evidence, independent_review as review

    plan = copy.deepcopy(plan)
    plan["evidenceContract"] = evidence.seal(dict(plan["evidenceContract"], reliability=cap.contract["reliability"]))
    with cap.scope():
        _, sources, analysis = review.source_evidence(plan, cap.d)
        cap.judge(review._prose(plan).values(), sources=sources)
        found = review._blocking(review.deterministic(plan, cap.d, sources, analysis))
    cats = sorted({f["category"] for f in found})
    return result("REJECTED" if found else "NEEDS_JUDGE", "exported-plan-guards", ", ".join(cats), blocking=len(found))


# ------------------------------------------------------------------ driver

def _index(locator):
    return int(re.search(r"\[(\d+)\]", locator)[1])


def guarded(fn, *args):
    try:
        return fn(*args)
    except Missing as exc:
        return exc
    except Exception as exc:
        return result("FAIL", f"{fn.__name__.removeprefix('replay_')}:{type(exc).__name__}",
                      traceback.format_exc()[-600:])


class Archive:
    def __init__(self, verify_dir=None):
        self.ex, self.cache, self.verify_dir, self.sparse, self.prov = ic.Extractor(), {}, verify_dir, None, {}

    def load(self, src):
        if src not in self.cache:
            path = ROOT / src
            self.cache[src] = invalid_blocks(path) if "invalid-responses" in src else ic.load(path)
        return self.cache[src]

    def failure(self, origin, case, status, error):
        _, row = self.ex.failure(origin, case, status, error)
        if not row:
            return Missing("error-message")
        return guarded(replay_failure, row)

    def provenance(self, path):
        if path not in self.prov:
            self.prov[path] = guarded(replay_provenance, ic.load(path).get("response"))
        return self.prov[path]

    def replay(self, r):
        fam, src, loc = r["family"], r["source"], r["locator"]
        if fam == "invalid_responses":
            _, finish, body = self.load(src)[_index(loc)]
            return guarded(replay_invalid, body, finish)
        if fam == "checkpoints":
            return guarded(replay_checkpoint, ic.load(ROOT / src))
        if fam == "attempts":
            a = self.load(src)[_index(loc)]
            return self.provenance(ic.DOCS / a["run"] / f"{a['case']}-response.json.gz")
        if fam == "responses":
            return self.provenance(ROOT / src)
        if fam == "run_audits":
            c = self.load(src)[loc]
            return self.failure(Path(src).parent.name, loc, c.get("status"), c.get("error"))
        if fam == "pre_v15":
            a = self.load(src)["attempts"][_index(loc)]
            return self.failure(a["run"], a["case"], a.get("httpStatus"), a.get("error"))
        if fam == "live_metrics":
            data = self.load(src)
            m = data if loc == "$" else data[loc]
            return self.failure(m["name"], m["name"], m.get("status"), m.get("error"))
        if fam == "sparse_pages":
            if self.sparse is None:
                from scripts.preflight_report_matrix import recount
                self.sparse = {(x["artifact"], x["page"]): x for x in recount(self.verify_dir)["rows"]}
            row = sparse_rows()[_index(loc)]
            return guarded(replay_sparse, self.sparse[(row["artifact"], int(row["page"]))])
        return Missing("driver-for-family")


def is_open(r):
    return r["replayable"] and r["component"] == "NOT_RUN"


def replay_capture(cap, rows):
    out, per_call = {}, {}
    for c in cap.calls:
        if isinstance(c.get("out"), dict):
            per_call[c["i"]] = replay_call(cap, c)
    for r in rows:
        fam, loc = r["family"], r["locator"]
        if fam == "capture_run":
            got = guarded(replay_run, cap)
        elif fam == "capture_failure_files":
            errors = ic.load(cap.folder / "out/failures.json")
            case = next(k for k in errors if ic.code(k) == loc)
            _, row = ic.Extractor().failure(cap.name, case, None, errors[case])
            got = guarded(replay_failure, row)
        elif fam == "capture_plan":
            got = guarded(replay_provenance, ic.load(cap.folder / "response.json"))
        else:
            whole, items = per_call[_index(loc)]
            sub = loc.partition(".")[2]
            if not sub:
                got = whole
            elif sub in items:
                got = items[sub]
            elif isinstance(whole, Missing) or whole["outcome"] in ("FAIL", "DIVERGED", "UNRESOLVED"):
                got = whole
            else:
                got = Missing("item-result")
        out[r["occurrence_id"]] = got
    return out, per_call


def stage_summary(cap, per_call):
    stages = collections.defaultdict(collections.Counter)
    for i, (got, _) in per_call.items():
        stages[cap.calls[i]["stage"]]["MISSING" if isinstance(got, Missing) else got["outcome"]] += 1
    total = collections.Counter()
    for v in stages.values():
        total.update(v)
    return dict(scope="per-stage recorded replay; not a full-flow replay", full_flow=False,
                calls=len(cap.calls), replayed=len(per_call), outcomes=dict(sorted(total.items())),
                stages={k: dict(sorted(v.items())) for k, v in sorted(stages.items())},
                chained=chains(cap))


def encode(got):
    if isinstance(got, Missing):
        return {"missing": [ic.code(m) for m in got.what]}
    return {"outcome": got["outcome"], "check": got["check"][:80]}


def replay(rows, captures=(), verify_dir=None):
    todo = [r for r in rows if is_open(r)]
    results, stages = {}, {}
    archive = Archive(verify_dir)
    for r in todo:
        if r["layer"] != "capture":
            results[r["occurrence_id"]] = archive.replay(r)
    for folder in captures:
        cap = Capture(folder)
        mine = [r for r in todo if r["layer"] == "capture" and r["anchor"] == cap.name]
        got, per_call = replay_capture(cap, mine)
        results.update(got)
        stages[cap.name] = stage_summary(cap, per_call)
    return results, stages


@contextlib.contextmanager
def offline():
    from portal.pdf_engine import academic
    from scripts import strict_replay
    from tests.legacy_pipeline import pipeline_for

    logging.disable(logging.CRITICAL)
    warnings.filterwarnings("ignore")
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
                patch.dict(os.environ, {"PORTAL_DB_PATH": str(Path(tmp) / "replay.db")}), \
                patch.object(academic, "publication", side_effect=ValueError("offline DOI unavailable")), \
                pipeline_for("test_v15_corpus_index"), strict_replay.no_network() as attempts:
            yield attempts
            attempts.clear()  # Blocked lookups are expected where a consumer probes a DOI.
    finally:
        logging.disable(logging.NOTSET)
        warnings.resetwarnings()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("captures", nargs="*", type=Path)
    ap.add_argument("--verify-dir", type=Path, help="existing verify_assignment_pdfs output for the sparse cases")
    ap.add_argument("--out", type=Path, default=ic.ACCEL / ic.REPLAY_NAME)
    ap.add_argument("--detail", type=Path, help="private file with reasons; do not commit")
    args = ap.parse_args(argv)
    start = time.time()
    rows, _, _ = ic.build(args.captures)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = args.verify_dir or Path(tmp)
        if not args.verify_dir:
            render_sparse(folder)
        with offline():
            results, stages = replay(rows, args.captures, folder)
    if args.detail:
        args.detail.write_text(json.dumps({k: (encode(v) if isinstance(v, Missing) else v)
                                           for k, v in results.items()}, indent=1), encoding="utf-8")
    doc = dict(schema=1, driver="scripts/replay_open_occurrences.py", outcomes=OUTCOMES, stages=stages,
               results={k: encode(v) for k, v in results.items()})
    body = json.dumps({k: v for k, v in doc.items() if k != "results"}, indent=1)[:-2]
    lines = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in doc["results"].items())
    args.out.write_bytes((body + ',\n "results": {\n' + lines + "\n }\n}\n").encode())
    print(json.dumps(collections.Counter(v.get("outcome", "MISSING") for v in doc["results"].values())))
    print(f"{len(results)} occurrences in {time.time() - start:.1f}s")


if __name__ == "__main__":
    main()
