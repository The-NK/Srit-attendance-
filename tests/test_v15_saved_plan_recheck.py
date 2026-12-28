"""Inverse trigonometry in analyses, and saved plans re-checked against the current solver on resume."""

import math

import pytest

from portal.pdf_engine import academic_plan, analysis_chain


def correction(expression, unit="kVAr", old=0.75):
    return {
        "type": "chain",
        "assumptions": "Balanced sinusoidal load with constant real power.",
        "inputs": {
            "P": {"value": 50, "unit": "kW", "meaning": "real power"},
            "pfOld": {"value": old, "unit": "1", "meaning": "initial power factor"},
            "pfNew": {"value": 0.95, "unit": "1", "meaning": "target power factor"},
        },
        "steps": [
            {"symbol": "phi1", "label": "initial phase angle", "expression": "acos(pfOld)", "unit": "rad"},
            {"symbol": "phi2", "label": "target phase angle", "expression": "acos(pfNew)", "unit": "deg"},
            {"symbol": "Qc", "label": "compensating reactive power", "expression": expression, "unit": unit},
        ],
    }


def test_inverse_cosine_feeds_tangent_in_radians_or_degrees():
    steps = analysis_chain.solve(correction("P * (tan(phi1) - tan(phi2))"))["steps"]
    expected = 50 * (math.tan(math.acos(0.75)) - math.tan(math.acos(0.95)))
    assert steps[0]["value"] == pytest.approx(math.acos(0.75), rel=1e-3)
    assert steps[1]["value"] == pytest.approx(math.degrees(math.acos(0.95)), rel=1e-3)
    assert steps[2]["value"] == pytest.approx(expected, rel=1e-3)
    assert "tan(18.195°)" in steps[2]["substitution"]


def test_inverse_sine_and_tangent_are_supported():
    spec = correction("P * tan(atan(pfOld) + asin(0))")
    expected = 50 * 0.75
    assert analysis_chain.solve(spec)["steps"][-1]["value"] == pytest.approx(expected, rel=1e-3)


def test_inverse_cosine_outside_its_domain_is_explained():
    with pytest.raises(ValueError, match="acos needs a dimensionless value between -1 and 1"):
        analysis_chain.solve(correction("P * tan(phi1)", old=1.2))


def test_unsupported_function_message_lists_inverse_trigonometry():
    with pytest.raises(ValueError, match="asin, acos, atan"):
        analysis_chain.solve(correction("P * sinh(phi1)"))


def annual_load(expression):
    return {
        "type": "chain",
        "assumptions": "Steady discharge.",
        "inputs": {"Ls": {"value": 3, "unit": "kg/s", "meaning": "mass load"}},
        "steps": [{"symbol": "La", "label": "annual load", "expression": expression, "unit": "t/a"}],
    }


def test_double_conversion_message_names_the_largest_bare_factor():
    with pytest.raises(ValueError, match="bare number 31536000"):
        analysis_chain.solve(annual_load("Ls * 31536000 / 1000"))


def saved_plan(spec):
    return {"analysisSpec": spec, "analysis": {"type": "chain", "steps": [{"symbol": "La"}, {"symbol": "Lm"}]}}


def test_saved_plan_whose_analysis_no_longer_solves_is_rebuilt():
    issue = academic_plan.saved_plan_issue(saved_plan(annual_load("Ls * 31536000 / 1000")), "Annual load", [])
    assert issue.startswith("The saved analysis no longer passes the current checks")
    assert "applied twice" in issue


def test_saved_plan_whose_analysis_still_solves_is_kept():
    assert academic_plan.saved_plan_issue(saved_plan(annual_load("Ls")), "Annual load", []) == ""
