"""Electrical analyses accept reactive power, Ω and µ prefixes, and keep dimensional checks."""

import math

import pytest

from portal.pdf_engine import analysis_chain


def motor_spec(q_unit="kVAR"):
    return {
        "type": "chain",
        "assumptions": "Balanced three-phase induction motor load at rated voltage.",
        "inputs": {
            "P": {"value": 45, "unit": "kW", "meaning": "real power"},
            "Q": {"value": 30, "unit": q_unit, "meaning": "reactive power"},
        },
        "steps": [
            {"symbol": "S", "label": "apparent power", "expression": "sqrt(P^2 + Q^2)", "unit": "kVA"},
            {"symbol": "pf", "label": "power factor", "expression": "P / S", "unit": "1"},
        ],
        "checks": [{"label": "Power factor below one", "left": "pf", "right": "1", "relation": "<"}],
    }


@pytest.mark.parametrize("q_unit", ["kVAR", "kVAr", "kvar"])
def test_reactive_power_units_solve_and_print_as_written(q_unit):
    result = analysis_chain.solve(motor_spec(q_unit))
    apparent, pf = result["steps"]
    assert apparent["value"] == pytest.approx(math.hypot(45, 30))
    assert pf["value"] == pytest.approx(45 / math.hypot(45, 30))
    assert f"30 {q_unit}" in result["paragraphs"][0]


def test_reactive_power_still_fails_against_an_incompatible_unit():
    spec = motor_spec()
    spec["steps"][0]["unit"] = "A"
    with pytest.raises(ValueError, match="Incompatible units"):
        analysis_chain.solve(spec)


def test_ohm_and_micro_symbols_are_read_and_kept():
    spec = {
        "type": "chain",
        "assumptions": "Ideal series LC tank with a damping resistor.",
        "inputs": {
            "L": {"value": 2.2, "unit": "mH", "meaning": "inductance"},
            "C": {"value": 4.7, "unit": "µF", "meaning": "capacitance"},
            "R": {"value": 1.5, "unit": "kΩ", "meaning": "resistance"},
        },
        "steps": [
            {"symbol": "f", "label": "resonant frequency", "expression": "1 / (2 * pi * sqrt(L * C))", "unit": "Hz"},
            {"symbol": "tau", "label": "RC time constant", "expression": "R * C", "unit": "ms"},
        ],
    }
    result = analysis_chain.solve(spec)
    frequency, tau = result["steps"]
    assert frequency["value"] == pytest.approx(1 / (2 * math.pi * math.sqrt(2.2e-3 * 4.7e-6)))
    assert tau["value"] == pytest.approx(1.5e3 * 4.7e-6 * 1e3)
    assert "4.7 µF" in result["paragraphs"][0] and "1.5 kΩ" in result["paragraphs"][0]
