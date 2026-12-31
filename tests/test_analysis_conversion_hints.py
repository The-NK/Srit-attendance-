import pytest

from portal.pdf_engine import analysis_chain


def wave_spec(inputs, expression):
    return {
        "type": "chain",
        "assumptions": "Light travelling in vacuum.",
        "inputs": {
            "lam": {"value": 500.0, "unit": "nm", "meaning": "wavelength"},
            "c": {"value": 299792458.0, "unit": "m/s", "meaning": "speed of light"},
            **inputs,
        },
        "steps": [{"symbol": "nu", "label": "frequency", "expression": expression, "unit": "Hz"}],
    }


def test_redundant_conversion_input_is_named_in_the_unit_error():
    spec = wave_spec({"nmToM": {"value": 1e-9, "unit": "m", "meaning": "nanometre to metre conversion"}}, "c / (lam * nmToM)")
    with pytest.raises(ValueError) as error:
        analysis_chain.solve(spec)
    assert "Remove nmToM from the expression" in str(error.value)


def test_two_redundant_factors_are_named_together():
    spec = wave_spec({
        "nmToM": {"value": 1e-9, "unit": "m", "meaning": "nanometre to metre conversion"},
        "hzUnit": {"value": 1.0, "unit": "Hz", "meaning": "frequency unit factor"},
    }, "hzUnit * c / (lam * nmToM)")
    with pytest.raises(ValueError) as error:
        analysis_chain.solve(spec)
    assert "Remove nmToM and hzUnit from the expression" in str(error.value)


def test_physical_inputs_are_never_suggested_for_removal():
    spec = wave_spec({"n": {"value": 1.5, "unit": "m", "meaning": "refractive index"}}, "c / (lam * n)")
    with pytest.raises(ValueError) as error:
        analysis_chain.solve(spec)
    assert "Remove" not in str(error.value)


def test_bare_conversion_is_reported_as_double_conversion_before_the_range_limit():
    with pytest.raises(ValueError) as error:
        analysis_chain.solve(wave_spec({}, "c / (lam * 1e-9)"))
    message = str(error.value)
    assert "applied twice" in message and message.index("Drop the factor") < message.index("secYear")


def test_out_of_range_result_names_the_step():
    spec = wave_spec({"big": {"value": 1e20, "unit": "1", "meaning": "multiplier"}}, "big * c / lam")
    with pytest.raises(ValueError, match=r"Analysis result nu = .* Hz is outside the supported range"):
        analysis_chain.solve(spec)
