"""Enumerate error producers and consumers on the assignment path from source.

    python scripts/build_failure_inventory.py [--check] [--out PATH]

Reads source with `ast`; the only code executed is the pure classification policy. No network.
"""

import argparse
import ast
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs/live-verification-v15/accelerated/preflight-failure-inventory.json"

SHARED = ("routes_assignments", "incidents", "reliability", "reliability_http", "report_runtime", "report_docx",
          "claim_checks", "stage_budget", "job_metrics", "ai_provider", "providers", "gemini_router",
          "model_health", "model_tiers", "openrouter_free", "auth", "account_security", "models",
          "templates_repo", "db", "router", "capabilities", "privacy", "layout_engine", "diagram_renderer")
FRONTEND = ("assignments.js", "shell.js", "pocket-universe.js")
CODE = re.compile(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$")
CODE_FUNCS = {"ReliabilityError": 1, "Failure": 1, "AIProviderError": 1}

# code: (defect owner, cause, recovery scope, durable outcome)
POLICY = {
    "ACADEMIC_VERIFICATION_INCOMPLETE": ("generator", "invalid_generation", "pipeline pass", "checkpoint kept or assembled content discarded"),
    "ACADEMIC_REVIEW_TIMEOUT": ("service", "local_budget", "review", "review sections kept"),
    "GENERATED_CODE_REPAIR_INCOMPLETE": ("generator", "code_defect", "code example", "checkpoint kept"),
    "PERFORMANCE_EVIDENCE_REQUIRED": ("generator", "missing_evidence", "assembled content", "assembled content regenerated once"),
    "MEASUREMENT_EVIDENCE_REQUIRED": ("generator", "missing_evidence", "assembled content", "assembled content regenerated once"),
    "PDF_EXPORT_INCOMPLETE": ("renderer", "renderer_crash", "one file", "plan kept"),
    "WORD_EXPORT_FAILED": ("renderer", "renderer_crash", "one file", "nothing published before release; PDF kept on later rebuild"),
    "TEMPLATE_FIELD_OVERFLOW": ("student", "invalid_input", "none", "none"),
    "RECOVERY_EXHAUSTED": ("generator", "local_budget", "none or one fresh start", "ledger blocks resubmission"),
    "PROVIDER_LIMIT": ("provider", "provider_quota", "none in job", "checkpoint kept"),
    "PROVIDER_TIMEOUT": ("provider", "transport", "provider call", "checkpoint kept"),
    "PROVIDER_UNAVAILABLE": ("provider", "transport", "provider call", "checkpoint kept"),
    "PROVIDER_RESPONSE_INVALID": ("provider", "malformed_output", "provider call", "checkpoint kept, budget charged"),
    "AI_RATE_LIMIT": ("provider", "provider_quota", "provider call", "checkpoint kept"),
    "AI_BUDGET_EXCEEDED": ("operator", "local_budget", "none", "checkpoint kept"),
    "AI_INVALID_SCHEMA": ("provider", "malformed_output", "provider call", "checkpoint kept, budget charged"),
    "AI_EMPTY": ("provider", "malformed_output", "provider call", "checkpoint kept, budget charged"),
    "AI_KEY_MISSING": ("operator", "transport", "none", "checkpoint kept"),
    "AI_PERMISSION": ("operator", "transport", "none", "checkpoint kept"),
    "AI_BAD_REQUEST": ("generator", "transport", "none", "checkpoint kept"),
    "INVALID_INPUT": ("student", "invalid_input", "none", "none"),
    "DATA_CONFLICT": ("storage", "storage", "request", "unchanged"),
    "DATABASE_UNAVAILABLE": ("storage", "storage", "request", "unchanged"),
    "FILE_UNAVAILABLE": ("storage", "storage", "request", "unchanged"),
    "STORAGE_UNAVAILABLE": ("storage", "storage", "request", "previous checkpoint kept"),
    "TIMEOUT": ("service", "transport", "request", "checkpoint kept"),
    "CONNECTION_FAILED": ("service", "transport", "request", "checkpoint kept"),
    "INVALID_DATA": ("service", "malformed_output", "request", "checkpoint kept"),
    "INTERNAL_ERROR": ("unresolved", "unknown", "request", "checkpoint kept"),
    "OPERATION_IN_PROGRESS": ("service", "unknown", "request", "unchanged"),
    "UNSAFE_FILE_PATH": ("service", "unknown", "none", "unchanged"),
    "PDF_PREVIEW_FAILED": ("renderer", "renderer_crash", "none", "none"),
    "SESSION_EXPIRED": ("student", "unknown", "none", "unchanged"),
    "AUTH_RATE_LIMIT": ("student", "unknown", "none", "unchanged"),
}
for _c in ("AI_CIRCUIT_OPEN", "AI_ERROR", "AI_HIGH_DEMAND", "AI_NETWORK", "AI_QUEUE_BUSY", "AI_QUEUE_TIMEOUT",
           "AI_TIMEOUT", "AI_UNAVAILABLE", "AI_UPSTREAM_ERROR"):
    POLICY[_c] = ("provider", "transport", "provider call", "checkpoint kept")

# Codes that are only consumed. Each needs a reason.
CONSUMED_ONLY = {
    "AI_ERROR": "Default code of AIProviderError; every current call site passes an explicit code.",
    "AI_EMPTY": "Defensive alias; no adapter in this tree emits it. Mapped like AI_INVALID_SCHEMA.",
    "AI_QUEUE_TIMEOUT": "Environment setting for the queue wait, also listed for incident logging; expiry produces AI_QUEUE_BUSY.",
    "PDF_PREVIEW_FAILED": "Produced by the notes tool, outside the assignment path.",
}
# Exception classes and the public code they reach on the V15 generate path.
CLASSES = {
    "RecoverableAcademicError": "ACADEMIC_VERIFICATION_INCOMPLETE", "CodeIssue": "GENERATED_CODE_REPAIR_INCOMPLETE",
    "CodeRepairIncomplete": "GENERATED_CODE_REPAIR_INCOMPLETE", "InvalidRender": "PDF_EXPORT_INCOMPLETE",
    "UnsupportedCode": "GENERATED_CODE_REPAIR_INCOMPLETE", "Invalid": "ACADEMIC_VERIFICATION_INCOMPLETE",
    "RequiredFormulaError": "ACADEMIC_VERIFICATION_INCOMPLETE", "SparseLayout": "ACADEMIC_VERIFICATION_INCOMPLETE",
    "UnsupportedQuantity": "ACADEMIC_VERIFICATION_INCOMPLETE",
    "UnsupportedMeasurement": "MEASUREMENT_EVIDENCE_REQUIRED", "ModelMeasurement": "MEASUREMENT_EVIDENCE_REQUIRED",
    "PerformanceEvidenceError": "PERFORMANCE_EVIDENCE_REQUIRED", "FieldOverflow": "TEMPLATE_FIELD_OVERFLOW",
    "PageOverflow": "ACADEMIC_VERIFICATION_INCOMPLETE", "Unrecoverable": "RECOVERY_EXHAUSTED",
    "_QualityAuditError": "ACADEMIC_VERIFICATION_INCOMPLETE", "Withdrawn": "HTTP_409", "_BodyTooLarge": "HTTP_413",
    "AIProviderError": "PROVIDER_UNAVAILABLE", "_Ambiguous": "PROVIDER_RESPONSE_INVALID", "ReliabilityError": "typed",
}
INTERNAL = {n: "Control flow caught inside its own module." for n in
            ("_Endless", "_Exhausted", "_Return", "_Break", "_Continue", "_Skip")}
INTERNAL["_Ambiguous"] = "ValueError for conflicting or non-finite JSON in a provider reply; handled as malformed output."

READ_BACK = [
    ("forged-approval", "portal/routes_assignments.py", "Client-supplied independentReview with a recomputed hash",
     "fixed", "test_v15_preflight_lifecycle.py::test_forged_approval_is_not_read_back"),
    ("approval-without-contract", "portal/routes_assignments.py", "independentReview kept when the contract is absent",
     "fixed", "test_v15_preflight_lifecycle.py::test_approval_without_its_contract_is_dropped"),
    ("verdict-content-mismatch", "portal/routes_assignments.py", "Review verdict bound to other content",
     "fixed", "test_v15_preflight_lifecycle.py::test_verdict_for_other_content_is_not_published"),
    ("lost-findings", "portal/pdf_engine/checkpoints.py", "Corrupt findings record beside intact examined or passed verdicts",
     "fixed", "test_v15_preflight_lifecycle.py::test_corrupt_open_findings_force_a_new_examination"),
    ("rejected-page-count", "portal/pdf_engine/cache.py", "Render with the wrong page count stayed downloadable",
     "fixed", "test_v15_preflight_lifecycle.py::test_interrupted_publication_keeps_the_previous_render"),
    ("replaced-result", "portal/routes_assignments.py", "Poll reported a replaced or expired render as done",
     "fixed", "test_v15_preflight_lifecycle.py::test_replaced_render_is_not_reported_ready"),
    ("cli-resume", "portal/pdf_engine/resume.py", "Operator CLI exported a V15 plan without review",
     "fixed", "test_v15_preflight_lifecycle.py::test_cli_resume_exports_only_approved_content"),
    ("commit-repair-drops-pending", "portal/pdf_engine/checkpoints.py",
     "commit_repair dropped the pending review draft and its failed-run history",
     "fixed", "test_v15_preflight_closure.py::test_repair_keeps_review_history_for_the_real_reviewer"),
    ("untrusted-contract-skips-review", "portal/routes_assignments.py",
     "A plan saved while V15 was off reached the legacy review, which publishes when incomplete",
     "fixed", "test_v15_preflight_closure.py::test_plan_saved_before_v15_is_rebuilt"),
    ("cancel-after-storage", "portal/pdf_engine/publication.py",
     "Cancellation after storage left the render downloadable",
     "fixed", "test_v15_preflight_closure.py::test_cancel_after_storage_withdraws_the_render"),
    ("failed-replacement-revokes", "portal/pdf_engine/publication.py",
     "A failure or cancellation after storage had already revoked the previous render",
     "fixed", "test_v15_export_publication.py::test_failure_after_storage_keeps_the_previous_render"),
    ("rerender-without-review", "portal/routes_assignments.py",
     "Student-edited plans are published as unreviewed by design", "accepted", ""),
]


def sources(root):
    files = [root / "portal" / f"{n}.py" for n in SHARED] + sorted((root / "portal/pdf_engine").glob("*.py"))
    return [f for f in files if f.exists()]


def text(node):
    if node is None:
        return ""
    if isinstance(node, ast.Constant):
        return str(node.value)
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    if isinstance(node, ast.BinOp):
        return text(node.left) + text(node.right)
    if isinstance(node, ast.IfExp):
        return text(node.body) + " | " + text(node.orelse)
    if isinstance(node, ast.Call) and node.args:
        return text(node.args[0])
    return "{" + ast.unparse(node)[:40] + "}"


def name(node):
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


def strings(node):
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def is_code(value):
    return isinstance(value, str) and (bool(CODE.match(value)) or value == "TIMEOUT")


def walk(tree):
    stack = [(tree, "")]
    while stack:
        node, scope = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = f"{scope}.{node.name}" if scope else node.name
        yield node, scope or "<module>"
        stack.extend((child, scope) for child in reversed(list(ast.iter_child_nodes(node))))


def scan(root=ROOT):
    made, used, dynamic = defaultdict(list), defaultdict(set), []
    classes, raises, http, retries, handlers = {}, defaultdict(Counter), [], [], Counter()
    for path in sources(root):
        rel = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        produced, constants = set(), []

        def add(code, node, scope, **kw):
            made[code].append(dict(file=rel, symbol=scope, line=node.lineno, **kw))

        for node, scope in walk(tree):
            if isinstance(node, ast.Constant):
                if is_code(node.value):
                    constants.append(node)
            elif isinstance(node, ast.JoinedStr):
                if re.match(r"(AI|PROVIDER|HTTP)_", text(node)) and "MAX_CONCURRENT" not in text(node):
                    dynamic.append(dict(file=rel, symbol=scope, line=node.lineno, expression=text(node)))
            elif isinstance(node, ast.ClassDef):
                bases = [name(b) for b in node.bases]
                if any(b in classes or b in CLASSES or re.search(r"(Error|Exception)$", b) for b in bases):
                    classes[node.name] = dict(file=rel, bases=bases, line=node.lineno)
            elif isinstance(node, ast.Call):
                fn = name(node.func)
                kw = {k.arg: k.value for k in node.keywords}
                arg = lambda i, k: node.args[i] if len(node.args) > i else kw.get(k)
                if fn in CODE_FUNCS:
                    ai = fn == "AIProviderError"
                    c = arg(1, "code")
                    msg, status = arg(0, "message") if ai else arg(2, "message"), arg(2, "status_code") if ai else arg(4, "status")
                    found = [s for s in strings(c) if is_code(s)] if c is not None else (["AI_ERROR"] if ai else [])
                    for code in found:
                        produced.update(id(n) for n in ast.walk(c)) if c is not None else None
                        add(code, node, scope, message=text(msg)[:200], status=text(status) or ("502" if ai else "409"),
                            action="" if ai else text(arg(3, "action"))[:200],
                            kind="" if ai else name(arg(0, "kind")).lower())
                    if not found:
                        dynamic.append(dict(file=rel, symbol=scope, line=node.lineno, expression=ast.unparse(c)[:80]))
                elif fn == "HTTPException":
                    http.append(dict(file=rel, symbol=scope, line=node.lineno, status=text(arg(0, "status_code")),
                                     message=text(arg(1, "detail"))[:160]))
                if "code" in kw and fn not in CODE_FUNCS and isinstance(kw["code"], ast.Constant) and is_code(kw["code"].value):
                    produced.add(id(kw["code"]))
                    add(kw["code"].value, node, scope, message="", status="", action="", kind="")
            elif isinstance(node, ast.Assign):
                targets = [name(t) for t0 in node.targets for t in ast.walk(t0)]
                if "provider_code" in targets:
                    for n in ast.walk(node.value):
                        if isinstance(n, ast.Constant) and is_code(n.value):
                            produced.add(id(n))
                            add(n.value, node, scope, message="", status="", action="", kind="")
            elif isinstance(node, ast.Tuple) and len(node.elts) == 3 and all(isinstance(e, ast.Constant) for e in node.elts):
                a, b, c = (e.value for e in node.elts)
                if is_code(a) and (isinstance(b, int) or isinstance(c, int)):
                    produced.add(id(node.elts[0]))
                    add(a, node, scope, message=str(c if isinstance(b, int) else b), status=str(b if isinstance(b, int) else c),
                        action="", kind="")
            elif isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and k.value == "code" and isinstance(v, ast.Constant) and is_code(v.value):
                        produced.add(id(v))
                        add(v.value, node, scope, message="", status="", action="", kind="")
            elif isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                raises[rel][name(node.exc.func)] += 1
            elif isinstance(node, ast.ExceptHandler):
                handlers[ast.unparse(node.type) if node.type else "bare"] += 1
            elif isinstance(node, ast.For) and isinstance(node.iter, ast.Call) and name(node.iter.func) == "range" \
                    and re.search(r"attempt|round|retry|pass|cleanup|tries", ast.unparse(node.target)):
                retries.append(dict(file=rel, symbol=scope, line=node.lineno, bound=ast.unparse(node.iter)))
        for node in constants:
            if id(node) not in produced:
                used[node.value].add(rel)
    for js in FRONTEND:
        path = root / "static/tools" / js
        if path.exists():
            for code in set(re.findall(r"['\"]([A-Z][A-Z0-9]*_[A-Z0-9_]+)['\"]", path.read_text(encoding="utf-8"))):
                used[code].add(f"static/tools/{js}")
                made.setdefault(code, [])
    return made, used, dynamic, classes, raises, http, retries, handlers


def tests_index(root):
    index = defaultdict(list)
    for path in sorted((root / "tests").glob("test_*.py")):
        chunks = re.split(r"\n(?=(?:    )?(?:@pytest|(?:async )?def test_))", path.read_text(encoding="utf-8"))
        held = ""
        for chunk in chunks:
            found = re.search(r"def (test_\w+)", chunk)
            if not found:
                held = held + chunk if chunk.lstrip().startswith("@") else ""
                continue
            chunk, held = held + chunk, ""
            for token in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]+", chunk)):
                if is_code(token) or token in CLASSES:
                    index[token].append(f"tests/{path.name}::{found[1]}")
    return index


def corpus(root):
    path = root / "tests/fixtures/v15_failure_corpus.json.gz"
    if not path.exists():
        return {}
    data = json.loads(gzip.decompress(path.read_bytes()))
    fails, finds = data["failures"], data["findings"]
    return {
        "failures": dict(raw=len(fails), deduplicated=len({(f["case"], f["message"]) for f in fails}),
                         replayableAsClassification=sum(bool(f.get("code")) for f in fails),
                         missingCode=sum(not f.get("code") for f in fails),
                         byCode=dict(Counter(f.get("code") or "(none)" for f in fails))),
        "findings": dict(raw=len(finds),
                         deduplicated=len({(json.dumps(f["content"], sort_keys=True), f["finding"].get("message")) for f in finds}),
                         replayable=sum(bool(f.get("content")) for f in finds),
                         missingContext=sum(not f.get("content") for f in finds)),
        "occurrences": [dict(i=i, origin=f.get("origin"), case=f.get("case"), code=f.get("code"), status=f.get("status"))
                        for i, f in enumerate(fails)],
    }


def build(root=ROOT, coverage=True):
    from portal import incidents, routes_assignments as routes
    from portal.pdf_engine import recovery_budget, recovery_engine as engine
    from portal.reliability import Failure, FailureKind

    made, used, dynamic, classes, raises, http, retries, handlers = scan(root)
    index = tests_index(root) if coverage else {}
    rows, unmapped = [], []
    for code in sorted(set(made) | set(incidents.CODES) - {"OK", "CANCELLED", "OTHER"}):
        sites = made.get(code, [])
        if code not in POLICY:
            unmapped.append(dict(code=code, why="no policy", sites=[f"{s['file']}:{s['line']}" for s in sites] or sorted(used[code])))
            continue
        if not sites and code not in CONSUMED_ONLY:
            unmapped.append(dict(code=code, why="consumed but never produced", sites=sorted(used[code])))
        if code not in incidents.CODES and code not in ("SESSION_EXPIRED", "AUTH_RATE_LIMIT"):
            unmapped.append(dict(code=code, why="missing from incidents.CODES", sites=[]))
        owner, cause, scope, outcome = POLICY[code]
        first = next((s for s in sites if s["message"]), sites[0] if sites else {})
        status, message, action, kind = (first.get(k, "") for k in ("status", "message", "action", "kind"))
        public = code
        probe = ValueError("x")
        if code.startswith("AI_"):
            probe.provider_failure, probe.provider_code = True, code
            mapped = routes._service_error(probe).failure
            public, status, message, action, kind = mapped.code, str(mapped.status), mapped.message, mapped.action, mapped.kind.name.lower()
        if public.startswith("PROVIDER_") and not action:
            action, kind = "Your progress is saved. Resume when the service is available.", "retryable"
        if code == "WORD_EXPORT_FAILED":
            status, kind, action = "503", "retryable", "Retry the download."
            message = "The Word document could not be completed. Your verified PDF is saved."
        retry_class = engine.classify(public, probe)[0]
        in_job = (public in routes._GENERATOR_RECOVERY_CODES | routes._CLAIM_CODES) and engine.should_retry(retry_class, 0, False)
        retryable = Failure(FailureKind[kind.upper()], code, "", "", 0).as_dict()["retryable"] if kind.upper() in FailureKind.__members__ else None
        rows.append(dict(
            code=code, publicCode=public, httpStatus=status, publicMessage=message, nextAction=action,
            category=kind, studentRetryable=retryable, retryClass=retry_class, cause=cause, defectOwner=owner,
            inJobRetry=in_job, budgeted=public in routes._BUDGETED_CODES, recoveryScope=scope,
            deadlineSeconds=engine.JOB_DEADLINE if in_job else None,
            retryCost=("one regeneration" if public in routes._CLAIM_CODES else
                       "up to %d further passes" % engine.MAX_RECOVERIES) if in_job else "none in job",
            durableOutcome=outcome, producers=[f"{s['file']}:{s['line']} {s['symbol']}" for s in sites],
            consumers=sorted(used.get(code, ())), note=CONSUMED_ONLY.get(code, ""),
            regressions=index.get(code, [])[:3], regressionCount=len(index.get(code, []))))
    for cls, info in sorted(classes.items()):
        if cls not in CLASSES and cls not in INTERNAL:
            unmapped.append(dict(code=cls, why="exception class without mapping", sites=[f"{info['file']}:{info['line']}"]))
        info.update(publicCode=CLASSES.get(cls, ""), note=INTERNAL.get(cls, ""), regressions=index.get(cls, [])[:3])
    return dict(
        limits=dict(MAX_RECOVERIES=engine.MAX_RECOVERIES, MAX_SHARED_BACKOFF=engine.MAX_SHARED_BACKOFF,
                    REVIEW_DEADLINE=engine.REVIEW_DEADLINE, JOB_DEADLINE=engine.JOB_DEADLINE,
                    JOB_DEADLINE_24_PAGES=engine.job_deadline(24),
                    MAX_UNCHANGED=recovery_budget.MAX_UNCHANGED, MAX_SAME_SIGNATURE=recovery_budget.MAX_SAME_SIGNATURE,
                    MAX_TOTAL=recovery_budget.MAX_TOTAL),
        summary=dict(codes=len(rows), producerSites=sum(map(len, made.values())), exceptionClasses=len(classes),
                     httpSites=len(http), raiseSites=sum(sum(c.values()) for c in raises.values()),
                     retryLoops=len(retries), unmapped=len(unmapped),
                     codesWithoutNamedTest=sorted(r["code"] for r in rows if not r["regressionCount"])),
        unmapped=unmapped, codes=rows, exceptionClasses=classes, dynamicCodes=dynamic,
        raisesByFile={k: dict(v) for k, v in sorted(raises.items())},
        httpErrors=http, retryLoops=retries, handlers=dict(handlers.most_common(40)),
        readBackPaths=[dict(id=i, file=f, path=p, status=s, regression=t) for i, f, p, s, t in READ_BACK],
        corpus=corpus(root) if coverage else {})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = build()
    if not args.check:
        args.out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(dict(data["summary"], unmappedRows=data["unmapped"]), indent=1))
    return 1 if data["unmapped"] else 0


if __name__ == "__main__":
    sys.exit(main())
