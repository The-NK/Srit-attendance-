import asyncio
from copy import deepcopy
from unittest.mock import AsyncMock

from portal.pdf_engine import analysis_chain, evidence, independent_review, planner


def analysis_plan():
    spec = {
        "type": "chain",
        "assumptions": "Constant velocity.",
        "inputs": {
            "v": {"value": 3, "unit": "m/s", "meaning": "velocity"},
            "t": {"value": 4, "unit": "s", "meaning": "time"},
        },
        "steps": [
            {"symbol": "d", "label": "distance", "expression": "v * t", "unit": "m"},
            {"symbol": "D", "label": "return distance", "expression": "2 * d", "unit": "m"},
        ],
    }
    analysis = analysis_chain.solve(spec)
    blocks = [
        ("h", "Analysis"),
        ("p", "The motion is uniform throughout the interval. This assumption simplifies the calculation considerably."),
        *[("p", text) for text in analysis["paragraphs"]],
    ]
    plan = dict(
        title="Uniform motion", abstract=[], body=[("Analysis", "", blocks)],
        bodyStart=2, academicPlan=dict(analysis=analysis),
    )
    return plan, analysis


def test_overflow_repair_shortens_only_surrounding_prose(monkeypatch):
    plan, analysis = analysis_plan()
    before = deepcopy(plan)
    call = AsyncMock(return_value={"paragraphs": ["The motion is uniform throughout the interval."]})
    monkeypatch.setattr(planner, "_cached_call", call)
    token = evidence.active.set(None)
    try:
        assert asyncio.run(planner.repair_length_async(
            "caseStudy", plan, "Content on page 2 is too long. Shorten it and regenerate.",
            allow_sentence_fallback=True,
        ))
    finally:
        evidence.active.reset(token)
    assert call.await_args.args[1]["paragraphs"] == [before["body"][0][2][1][1]]
    assert [b[1] for b in plan["body"][0][2][2:]] == analysis["paragraphs"]
    assert plan["body"][0][2][1][1] == "The motion is uniform throughout the interval."


def test_sentence_fallback_preserves_verified_analysis(monkeypatch):
    plan, analysis = analysis_plan()
    monkeypatch.setattr(planner, "_cached_call", AsyncMock(return_value={}))
    token = evidence.active.set(None)
    try:
        assert asyncio.run(planner.repair_length_async(
            "caseStudy", plan, "Content on page 2 is too long. Shorten it and regenerate.",
            allow_sentence_fallback=True,
        ))
    finally:
        evidence.active.reset(token)
    assert [b[1] for b in plan["body"][0][2][2:]] == analysis["paragraphs"]


def test_proposed_controls_cannot_guarantee_attribution():
    text = (
        "This structured architecture ensures that observed patterns reflect true atmospheric loading. "
        "Matched controls may reduce the influence of environmental differences."
    )
    plan = dict(title="Proposed study", abstract=[], body=[
        ("Methods", "", [("p", text)]),
        ("Conclusion", "", [("p", "The proposed study would compare the selected sites.")]),
    ])
    d = dict(input="Proposed study", kind="caseStudy", notes="No field measurements have been collected.")
    found = independent_review.deterministic(plan, d, {}, None)
    assert any(f["category"] == "unsupported control claim" and f["severity"] == "major" for f in found)
    plan["body"][0][2][0] = ("p", "Matched controls may reduce the influence of environmental differences.")
    found = independent_review.deterministic(plan, d, {}, None)
    assert not any(f["category"] == "unsupported control claim" for f in found)


def test_grouped_review_citations_check_each_source():
    text = "The first study describes sampling, and the second describes laboratory preparation [1, 2]."
    section = dict(id="s1.0", page=2, section="Methods", chapter="Methods", blocks={"1.0": text})
    sources = {
        "1": dict(passage="The study describes stratified sampling of field sites.", metadataStatus="verified"),
        "2": dict(passage="Samples were prepared in a laboratory before analysis.", metadataStatus="verified"),
    }
    answer = {"reviews": {"s1.0": {
        "verdict": "pass", "assessment": "The section describes sampling and preparation.",
        "claims": [dict(
            block="1.0", claim=text, basis="published", citation="1, 2",
            quote="The study describes stratified sampling of field sites. [1] "
                  "Samples were prepared in a laboratory before analysis. [2]",
        )],
        "findings": [],
    }}}
    accepted, errors = independent_review._validate_reviews(answer, {"s1.0": section}, sources, {}, None)
    assert not errors
    assert accepted["s1.0"]["verdict"] == "pass"
    assert [c["citation"] for c in accepted["s1.0"]["claims"]] == ["1", "2"]
    sources["2"]["passage"] = "The laboratory published an unrelated historical account."
    accepted, errors = independent_review._validate_reviews(answer, {"s1.0": section}, sources, {}, None)
    assert not errors
    assert accepted["s1.0"]["verdict"] == "fail"


def test_repeated_calculations_and_unanswered_benefits_are_flagged():
    plan, analysis = analysis_plan()
    plan["body"][0][2].append(("table", analysis["table"]["rows"], "", analysis["table"]["title"]))
    plan["body"].append(("Discussion", "", [
        ("h", "7.1 Results"),
        ("p", "The outward distance is d = v × t = 3 × 4 = 12 m. The return distance is D = 2 × d = 2 × 12 = 24 m."),
        ("h", "7.2 Benefits"),
        ("p", "The calculated return distance is 24 m under the stated assumptions."),
    ]))
    plan["body"].append(("Conclusion", "", [("p", "Uniform motion gives a proportional distance over time.")]))
    d = dict(input="Uniform motion", kind="caseStudy", notes="")
    found = independent_review.deterministic(plan, d, {}, analysis)
    assert any(f["category"] == "repeated calculation" and f["section"] == "7.1 Results" for f in found)
    assert any(f["category"] == "missing analysis" and f["section"] == "7.2 Benefits" for f in found)
    assert not any(f["section"] == "Analysis" and f["category"] == "repeated calculation" for f in found)

    plan["body"][1][2][1] = ("p", "The return journey covers twice the outward distance because both journeys share the same duration.")
    plan["body"][1][2][3] = ("p", "Separating the journeys helps identify which assumption controls the total distance.")
    found = independent_review.deterministic(plan, d, {}, analysis)
    assert not any(f["category"] == "repeated calculation" for f in found)
    assert not any(f["section"] == "7.2 Benefits" for f in found)