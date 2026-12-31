import pytest

from portal.pdf_engine import analysis_chain


def photon_spec(symbol="lambda", **extra_inputs):
    inputs = {
        "h": {"value": 6.62607015e-34, "unit": "J*s", "meaning": "Planck constant"},
        "c": {"value": 299792458, "unit": "m/s", "meaning": "speed of light"},
        symbol: {"value": 4e-07, "unit": "m", "meaning": "incident wavelength"},
        **extra_inputs,
    }
    return {
        "type": "chain",
        "assumptions": "Photoelectric emission from a clean metal surface.",
        "inputs": inputs,
        "steps": [{"symbol": "E", "label": "photon energy", "expression": f"h * c / {symbol}", "unit": "eV"}],
        "checks": [{"label": "positive energy", "left": "E", "right": "0", "relation": ">"}],
    }


def test_python_keyword_symbols_are_renamed_consistently():
    result = analysis_chain.solve(photon_spec("lambda"))
    assert result["steps"][0]["value"] == pytest.approx(3.0996, abs=1e-4)
    assert result["steps"][0]["expression"] == "h * c / lambdaVal"
    assert any(row["symbol"] == "lambdaVal" for row in result["inputs"])


def test_reserved_symbol_collision_is_reported():
    spec = photon_spec("lambda", lambdaVal={"value": 1, "unit": "1", "meaning": "spare"})
    with pytest.raises(ValueError, match="reserved"):
        analysis_chain.solve(spec)


def test_large_physical_constants_are_accepted_as_inputs():
    spec = photon_spec("lam", NA={"value": 6.02214076e23, "unit": "1/mol", "meaning": "Avogadro constant"})
    spec["steps"].append({"symbol": "Emol", "label": "energy per mole", "expression": "E * NA", "unit": "kJ/mol"})
    result = analysis_chain.solve(spec)
    assert result["steps"][-1]["value"] == pytest.approx(299.07, abs=0.01)


def test_input_beyond_the_supported_magnitude_names_the_input():
    spec = photon_spec("lam", big={"value": 1e31, "unit": "1", "meaning": "unrealistic factor"})
    with pytest.raises(ValueError, match="Analysis input big exceeds the supported magnitude"):
        analysis_chain.solve(spec)
