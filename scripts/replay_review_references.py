"""Replay recorded reviewer statement references against the saved plans of the same run.

Usage: python scripts/replay_review_references.py [baseline_rev]
No model is called. Recorded prompts omit the payload, so each response is matched to the
final saved plan of its run that fits it best.
"""
import collections
import gzip
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from portal.pdf_engine import independent_review as new  # noqa: E402

CANON = re.compile(r"(\d+\.\d+)#\d+")


def baseline(rev):
    src = subprocess.run(["git", "show", f"{rev}:portal/pdf_engine/independent_review.py"], cwd=ROOT,
                         capture_output=True, check=True).stdout.decode("utf-8")
    spec = importlib.util.spec_from_loader("portal.pdf_engine._baseline_review", loader=None)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = "portal.pdf_engine"
    exec(compile(src, "baseline", "exec"), mod.__dict__)
    return mod


def plans(run):
    for f in sorted(run.glob("*-response.json.gz")):
        try:
            resp = json.loads(gzip.open(f, "rt", encoding="utf-8").read())["response"]
            plan = resp["reportPlan"]
            ledger = (plan.get("evidenceContract") or {}).get("researchLedger") or []
            sources = {str(e.get("citation")): e for e in ledger if isinstance(e, dict)}
            yield new.sections(plan, resp.get("reportType") or "caseStudy"), sources
        except Exception:
            continue


def responses(f):
    for line in gzip.open(f, "rt", encoding="utf-8", errors="ignore"):
        try:
            reviews = json.loads(json.loads(line)["response"]).get("reviews")
        except Exception:
            continue
        if isinstance(reviews, dict):
            yield {sid: [c for c in r.get("claims") or [] if isinstance(c, dict)]
                   for sid, r in reviews.items() if isinstance(r, dict) and isinstance(r.get("claims"), list)}


def resolve(mod, section, c, sources):
    index = mod._statement_index(section)
    value = str(c["statement"])
    m = re.fullmatch(r"\s*(?:statement(?:Index)?\s*[:=]\s*)?\[?s?(\d+\.\d+#\d+)\]?\s*", value, re.I)
    if m and m[1] in index:
        return index[m[1]]
    if hasattr(mod, "_canonical_statement"):
        key = mod._canonical_statement(value, index)
        if key in index:
            return index[key]
    if not hasattr(mod, "_resolve_statement"):
        return None
    return mod._resolve_statement(section, c, str(c.get("block") or ""), c.get("claim"), sources)


def shape(value):
    if CANON.fullmatch(value):
        return "canonical ID absent from index"
    if re.fullmatch(r"\d+\.\d+", value):
        return "bare block ID"
    return "prose excerpt" if len(value.split()) > 3 else "other ID form"


def fit(inv, sources, reviews):
    score = 0
    for sid, claims in reviews.items():
        if sid not in inv:
            continue
        score += 1
        for c in claims:
            if c.get("statement") in (None, ""):
                continue
            hit = resolve(new, inv[sid], c, sources)
            if hit:
                cite = str(c.get("citation") or "").strip("[] ")
                score += 2 + (2 if cite and cite in new.citation_numbers(hit["text"], sources) else 0)
    return score


def main(rev="f7f15d8"):
    old = baseline(rev)
    table = collections.defaultdict(collections.Counter)
    total = collections.Counter()
    for f in sorted((ROOT / "docs/live-verification-v15").glob("run*/model-responses.jsonl.gz")):
        total["runs"] += 1
        saved = None
        for reviews in responses(f):
            refs = [(sid, c) for sid, cs in reviews.items() for c in cs if c.get("statement") not in (None, "")]
            if not refs:
                continue
            total["responses"] += 1
            total["references"] += len(refs)
            if saved is None:
                saved = list(plans(f.parent))
            best = max(saved, key=lambda p: fit(*p, reviews), default=None)
            for sid, c in refs:
                value = str(c["statement"])
                kind = shape(value)
                section = best[0].get(sid) if best else None
                if section is None:
                    if kind != "canonical ID absent from index":
                        table[kind]["unmatched"] += 1
                    else:
                        total["canonical unmatched"] += 1
                    continue
                if kind == "canonical ID absent from index":
                    if value in old._statement_index(section):
                        total["canonical valid"] += 1
                        continue
                    if CANON.fullmatch(value)[1] not in section["blocks"]:
                        total["canonical in absent block"] += 1
                        continue
                a, b = resolve(old, section, c, best[1]), resolve(new, section, c, best[1])
                row = table[kind]
                row["matched"] += 1
                row["before"] += bool(a)
                row["after"] += bool(b)
                if b and b["block"] in section.get("codeBlocks", []):
                    row["code"] += 1
                if b and isinstance(section["blocks"][b["block"]], dict):
                    row["table/figure"] += 1
    print(json.dumps(dict(baseline=rev, totals=total, byShape=table), indent=1, sort_keys=True))


if __name__ == "__main__":
    main(*sys.argv[1:])
