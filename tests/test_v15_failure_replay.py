"""Replay every captured V15 failure offline. The corpus is built by scripts/build_failure_corpus.py."""

import copy
import gzip
import json
import re
from pathlib import Path

import pytest

from portal.pdf_engine import (
    bibliography, evidence, finding_ledger as fl, independent_review as review, recovery_budget,
    recovery_engine, recurrence, section_integrity,
)

CORPUS = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "v15_failure_corpus.json.gz").read_bytes()))
REPLACEMENT = "Quartz oscillators hold a steady reference frequency inside sealed ceramic packages."


def alone(row):
    f = dict(row["finding"])
    key = f["block"] if re.fullmatch(r"\d+\.\d+", str(f.get("block"))) else "1.1"
    f["block"], f["sectionId"] = key, "s" + key
    section = dict(id="s" + key, page=f.get("page"), section=f.get("section") or "Section",
                   chapter=f.get("chapter") or f.get("section") or "Section", blocks={key: row["content"]})
    other = dict(id="s99.0", page=9, section="Appendix", chapter="Appendix",
                 blocks={"99.0": "Unrelated closing remarks about laboratory scheduling."})
    return f, {section["id"]: section, "s99.0": other}


def passing(view):
    return {sid: dict(verdict="pass", claims=[], findings=[]) for sid in view}


def blocking(reviews):
    return [f for r in reviews.values() for f in r["findings"] if f["severity"] in review.BLOCKING]


def test_corpus_covers_every_report_type():
    assert {r["kind"] for r in CORPUS["findings"]} == {"caseStudy", "mini", "seminar"}
    assert len(CORPUS["findings"]) >= 500 and len(CORPUS["failures"]) >= 300


@pytest.mark.parametrize("kind", ["caseStudy", "mini", "seminar"])
def test_no_captured_finding_clears_on_unchanged_content(kind):
    lost, stuck = [], []
    for row in CORPUS["findings"]:
        if row["kind"] != kind:
            continue
        f, view = alone(row)
        ledger = fl.Ledger("replay")
        first = passing(view)
        first[f["sectionId"]] = dict(verdict="fail", claims=[], findings=[f])
        ledger.apply(view, first, [])
        again, _ = ledger.apply(copy.deepcopy(view), passing(view), [])
        if [g["message"] for g in blocking(again)] != [f["message"]]:
            lost.append((row["origin"], f["category"], f["message"]))
            continue
        fixed = copy.deepcopy(view)
        fixed[f["sectionId"]]["blocks"][f["block"]] = REPLACEMENT
        after, _ = ledger.apply(fixed, passing(fixed), [])
        if blocking(after) or ledger.open_entries():
            stuck.append((row["origin"], f["category"]))
    assert not lost and not stuck


def test_every_captured_finding_has_a_stable_identity():
    for row in CORPUS["findings"]:
        f = row["finding"]
        moved = dict(f, block="42.7", page=42)
        assert recurrence.key(f) == recurrence.key(moved)
        assert recurrence.recurring([f], [f]) == [f]
        assert review.classify_finding(f)


@pytest.mark.parametrize("run", CORPUS["liveRounds"], ids=lambda r: r["origin"])
def test_live_review_sequence_keeps_every_untouched_defect(run):
    ledger, raised = fl.Ledger("live"), []
    for step in run["rounds"]:
        view = step["inventory"]
        reviews = passing(view)
        for f in step["findings"]:
            reviews[f["sectionId"]]["findings"].append(dict(f))
            reviews[f["sectionId"]]["verdict"] = "fail"
        out, _ = ledger.apply(view, reviews, [], fresh=set(step["read"]))
        now = fl.View(view)
        open_blocks = {f["block"] for f in blocking(out)}
        for entry in raised:
            key, _ = ledger._where(now, entry)
            if key and entry["kind"] == "intrinsic" and entry["status"] == "open":
                assert key in open_blocks
            if key and entry["kind"] == "intrinsic":
                assert entry.get("resolution") in (None, "independent evidence")
        raised = list(ledger.entries)
    assert raised


def test_live9d_conclusion_defect_stays_open():
    run = next(r for r in CORPUS["liveRounds"] if r["origin"] == "live9d")
    index = next(i for i, s in enumerate(run["rounds"])
                 if any(f["category"] == "misleading evidence" for f in s["findings"]))
    ledger = fl.Ledger("live")
    step = run["rounds"][index]
    ledger.reconcile(step["inventory"], {"review": step["findings"]})
    last = run["rounds"][-1]["inventory"]
    added, _ = ledger.reconcile(last, {"review": []})
    assert [f["category"] for f in added] == ["misleading evidence"]


def test_live9d_report_defects_are_caught():
    plan = next(p for p in CORPUS["plans"] if p["origin"] == "live9d")
    sources = {str(i): e for i, e in enumerate(plan["ledger"], 1)}
    assert bibliography.printed(evidence.references(plan), sources) == {5: 2}
    assert bibliography.printed(evidence.references(plan)) == {5: 2}
    found = section_integrity.findings(plan, review.sections(plan, plan["kind"]), (), plan["kind"])
    assert {f["category"] for f in found if f["section"] == "7.1 Results"} == {"dangling reference", "incomplete section"}


def test_every_captured_failure_has_a_bounded_recovery():
    for row in CORPUS["failures"]:
        error = ValueError(row["message"])
        kind, _ = recovery_engine.classify(row["code"], error)
        passes = 0
        while recovery_engine.should_retry(kind, passes, False):
            passes += 1
        assert passes <= recovery_engine.MAX_RECOVERIES
        if kind == recovery_engine.ACADEMIC:
            assert not recovery_engine.should_retry(kind, 1, True)
            masked = ValueError(row["message"])
            masked.provider_failure, masked.provider_code = True, "AI_RATE_LIMIT"
            assert recovery_engine.classify(row["code"], masked)[0] == recovery_engine.QUOTA
        assert recovery_budget.signature(row["code"], error) == recovery_budget.signature(
            row["code"], ValueError(row["message"].upper()))


@pytest.mark.parametrize("kind", ["caseStudy", "mini", "seminar"])
def test_live9d_code_and_diagram_are_enforced_in_review(kind):
    from portal.pdf_engine import reliability

    saved = next(p for p in CORPUS["plans"] if p["origin"] == "live9d")
    plan = copy.deepcopy({k: saved[k] for k in ("title", "body", "abstract")})
    d = dict(kind=kind, input=plan["title"])
    found = review._artifact_findings(plan, d, review.sections(plan, kind), set())
    assert {f["category"] for f in found} == {"code boundary", "diagram semantics"}
    assert review.settle_diagrams(plan, d, set())
    left = review._artifact_findings(plan, d, review.sections(plan, kind), set())
    assert [f["category"] for f in left] == ["code boundary"]
    group, i = review._locate(plan, left[0]["block"])
    from tests.test_v15_systemic_reliability import ON

    with reliability.scope(ON):
        with pytest.raises(ValueError):
            review._replace(group[i], group[i][1], kind)
        fixed = group[i][1].replace("b['ts'] = now", "b['ts'] = max(b['ts'], now)")
        assert review._replace(group[i], fixed, kind)[0] == "code"
