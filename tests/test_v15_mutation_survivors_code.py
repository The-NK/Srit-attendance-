"""Regressions for mutation survivors in assertions, breaker recovery, citations and stored renders."""

import ast
import json
import re
from pathlib import Path

import pymupdf
import pytest

from portal.pdf_engine import academic_plan, code_boundaries, code_recovery, planner, quality_gate
from portal.pdf_engine.citation_ranges import expand_citations
from tests.test_v15_preflight_mutation_map import BREAKER, STALE, VOLUME, audit, load, pdf, store  # noqa: F401
from tests.test_v15_preflight_mutations import FAITHFUL, PASSAGE, clean, refused, report, source


# ------------------------------------------------------------------ assertion

@pytest.mark.parametrize("check", ["volume(120, 0.75) is not None", "volume(120, 0.75) != None",
                                   "not (volume(120, 0.75) is None)", "None is not v",
                                   "v is not None and volume(1, 2) is not None"])
def test_presence_only_assertion_is_refused(check):
    code = VOLUME + "v = volume(120, 0.75)\nassert " + check
    assert "only check that a result exists" in academic_plan.code_issue(code, None, planning=True)
    assert academic_plan.code_issue(code + "\nassert v == 90", None, planning=True) == ""


@pytest.mark.parametrize("code", [
    "def find(xs, t):\n    for x in xs:\n        if x == t: return x\n    return None\nassert find([1, 2], 2) is not None",
    "def find(d, k):\n    return d.get(k)\nassert find({'a': 1}, 'a') is not None",
    "def find(xs, t):\n    for x in xs:\n        if x == t: return x\nassert find([1, 2], 2) is not None",
    "def find(x):\n    return x if x > 0 else None\nassert find(2) is not None",
])
def test_presence_check_of_an_optional_result_is_kept(code):
    assert "only check that a result exists" not in code_boundaries.boundary_issue(code)


# ------------------------------------------------------------------ breaker reset

def repaired(code):
    return ast.unparse(code_boundaries.corrected(code)[0])


def far(code, n=30):
    return code.replace(">= 3", f">= {n}").replace("range(3)", f"range({n})")


@pytest.mark.parametrize("n", [25, 30, 100])
def test_distant_threshold_is_examined(n):
    assert code_boundaries.boundary_issue(far(BREAKER, n)) == ""
    bad = far(STALE, n)
    assert re.search(rf"needs {n} events to leave state 'CLOSED' at first, but only 1 after",
                     code_boundaries.boundary_issue(bad))
    fixed = repaired(bad)
    assert fixed and code_boundaries.boundary_issue(fixed) == ""


def test_distant_threshold_held_in_state_is_examined():
    bad = far(STALE).replace(">= 30", ">= st['limit']").replace("'n': 0}", "'n': 0, 'limit': 30}")
    assert "needs 30 events" in code_boundaries.boundary_issue(bad)


def test_distant_probe_stops_at_its_budget(monkeypatch):
    monkeypatch.setattr(code_recovery, "FAR_SECONDS", -1)
    assert code_boundaries.boundary_issue.__wrapped__(far(STALE)) == ""


def nest(code, path="st['c']['n']", init="'c': {'n': 0}"):
    return code.replace("st['n']", path).replace("'n': 0", init)


@pytest.mark.parametrize("path,init", [("st['c']['n']", "'c': {'n': 0}"),
                                       ("st['c']['d']['n']", "'c': {'d': {'n': 0}}"),
                                       ("st['c'][0]['n']", "'c': [{'n': 0}]")])
def test_nested_counter_is_examined_and_repaired(path, init):
    assert code_boundaries.boundary_issue(nest(BREAKER, path, init)) == ""
    bad = nest(STALE, path, init)
    assert "needs 3 events to leave state 'CLOSED' at first, but only 1" in code_boundaries.boundary_issue(bad)
    fixed = repaired(bad)
    assert fixed and f"{path} = 0" in fixed
    assert academic_plan.code_issue(fixed, None, planning=True) == ""


def test_nested_history_is_examined():
    bad = nest(STALE, "st['c']['h']", "'c': {'h': []}").replace(
        "st['c']['h'] += 0 if ok else 1", "st['c']['h'].extend([] if ok else [1])").replace(
        "st['c']['h'] >= 3", "len(st['c']['h']) >= 3")
    assert "history is kept" in code_boundaries.boundary_issue(bad)
    assert ".clear()" in repaired(bad)


# ------------------------------------------------------------------ citations

ALL = "[1, 2, 3, 4, 5, 6, 7]"


@pytest.mark.parametrize("group", ["[1-7]", "[1–7]", "[1; 7]"])
def test_grouped_citation_out_of_range(group):
    ledger = [source(1, PASSAGE)]
    clean(report(FAITHFUL, ledger=ledger))
    bad = FAITHFUL.replace("[1]", group)
    refused(report(bad, ledger=ledger), r"citation: Citation \[7\] has no")
    with pytest.raises(ValueError, match="outside the supplied reference list"):
        planner._sanitize_citations(bad, 1)
    font = str(Path(quality_gate.__file__).parent / "fonts" / "LiberationSans-Regular.ttf")
    with pymupdf.open(stream=pdf(text="Gutters."), filetype="pdf") as doc:
        doc[1].insert_text((60, 400), f"Diverters reduce sediment {group}.", fontname="lib", fontfile=font)
        assert "have no matching reference" in audit(doc.tobytes())


@pytest.mark.parametrize("text,want", [
    ("Diverters reduce sediment [1-7].", f"Diverters reduce sediment {ALL}."),
    ("Diverters reduce sediment [1–3, 5].", "Diverters reduce sediment [1, 2, 3, 5]."),
    ("Diverters reduce sediment [1; 4; 6].", "Diverters reduce sediment [1, 4, 6]."),
    ("This was shown in [2-3] for tiled roofs.", "This was shown in [2, 3] for tiled roofs."),
    ("Several studies [1-2] agree.", "Several studies [1, 2] agree."),
    ("[1-2] report lower sediment.", "[1, 2] report lower sediment."),
])
def test_grouped_citations_become_comma_lists(text, want):
    assert expand_citations(text) == want
    assert want in quality_gate.normalize_math_and_prose(text)


def test_ingested_range_reaches_the_comma_parsers():
    assert planner._sanitize_citations("Diverters reduce sediment [1–3].", 5) == "Diverters reduce sediment [1, 2, 3]."
    assert quality_gate.normalize_math_and_prose("Diverters reduce sediment [1-3].",
                                                 strip_abstract_cits=True) == "Diverters reduce sediment."


@pytest.mark.parametrize("text", [
    "Scores lie in [1-5] for every respondent.",
    "Each item uses the interval [1-5].",
    "Respondents rated comfort [1-5] after the visit.",
    "The weight is drawn uniformly from [1-9].",
    "Values are clipped to [1-10].",
    "The cohort [18-25] years was surveyed.",
    "Children [6-12] months old were enrolled.",
    "Recovery took [3-5] days.",
    "The gain stays within [0-1].",
    "The gain is [2-4] under load.",
    "Take x[1-3] from the buffer.",
    "The matrix A = [1; 2] is fixed.",
    "Call plot([1-3]) next.",
    "The span [5-2] is odd.",
    "The record [1990-2000] is long.",
    "[1-5]",
])
def test_numeric_intervals_are_left_alone(text):
    assert expand_citations(text) == text


# ------------------------------------------------------------------ artifact identity

@pytest.mark.parametrize("damage", [None, {}, {"modern": ""}])
def test_render_without_a_digest_is_refused(store, damage):  # noqa: F811
    first, second = pdf(), pdf(text="Swapped content.")
    meta = store(first)
    path, _ = load(meta)
    assert path.read_bytes() == first
    held = {k: v for k, v in meta.items() if k != "pdfSha256"}
    if damage is not None:
        held["pdfSha256"] = damage
    (path.parent / "meta.json").write_text(json.dumps(held), encoding="utf-8")
    path.write_bytes(second)
    with pytest.raises(ValueError, match="The stored PDF could not be verified."):
        load(meta)
    assert load(store(second))[0].read_bytes() == second
