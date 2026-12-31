"""A bare conversion factor combined with a converting declared unit must not be applied twice."""

import pytest

from portal.pdf_engine import analysis_chain


def solar(expression):
    return {
        "type": "chain",
        "assumptions": "Constant panel output over the interval.",
        "inputs": {
            "P": {"value": 3.2, "unit": "kW", "meaning": "panel output"},
            "t": {"value": 7200, "unit": "s", "meaning": "operating interval"},
        },
        "steps": [{"symbol": "E", "label": "energy delivered", "expression": expression, "unit": "kWh"}],
    }


def test_manual_hour_factor_with_kwh_unit_is_rejected():
    with pytest.raises(ValueError) as error:
        analysis_chain.solve(solar("P * t / 3600"))
    message = str(error.value)
    assert "bare number 3600" in message and "applied twice" in message


def test_declared_unit_alone_converts_correctly():
    assert analysis_chain.solve(solar("P * t"))["steps"][0]["value"] == pytest.approx(6.4)


def nitrogen(inputs, expression):
    return {
        "type": "chain",
        "assumptions": "Steady effluent concentration and discharge.",
        "inputs": dict({
            "C": {"value": 0.02, "unit": "kg/m^3", "meaning": "total nitrogen concentration"},
            "Q": {"value": 0.5, "unit": "m^3/s", "meaning": "effluent discharge"},
        }, **inputs),
        "steps": [
            {"symbol": "Ls", "label": "nitrogen load", "expression": "C * Q", "unit": "kg/s"},
            {"symbol": "La", "label": "annual nitrogen load", "expression": expression, "unit": "t/a"},
        ],
    }


def test_bare_seconds_per_year_with_annual_unit_is_rejected():
    with pytest.raises(ValueError, match="applied twice"):
        analysis_chain.solve(nitrogen({}, "Ls * 31536000 / 1000"))


def test_conversion_factors_given_as_inputs_with_units_are_accepted():
    inputs = {
        "secYear": {"value": 31536000, "unit": "s/a", "meaning": "seconds in a 365-day year"},
        "kgPerT": {"value": 1000, "unit": "kg/t", "meaning": "kilograms per tonne"},
    }
    result = analysis_chain.solve(nitrogen(inputs, "Ls * secYear / kgPerT"))
    assert result["steps"][-1]["value"] == pytest.approx(315.36)


def test_bare_factor_without_a_converting_unit_is_not_flagged():
    spec = nitrogen({}, "Ls * 31536000 / 1000")
    spec["steps"][-1]["unit"] = "kg/s"
    assert analysis_chain.solve(spec)["steps"][-1]["value"] == pytest.approx(315.36)
