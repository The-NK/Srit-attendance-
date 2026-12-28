"""Analysis errors name the offending symbol or dimension so the analysis repair can correct it."""

import pytest

from portal.pdf_engine import analysis_chain


def yield_spec(symbol="nRate"):
    return {
        "type": "chain",
        "assumptions": "Illustrative wheat plot with a linear nitrogen response.",
        "inputs": {
            symbol: {"value": 120, "unit": "kg/ha", "meaning": "nitrogen application rate"},
            "kResp": {"value": 0.02, "unit": "ha/kg", "meaning": "yield response per kg/ha of nitrogen"},
        },
        "steps": [{"symbol": "gain", "label": "relative yield gain", "expression": f"{symbol} * kResp", "unit": "1"}],
    }


@pytest.mark.parametrize("symbol", ["nitrogenApplied", "2ndRate", "Nα"])
def test_invalid_input_symbol_is_named_with_the_rule(symbol):
    with pytest.raises(ValueError) as error:
        analysis_chain.solve(yield_spec(symbol))
    message = str(error.value)
    assert f"'{symbol}'" in message and "at most nine letters or digits" in message


def test_repeated_step_symbol_is_named():
    spec = yield_spec()
    spec["steps"].append(dict(spec["steps"][0]))
    with pytest.raises(ValueError, match="'gain' is already used"):
        analysis_chain.solve(spec)


def transition_spec(unit):
    return {
        "type": "chain",
        "assumptions": "Hydrogen-like transition energy from a photon wavelength.",
        "inputs": {
            "lam": {"value": 656.3e-9, "unit": "m", "meaning": "emitted wavelength"},
            "h": {"value": 6.62607015e-34, "unit": "J*s", "meaning": "Planck constant"},
            "c": {"value": 299792458, "unit": "m/s", "meaning": "speed of light"},
            "q": {"value": 1.602176634e-19, "unit": "C", "meaning": "elementary charge"},
        },
        "steps": [
            {"symbol": "EJ", "label": "photon energy", "expression": "h * c / lam", "unit": "J"},
            {"symbol": "Eout", "label": "photon energy", "expression": "EJ / q" if unit == "eV-from-volts" else "EJ", "unit": "eV"},
        ],
    }


def test_energy_in_joules_may_be_declared_in_electronvolts():
    result = analysis_chain.solve(transition_spec("eV"))
    assert result["steps"][-1]["value"] == pytest.approx(1.889, abs=0.001)


def test_energy_divided_by_the_elementary_charge_may_be_declared_in_electronvolts():
    result = analysis_chain.solve(transition_spec("eV-from-volts"))
    assert result["steps"][-1]["value"] == pytest.approx(1.889, abs=0.001)


def test_volts_declared_as_electronvolts_reports_the_produced_dimension():
    spec = transition_spec("eV-from-volts")
    spec["inputs"]["q"]["value"] = 2 * 1.602176634e-19
    with pytest.raises(ValueError) as error:
        analysis_chain.solve(spec)
    message = str(error.value)
    assert "Incompatible units for Eout" in message and "joule / coulomb" in message
    assert "convert automatically" in message
