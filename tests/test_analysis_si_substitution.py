"""Printed substitutions must reproduce their results when inputs use prefixed or non-SI units."""

from portal.pdf_engine import analysis_chain
from portal.pdf_engine.quality_gate import check_inline_arithmetic


def chain(inputs, steps):
    return analysis_chain.solve({
        "type": "chain", "assumptions": "Steady conditions.", "inputs": inputs, "steps": steps,
    })


def test_prefixed_input_is_substituted_in_si_units():
    out = chain(
        {
            "v": {"value": 340, "unit": "m/s", "meaning": "speed of sound"},
            "lam": {"value": 50, "unit": "cm", "meaning": "wavelength"},
        },
        [{"symbol": "f", "label": "frequency", "expression": "v / lam", "unit": "Hz"}],
    )
    text = " ".join(out["paragraphs"])
    assert "f = v / lam = 340 / 0.5 = 680 Hz." in text
    assert "substituted in SI units" in text
    assert "≈" not in text
    assert check_inline_arithmetic(text) == []
    assert out["table"]["rows"][1][2] == "680 Hz"


def test_non_si_result_shows_the_si_value_before_the_declared_unit():
    out = chain(
        {
            "P": {"value": 2, "unit": "kW", "meaning": "heater power"},
            "t": {"value": 3, "unit": "h", "meaning": "running time"},
        },
        [{"symbol": "E", "label": "energy used", "expression": "P * t", "unit": "MJ"}],
    )
    text = " ".join(out["paragraphs"])
    assert "E = P × t = 2000 × 10800 = 21600000 J = 21.6 MJ." in text
    assert check_inline_arithmetic(text) == []
    assert out["table"]["rows"][1][2] == "21.6 MJ"


def test_consistent_declared_units_keep_the_plain_substitution():
    out = chain(
        {
            "P": {"value": 2, "unit": "kW", "meaning": "heater power"},
            "t": {"value": 3, "unit": "h", "meaning": "running time"},
        },
        [{"symbol": "E", "label": "energy used", "expression": "P * t", "unit": "kWh"}],
    )
    text = " ".join(out["paragraphs"])
    assert "E = P × t = 2 × 3 = 6 kWh." in text
    assert "SI units" not in text
