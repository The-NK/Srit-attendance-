"""Quantitative topics keep their required analysis, including requested comparisons."""

import copy

import pytest

from portal.pdf_engine import academic_plan, analysis_chain, independent_review
from tests.test_v15_academic import ENTRIES, SECTIONS, planning_answer
from tests.test_v15_protected_layout import analysis_plan

WALL = {
    "type": "chain",
    "assumptions": "Steady one-dimensional conduction through a plane wall.",
    "inputs": {
        "L": {"value": 0.1, "unit": "m", "meaning": "insulation thickness"},
        "k": {"value": 0.04, "unit": "W/(m*K)", "meaning": "insulation conductivity"},
        "dT": {"value": 20, "unit": "K", "meaning": "temperature difference"},
    },
    "steps": [
        {"symbol": "R", "label": "Thermal resistance", "expression": "L / k", "unit": "m^2*K/W"},
        {"symbol": "q", "label": "Heat flux", "expression": "dT / R", "unit": "W/m^2"},
    ],
}
WALL_COMPARED = copy.deepcopy(WALL)
WALL_COMPARED["steps"] += [
    {"symbol": "R2", "label": "Resistance at doubled thickness", "expression": "2 * L / k", "unit": "m^2*K/W"},
    {"symbol": "q2", "label": "Heat flux at doubled thickness", "expression": "dT / R2", "unit": "W/m^2"},
    {"symbol": "s", "label": "Heat flux saving", "expression": "(q - q2) / q", "unit": "1"},
]
TOPIC = "Heat Transfer through Composite Walls and the Effect of Insulation Thickness"


def validate(topic, analysis, notes=""):
    return academic_plan.validate(
        planning_answer(analysis=analysis), SECTIONS, ENTRIES, topic, ["quantitative"], notes,
    )


def test_effect_topic_requires_a_comparison_step():
    with pytest.raises(ValueError, match="changed value"):
        validate(TOPIC, WALL)
    plan = validate(TOPIC, WALL_COMPARED)
    assert analysis_chain.has_comparison(plan["analysis"])
    assert plan["analysis"]["steps"][-1]["value"] == pytest.approx(0.5)


def test_plain_quantitative_topic_does_not_force_comparison():
    assert validate("Steady conduction through a plane wall", WALL)["analysis"]


def test_supplied_notes_do_not_remove_required_analysis():
    with pytest.raises(ValueError, match="multi-step analysis"):
        validate("Steady conduction through a plane wall", None, notes="Use a 0.1 m layer of mineral wool.")


def test_proof_topic_and_qualitative_topic_are_not_forced_to_calculate():
    assert validate("Proof of the Pythagorean theorem", None)["analysis"] is None
    plan = academic_plan.validate(
        planning_answer(), SECTIONS, ENTRIES, "The effect of printing on literacy", ["interpretive"],
    )
    assert plan["analysis"] is None


@pytest.mark.parametrize("steps, expected", [
    ([("P", "Power", "a * b", "W"), ("E", "Energy", "P * t", "J")], False),
    ([("R", "Resistance", "L / k", "1"), ("q", "Flux", "T / R", "1")], False),
    ([("A", "Case A", "x * y", "1"), ("B", "Case B", "x * z", "1")], True),
    ([("A", "Cost", "x * y", "1"), ("B", "Cost", "x * z", "1"), ("r", "Ratio", "A / B", "1")], True),
    ([("A", "Baseline loss", "x * y", "1")], True),
])
def test_comparison_detection(steps, expected):
    result = dict(type="chain", checks=[], steps=[
        dict(symbol=s, label=label, expression=e, unit=u) for s, label, e, u in steps
    ])
    assert analysis_chain.has_comparison(result) is expected


def test_saved_plan_without_requested_comparison_is_stale():
    stale = dict(analysis=analysis_chain.solve(WALL))
    assert academic_plan.saved_plan_issue(stale, TOPIC, ["quantitative"])
    current = dict(analysis=analysis_chain.solve(WALL_COMPARED))
    assert academic_plan.saved_plan_issue(current, TOPIC, ["quantitative"]) == ""
    assert academic_plan.saved_plan_issue(dict(analysis=None), TOPIC, ["quantitative"])
    assert academic_plan.saved_plan_issue(dict(analysis=None), "Salt March", ["interpretive"]) == ""


def test_unsupported_sensitivity_claim_is_a_major_finding():
    plan, analysis = analysis_plan()
    plan["body"].append(("Conclusion", "", [("p", (
        "Sensitivity analysis indicates that increasing insulation thickness provides diminishing "
        "returns for heat loss reduction."
    ))]))
    found = independent_review.deterministic(
        plan, dict(input="Uniform motion", kind="caseStudy", notes=""), {}, analysis,
    )
    assert any(f["category"] == "unsupported calculation" and f["severity"] == "major" for f in found)
    compared = analysis_chain.solve(WALL_COMPARED)
    found = independent_review.deterministic(
        plan, dict(input="Uniform motion", kind="caseStudy", notes=""), {}, compared,
    )
    assert not any("sensitivity or comparative" in f["message"] for f in found)


@pytest.mark.parametrize("message", [
    "The text asserts sensitivity analysis results without presenting the data or graphs.",
    "No supporting data are presented for this result.",
])
def test_reviewer_missing_evidence_messages_are_blocking(message):
    assert independent_review._UNSUPPORTED_REVIEW.search(message)
