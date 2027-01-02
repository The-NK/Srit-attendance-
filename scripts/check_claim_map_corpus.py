"""Build claim maps for every saved live report and check them against its exports, offline.

    python scripts/check_claim_map_corpus.py [--extra SNAPSHOT_OR_CHECKPOINT ...] [--audit N] [--out FILE]

Saved contracts are re-signed with a throwaway secret. For the first N reports the PDFs are
stamped and the existing PDF audit is compared before and after.
"""

import argparse
import collections
import copy
import glob
import gzip
import json
import os
import secrets
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def saved_reports(seed):
    from portal import routes_assignments as routes

    for name in sorted(glob.glob(str(ROOT / "docs/live-verification-v15/**/*-response.json.gz"), recursive=True)):
        try:
            with gzip.open(name, "rt", encoding="utf-8") as f:
                saved = json.load(f)["response"]
        except (OSError, ValueError, KeyError):
            continue
        plan = saved.get("reportPlan") if isinstance(saved, dict) else None
        contract = plan.get("evidenceContract") if isinstance(plan, dict) else None
        if not isinstance(contract, dict) or not contract.get("kind"):
            continue
        d = routes._prepare_render_input(
            {"reportType": contract["kind"], "pinnedTemplate": seed, "draft": saved["draft"], "files": []}, "modern")
        stem = name[:-len("-response.json.gz")]
        yield str(Path(stem).relative_to(ROOT)), d, plan, sorted(glob.glob(stem + "/reports/*"))


def _plans(value):
    if isinstance(value, dict):
        if isinstance(value.get("body"), list) and isinstance(value.get("evidenceContract"), dict):
            yield value
            return
        for v in value.values():
            yield from _plans(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _plans(v)


def extra_reports(name):
    from portal.pdf_engine import checkpoints

    raw = json.loads(Path(name).read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "outputs" in raw:
        found = list(_plans([checkpoints.unpack(v[1]) for v in raw["outputs"].values()]))
        for i, plan in enumerate(found):
            c = plan["evidenceContract"]
            yield f"{Path(name).parent.name}/{i}", dict(kind=c.get("kind"), input=c.get("topic", ""), notes=""), plan, []
    else:
        snap = checkpoints.unpack(raw)
        yield Path(name).parent.name, snap["input"], snap["plan"], sorted(glob.glob(str(Path(name).parent / "*")))


def mapped(d, plan):
    from portal.pdf_engine import claim_tracker, evidence, finding_ledger, independent_review as ir

    plan = copy.deepcopy(plan)
    plan["evidenceContract"] = evidence.seal(plan["evidenceContract"])
    reviews = (plan.get("independentReview") or {}).get("sections") or {}
    contract, sources, analysis = ir.source_evidence(plan, d)
    protected = ir.protected_blocks(plan, analysis)
    t = claim_tracker.Tracker(plan, d, contract, sources, analysis, finding_ledger.Ledger("b"), None)
    t.begin(plan)
    t.record(plan, reviews, [], [], protected)
    t.repair({k: [] for k in t.blocks}, protected, set(), {}, {})
    t.reread(plan, ir.sections(plan, d["kind"]))
    plan["independentReview"] = dict(status="passed", contentHash=ir.content_digest(plan))
    t.approve(plan, plan["independentReview"])
    return json.loads(json.dumps(plan))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--extra", nargs="*", default=[])
    parser.add_argument("--audit", type=int, default=0)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    tmp = tempfile.mkdtemp()
    os.environ.update(PORTAL_SESSION_SECRET=secrets.token_hex(32), PORTAL_DATA_DIR=tmp,
                      PORTAL_DB_PATH=str(Path(tmp) / "c.db"))
    from portal.pdf_engine import claim_export, claim_export_check as check
    from portal.pdf_engine.quality_gate import audit_pdf_bytes
    from portal.pdf_engine.report import get_pdf_page_count

    seed = json.loads((ROOT / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))
    rows = list(saved_reports(seed)) + [r for e in args.extra for r in extra_reports(e)]
    count, failures, audited = collections.Counter(), [], 0
    for name, d, plan, files in rows:
        try:
            mapping = check.approved_map(mapped(d, plan))
        except Exception:
            failures.append(dict(report=name, error=traceback.format_exc()[-600:]))
            continue
        count["maps"] += 1
        count["claims"] += len(mapping["claims"])
        text = claim_export.manifest(mapping)
        files = [f for f in files if f.endswith((".pdf", ".docx"))]
        audit = bool(files) and audited < args.audit
        audited += audit
        for f in files:
            kind, data = f.rsplit(".", 1)[1], Path(f).read_bytes()
            stamped = (claim_export.stamp_pdf if kind == "pdf" else claim_export.stamp_docx)(data, text)
            count[kind] += 1
            count["statementsChecked"] += check.missing(mapping, "")[1]
            failures += [dict(report=name, error=e) for e in check.check(stamped, kind, mapping)]
            if audit and kind == "pdf":
                pages = get_pdf_page_count(data)
                kw = dict(expected_pages=pages, kind=d["kind"], plan=plan)
                same = get_pdf_page_count(stamped) == pages and audit_pdf_bytes(data, **kw) == audit_pdf_bytes(stamped, **kw)
                count["audited"] += 1
                if not same:
                    failures.append(dict(report=name, error="audit differs after stamping"))
    out = dict(count, failures=failures)
    if args.out:
        args.out.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
