"""A resumed plan is reassembled when its saved analysis text no longer matches the current solver."""

import copy

from portal.pdf_engine.academic_plan import stale_analysis_issue
from portal.pdf_engine.analysis_chain import solve

SPEC = {
    "type": "chain",
    "assumptions": "Steady flow through a rectangular channel",
    "inputs": {
        "b": {"value": 2.4, "unit": "m", "meaning": "Channel width"},
        "y": {"value": 0.8, "unit": "m", "meaning": "Flow depth"},
        "v": {"value": 1.3, "unit": "m/s", "meaning": "Mean velocity"},
    },
    "steps": [
        {"symbol": "A", "label": "Flow area", "expression": "b * y", "unit": "m^2"},
        {"symbol": "Q", "label": "Discharge", "expression": "A * v", "unit": "m^3/s"},
    ],
}


def test_current_analysis_is_kept():
    plan = {"analysis": solve(copy.deepcopy(SPEC))}
    assert stale_analysis_issue(plan, {"analysisSpec": SPEC}) == ""


def test_analysis_written_by_an_older_solver_is_stale():
    plan = {"analysis": solve(copy.deepcopy(SPEC))}
    plan["analysis"]["paragraphs"][1] = plan["analysis"]["paragraphs"][1].replace("1.92", "1.9200")
    assert "differs" in stale_analysis_issue(plan, {"analysisSpec": SPEC})


def test_missing_saved_analysis_is_stale_when_a_spec_exists():
    assert stale_analysis_issue({}, {"analysisSpec": SPEC})


def test_plans_without_an_analysis_specification_are_unaffected():
    assert stale_analysis_issue({"analysis": None}, {}) == ""
    assert stale_analysis_issue({}, None) == ""


def test_unsolvable_specification_is_stale():
    broken = copy.deepcopy(SPEC)
    broken["steps"][1]["expression"] = "A * missing"
    assert "no longer solves" in stale_analysis_issue({"analysis": {}}, {"analysisSpec": broken})
