"""Defects found by the scheduled 9-page live run."""

import asyncio

import pytest

from portal.pdf_engine import analysis_chain, evidence, independent_review as review, semantic_v9
from portal.pdf_engine.content_recovery import ensure_figure_references
from portal.pdf_engine.performance_recovery import recover_generated_performance
from tests.test_v15_review_integrity import W, claim, plain_plan, row, scripted

SPEC = {
    "type": "chain",
    "assumptions": "Illustrative steady-state average response time with a relative 10% hit-rate improvement.",
    "inputs": {
        "tHit": {"value": 0.002, "unit": "s", "meaning": "illustrative cache hit response time"},
        "tMiss": {"value": 0.05, "unit": "s", "meaning": "illustrative backend miss response time"},
        "hBase": {"value": 0.65, "unit": "1", "meaning": "illustrative baseline hit rate"},
    },
    "steps": [
        {"symbol": "tAvg", "label": "Baseline average latency",
         "expression": "hBase * tHit + (1 - hBase) * tMiss", "unit": "s"},
        {"symbol": "tTwo", "label": "Latency of two lookups", "expression": "2 * tAvg", "unit": "s"},
    ],
}
ANALYSIS = analysis_chain.solve(SPEC)
INTRO, STEPS = ANALYSIS["paragraphs"][:2]


def report(*texts):
    return dict(abstract=[], body=[("Method", "", [("p", t) for t in texts])], refs=[])


@pytest.fixture
def contract():
    token = evidence.active.set({"analysisSpec": SPEC})
    yield
    evidence.active.reset(token)


def test_recomputed_assumptions_survive_performance_recovery(contract):
    plan = report(INTRO, STEPS)
    assert not semantic_v9.performance_claim_issues(plan)
    assert not recover_generated_performance(plan, "")
    assert [b[1] for b in plan["body"][0][2]] == [INTRO, STEPS]


def test_other_claims_beside_the_analysis_are_still_withdrawn(contract):
    plan = report(INTRO, "The query latency was 0.7 s.")
    assert recover_generated_performance(plan, "")
    first, second = (b[1] for b in plan["body"][0][2])
    assert first == INTRO and "0.7" not in second


@pytest.mark.parametrize("text", [
    INTRO.replace("0.002", "0.003"),
    INTRO.replace("Illustrative assumptions only. ", ""),
    INTRO + " The query latency was 0.7 s.",
])
def test_only_the_complete_exact_paragraph_qualifies(contract, text):
    assert semantic_v9.performance_claim_issues(report(text))


def test_client_supplied_analysis_is_not_proof():
    plan = report(INTRO)
    plan["academicPlan"] = {"analysis": ANALYSIS}
    token = evidence.active.set(None)
    try:
        assert semantic_v9.performance_claim_issues(plan)
    finally:
        evidence.active.reset(token)


def test_measurement_wording_inside_assumptions_is_still_checked():
    spec = dict(SPEC, assumptions="The measured response time was 0.4 s.")
    intro = analysis_chain.solve(spec)["paragraphs"][0]
    token = evidence.active.set({"analysisSpec": spec})
    try:
        assert semantic_v9.performance_claim_issues(report(intro))
    finally:
        evidence.active.reset(token)


def test_figure_reference_never_alters_verified_analysis(contract):
    plan = report(STEPS)
    plan["body"][0][2].append(("fig", "flow", "Lookup flow.", ["A", "B"]))
    assert ensure_figure_references(plan)
    blocks = plan["body"][0][2]
    assert blocks[0][1] == STEPS and "Figure 1" in blocks[1][1] and blocks[2][0] == "fig"


def test_missing_assumptions_are_located_at_the_surviving_analysis():
    plan = dict(title="Caching", abstract=[], body=[
        ("Introduction", "", [("p", "Caches keep recently used responses close to the application.")]),
        ("Method", "", [("p", STEPS)]),
    ])
    found = review.deterministic(plan, dict(input="Caching", kind="caseStudy", notes=""), {}, ANALYSIS)
    assert [f["section"] for f in found if "multi-step analysis" in f["message"]] == ["Method"]


def test_reviewer_sees_every_numbered_figure_across_batches():
    plan = plain_plan()
    plan["body"][0][2].append(["fig", "flow", "Heat path through the wall.", ["Inside", "Outside"]])
    plan["body"].append(["Roofs", "", [["h", "Roofs"], ["p", "Figure 2 shows the roof layers."],
                                       ["fig", "flow", "Roof layers.", ["Tile", "Beam"]]]])
    call, calls = scripted(lambda s: row(claim("2.1#1")))
    asyncio.run(review.review_sections(plan, W, call, selected=["s2.0"]))
    prompt, payload = calls[0]
    assert "figureIndex" in prompt
    assert payload["figureIndex"] == {
        "Figure 1": dict(block="1.3", caption="Heat path through the wall."),
        "Figure 2": dict(block="2.2", caption="Roof layers."),
    }
