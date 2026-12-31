"""Compound units written in engineering notation keep every factor after one solidus in the denominator."""

import pytest

from portal.pdf_engine import analysis_chain
from portal.pdf_engine.subject_review import registry


def dims(label):
    return analysis_chain._unit(label)[0].dimensionality


@pytest.mark.parametrize("label", ["W/mK", "W/m·K", "W/m*K", "W/(m*K)", "W/(m K)", "W / (m · K)"])
def test_conductivity_notations_agree(label):
    assert dims(label) == registry().parse_units("W/m/K").dimensionality


@pytest.mark.parametrize("label", ["W/m^2K", "W/m²K", "W/m²·K", "W/m2K", "W/(m^2*K)", "W/m^2 K"])
def test_film_coefficient_notations_agree(label):
    assert dims(label) == registry().parse_units("W/m^2/K").dimensionality


@pytest.mark.parametrize("label", ["J/kg·K", "J/kg*K", "J/(kg*K)"])
def test_specific_heat_notations_agree(label):
    assert dims(label) == registry().parse_units("J/kg/K").dimensionality


def test_unknown_juxtaposed_units_are_rejected_instead_of_guessed():
    with pytest.raises(ValueError):
        analysis_chain._unit("J/kgK")


@pytest.mark.parametrize("label", ["m^2K/W", "m²·K/W", "m2K/W"])
def test_numerator_products_stay_in_numerator(label):
    assert dims(label) == registry().parse_units("m^2*K/W").dimensionality


def test_simple_and_standalone_units_are_unchanged():
    assert analysis_chain._unit("kg*m/s^2")[1] == "kg*m/s^2"
    assert dims("mK") == registry().parse_units("K").dimensionality
    assert analysis_chain._unit("m/s2")[1] == "m/s^2"


def test_compound_units_display_conventionally():
    assert analysis_chain.display_unit(analysis_chain._unit("W/m²·K")[1]) == "W/(m²·K)"
    assert analysis_chain.display_unit(analysis_chain._unit("m^2K/W")[1]) == "m²·K/W"
    assert analysis_chain.display_unit(analysis_chain._unit("W/m^2")[1]) == "W/m²"


def test_chain_with_engineering_units_verifies():
    spec = {
        "type": "chain",
        "assumptions": "Illustrative copper rod in steady one-dimensional conduction.",
        "inputs": {
            "k": {"value": 400, "unit": "W/mK", "meaning": "copper thermal conductivity"},
            "A": {"value": 0.0004, "unit": "m^2", "meaning": "rod cross-sectional area"},
            "L": {"value": 0.5, "unit": "m", "meaning": "rod length"},
            "dT": {"value": 60, "unit": "K", "meaning": "temperature difference along the rod"},
            "c": {"value": 385, "unit": "J/kg·K", "meaning": "copper specific heat"},
            "mass": {"value": 2, "unit": "kg", "meaning": "copper block mass"},
        },
        "steps": [
            {"symbol": "Rc", "label": "rod conduction resistance", "expression": "L / (k * A)", "unit": "K/W"},
            {"symbol": "q", "label": "heat flow along the rod", "expression": "dT / Rc", "unit": "W"},
            {"symbol": "E", "label": "energy to warm the block by the same difference",
             "expression": "mass * c * dT", "unit": "J"},
            {"symbol": "t", "label": "time for the rod to deliver that energy", "expression": "E / q", "unit": "s"},
        ],
    }
    result = analysis_chain.solve(spec)
    values = {s["symbol"]: s["value"] for s in result["steps"]}
    assert values["Rc"] == pytest.approx(3.125)
    assert values["q"] == pytest.approx(19.2)
    assert values["E"] == pytest.approx(46200)
    assert values["t"] == pytest.approx(2406.25)
