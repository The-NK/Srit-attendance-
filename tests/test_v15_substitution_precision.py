"""An intermediate value printed with extra precision keeps that precision in every later substitution."""

import re

from portal.pdf_engine.analysis_chain import solve

INTAKE = {
    "type": "chain",
    "assumptions": "Uniform flow through a circular intake",
    "inputs": {
        "d": {"value": 9, "unit": "m", "meaning": "Intake diameter"},
        "v": {"value": 3.3, "unit": "m/s", "meaning": "Flow speed"},
        "rho": {"value": 1000, "unit": "kg/m^3", "meaning": "Fluid density"},
        "c": {"value": 0.6, "unit": "1", "meaning": "Load coefficient"},
    },
    "steps": [
        {"symbol": "A", "label": "Intake area", "expression": "3.14159 * (d / 2.0)^2", "unit": "m^2"},
        {"symbol": "P", "label": "Flow power", "expression": "0.5 * rho * A * v^3", "unit": "W"},
        {"symbol": "T", "label": "Intake load", "expression": "0.5 * rho * A * v^2 * c", "unit": "N"},
    ],
}


def _printed_area(substitution):
    # The area is the only factor printed with a decimal part larger than ten.
    return [x for x in re.findall(r"\d+\.\d+", substitution) if float(x) > 10]


def test_reused_intermediate_value_is_printed_identically():
    result = solve(INTAKE)
    steps = {step["symbol"]: step for step in result["steps"]}
    shown = _printed_area(steps["P"]["substitution"]) + _printed_area(steps["T"]["substitution"])
    assert len(shown) == 2
    assert shown[0] == shown[1]
    text = result["paragraphs"][1]
    assert text.count(shown[0]) == 2


def test_printed_substitutions_still_reproduce_their_results():
    result = solve(INTAKE)
    from portal.pdf_engine.quality_gate import check_inline_arithmetic

    assert check_inline_arithmetic(result["paragraphs"][1]) == []
