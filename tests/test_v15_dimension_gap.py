"""Incompatible-unit errors name the single missing or extra physical factor when there is one."""

import pytest

from portal.pdf_engine import analysis_chain


def chain(inputs, expression, unit):
    return {
        "type": "chain",
        "assumptions": "Illustrative values.",
        "inputs": inputs,
        "steps": [{"symbol": "Y", "label": "result", "expression": expression, "unit": unit}],
    }


def test_energy_declared_as_voltage_names_the_charge_factor():
    spec = chain({"W": {"value": 0.8, "unit": "eV", "meaning": "energy"}}, "W", "V")
    with pytest.raises(ValueError, match="extra factor of electric charge: divide by an input quantity in C"):
        analysis_chain.solve(spec)


def test_rate_declared_as_amount_names_the_missing_time_factor():
    spec = chain({"Q": {"value": 2, "unit": "m^3/s", "meaning": "flow"}}, "Q", "m^3")
    with pytest.raises(ValueError, match="lacks a factor of time: multiply by an input quantity in s"):
        analysis_chain.solve(spec)


def test_unrelated_dimensions_get_no_factor_hint():
    spec = chain({"T": {"value": 300, "unit": "K", "meaning": "temperature"}}, "T", "kg/m^2")
    with pytest.raises(ValueError) as error:
        analysis_chain.solve(spec)
    message = str(error.value)
    assert "Incompatible units for Y" in message and "factor of" not in message
