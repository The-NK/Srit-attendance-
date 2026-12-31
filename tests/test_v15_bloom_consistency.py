"""Reported values, program parameters and diagram loops must agree with the verified analysis."""

import asyncio
import copy

import pytest

from portal.pdf_engine import academic_plan, analysis_chain, independent_review, planner
from tests.test_v15_academic import ENTRIES, SECTIONS, planning_answer
from tests.test_v15_quantitative_requirements import WALL_COMPARED

BLOOM = {
    "type": "chain",
    "assumptions": "m = array size, n = elements, k = hashes, p = false positive rate.",
    "inputs": {
        "m1": {"value": 10000, "unit": "bits", "meaning": "original bit-array size"},
        "m2": {"value": 20000, "unit": "bits", "meaning": "doubled bit-array size"},
        "n": {"value": 1000, "unit": "count", "meaning": "stored URLs"},
        "k": {"value": 7, "unit": "count", "meaning": "hash functions"},
    },
    "steps": [
        {"symbol": "P1", "label": "False-positive rate, original array",
         "expression": "(1 - exp(-k * n / m1))**k", "unit": "1"},
        {"symbol": "P2", "label": "False-positive rate, doubled array",
         "expression": "(1 - exp(-k * n / m2))**k", "unit": "1"},
    ],
    "checks": [{"label": "Improvement", "left": "P2", "right": "P1", "relation": "<"}],
}
THREE_HASH_CODE = """def hash_url(url, i):
  return (sum(ord(c) for c in url) + i*17) % 100
def add(bits, url):
  for i in range(3): bits[hash_url(url, i)] = 1
def check(bits, url):
  return all(bits[hash_url(url, i)] for i in range(3))
b = [0]*100
add(b, 'test.com'); assert check(b, 'test.com') == True"""
MATCHING_CODE = "k = 7\n" + THREE_HASH_CODE.replace("range(3)", "range(k)")
TOPIC = "Bloom Filters for Detecting Duplicate Web Crawler URLs"


def review(text, analysis, notes=""):
    plan = dict(title=TOPIC, abstract=[], body=[("Results", "", [("h", "Results"), ("p", text)])])
    d = dict(input=TOPIC, kind="caseStudy", notes=notes)
    return [f for f in independent_review.deterministic(plan, d, {}, analysis) if f["category"] == "rounding"]


@pytest.mark.parametrize("spec, text, expected", [
    (BLOOM, "Doubling the array reduces the false positive rate from 0.00819 to 0.00019.", "0.00020"),
    (BLOOM, "The larger array gives a false positive rate of 0.81% instead of 0.02%.", "0.82"),
    (WALL_COMPARED, "Doubling the insulation lowers the heat flux from 8.1 W/m² to 4.0 W/m².", "8.0"),
])
def test_misrounded_analysis_values_are_major_findings(spec, text, expected):
    found = review(text, analysis_chain.solve(spec))
    assert found and all(f["severity"] == "major" for f in found)
    assert any(f"rounds to {expected}" in f["message"] for f in found)
    assert all(f["section"] == "Results" for f in found)


@pytest.mark.parametrize("spec, text", [
    (BLOOM, "Doubling the array reduces the false positive rate from 0.00819 to 0.00020."),
    (BLOOM, "The rates are 0.0082 and 0.0002, or 0.82% and 0.020%."),
    (WALL_COMPARED, "Doubling the insulation lowers the heat flux from 8.0 W/m² to 4.0 W/m², a 0.50 saving."),
])
def test_correctly_rounded_values_pass(spec, text):
    assert review(text, analysis_chain.solve(spec)) == []


def test_published_values_are_not_judged_against_the_calculation():
    text = "A cited deployment measured a false positive rate of 0.0085."
    assert review(text, analysis_chain.solve(BLOOM))
    assert review(text, analysis_chain.solve(BLOOM), notes="The deployment measured 0.0085.") == []


def test_program_must_use_the_analysis_hash_count():
    analysis = analysis_chain.solve(BLOOM)
    issue = academic_plan.code_parameter_issue(THREE_HASH_CODE, analysis)
    assert "3 times" in issue and "k = 7" in issue
    assert academic_plan.code_parameter_issue(MATCHING_CODE, analysis) == ""
    named = MATCHING_CODE.replace("k = 7", "k = 3")
    assert "k = 3" in academic_plan.code_parameter_issue(named, analysis)
    with pytest.raises(ValueError, match="same configuration"):
        academic_plan.validate(
            planning_answer(BLOOM, {"language": "Python", "source": THREE_HASH_CODE}),
            SECTIONS, ENTRIES, TOPIC, ["software"],
        )
    plan = academic_plan.validate(
        planning_answer(BLOOM, {"language": "Python", "source": MATCHING_CODE}),
        SECTIONS, ENTRIES, TOPIC, ["software"],
    )
    assert plan["code"]["status"] == "executed"


def test_placeholder_analysis_labels_are_rejected():
    vague = copy.deepcopy(BLOOM)
    vague["steps"][0]["label"] = "Prob1"
    vague["inputs"]["m1"]["meaning"] = "size 1"
    with pytest.raises(ValueError, match="descriptive name"):
        academic_plan.validate(
            planning_answer(vague, {"language": "Python", "source": MATCHING_CODE}),
            SECTIONS, ENTRIES, TOPIC, ["software"],
        )


def test_unrelated_loops_are_not_parameter_conflicts():
    analysis = analysis_chain.solve(WALL_COMPARED)
    source = "def total(xs):\n return sum(xs)\nassert total([1 for _ in range(3)]) == 3"
    assert academic_plan.code_parameter_issue(source, analysis) == ""


def test_indexed_symbols_display_with_subscripts():
    analysis = analysis_chain.solve(BLOOM)
    shown = " ".join(analysis["paragraphs"] + [c for row in analysis["table"]["rows"] for c in row])
    assert "Index" not in shown
    assert "m₁ = 10000 bits" in shown and "m₂ = 20000 bits" in shown
    assert analysis["steps"][1]["value"] == pytest.approx(0.00019587, rel=1e-4)


def architecture_page(prose):
    return dict(
        pageId=2,
        sections=[dict(heading="Architecture", paragraphs=[prose])],
        caption="URL ingestion, hashing and bit-array storage for deduplication.",
        diagram=dict(
            type="architecture", title="Bloom Filter URL Deduplication",
            nodes=[
                dict(id="ingest", label="Ingestion Stream"), dict(id="hash", label="Hash Functions"),
                dict(id="bits", label="Bit-Array Buffer"), dict(id="store", label="Storage Logic"),
            ],
            edges=[
                dict(type="flow", **{"from": "ingest", "to": "hash"}),
                dict(type="data", **{"from": "hash", "to": "bits"}),
                dict(type="relation", **{"from": "bits", "to": "store"}),
                dict(type="feedback", **{"from": "store", "to": "ingest"}),
            ],
        ),
    )


def checked(page):
    spec = dict(diagramType="architecture", pageId=2, diagramSubject="Architecture")
    return asyncio.run(planner._checked_figure(page, spec, "caseStudy", 2, TOPIC, "", set()))


def test_unexplained_feedback_loop_is_removed():
    fig = checked(architecture_page(
        "Each URL is hashed by k functions and the matching bits are set in the array before storage."
    ))
    assert [e["type"] for e in fig[3]["edges"]] == ["flow", "data", "relation"]


def test_explained_feedback_loop_is_kept():
    fig = checked(architecture_page(
        "Storage results are fed back to the ingestion stream so that rejected URLs are re-queued."
    ))
    assert "feedback" in [e["type"] for e in fig[3]["edges"]]


def test_saved_code_with_conflicting_parameter_is_repaired():
    analysis = analysis_chain.solve(BLOOM)
    plan = dict(analysis=analysis, code=dict(source=THREE_HASH_CODE, language="Python"))
    assert academic_plan.code_issue(THREE_HASH_CODE, analysis)

    async def call(prompt, payload):
        assert "k = 7" in prompt
        return {"code": {"language": "Python", "source": MATCHING_CODE}}

    repaired = asyncio.run(academic_plan.repair_saved_code(
        copy.deepcopy(plan), dict(input=TOPIC), call, academic_plan.code_issue(THREE_HASH_CODE, analysis),
    ))
    assert repaired["code"]["source"] == MATCHING_CODE
