import pytest

from portal.pdf_engine import analysis_chain, provenance


def filter_spec(level_unit="1", level_label="attenuation in dB", expression="20 * log10(H)"):
    return {
        "type": "chain",
        "assumptions": "Linear time-invariant RC network driven by a sinusoidal source.",
        "inputs": {
            "R": {"value": 10000, "unit": "kg*m^2/(s^3*A^2)", "meaning": "resistance"},
            "C": {"value": 1e-07, "unit": "s^4*A^2/(kg*m^2)", "meaning": "capacitance"},
            "f": {"value": 1000, "unit": "1/s", "meaning": "signal frequency"},
        },
        "steps": [
            {"symbol": "tau", "label": "time constant", "expression": "R * C", "unit": "s"},
            {"symbol": "H", "label": "amplitude ratio", "expression": "1 / sqrt(1 + (2 * pi * f * tau)**2)", "unit": "1"},
            {"symbol": "A", "label": level_label, "expression": expression, "unit": level_unit},
        ],
    }


@pytest.mark.parametrize("unit,label", [("1", "attenuation in dB"), ("dB", "attenuation"), ("1", "gain in decibels")])
def test_log_level_is_reported_in_decibels(unit, label):
    result = analysis_chain.solve(filter_spec(unit, label))
    level = result["steps"][-1]
    assert level["unit"] == "dB"
    assert level["value"] == pytest.approx(-16.072, abs=0.001)
    assert result["table"]["rows"][-1][-1] == "-16.072 dB"
    assert "= -16.072 dB." in result["paragraphs"][1]


def test_dimensionless_log_without_a_decibel_label_stays_unitless():
    result = analysis_chain.solve(filter_spec("1", "log ratio", "20 * log10(H)"))
    assert result["steps"][-1]["unit"] == "1"
    assert result["table"]["rows"][-1][-1] == "-16.072"


def test_plain_ratio_declared_in_decibels_still_converts_as_a_power_ratio():
    result = analysis_chain.solve(filter_spec("dB", "attenuation", "H * 20"))
    assert result["steps"][-1]["value"] == pytest.approx(4.974, abs=0.001)


def test_base_unit_expansions_display_as_named_units():
    result = analysis_chain.solve(filter_spec())
    assert "R = 10000 Ω" in result["paragraphs"][0]
    assert "C = 1e-07 F" in result["paragraphs"][0]
    assert "f = 1000 Hz" in result["paragraphs"][0]
    assert analysis_chain.display_unit("kg*m^2/s^3/A") == "V"
    assert analysis_chain.display_unit("kg*m/s^2") == "N"
    # Energy and torque share kg·m²/s², so that expansion is never renamed.
    assert analysis_chain.display_unit("kg*m^2/s^2") == "kg·m²/s²"
    assert analysis_chain.display_unit("m/s^2") == "m/s²"


def test_cyclic_frequencies_declared_per_second_display_in_hertz():
    spec = filter_spec()
    spec["steps"].insert(1, {"symbol": "fc", "label": "cut-off frequency", "expression": "1 / (2 * pi * tau)", "unit": "1/s"})
    spec["steps"].append({"symbol": "w", "label": "angular frequency", "expression": "2 * pi * f", "unit": "1/s"})
    spec["steps"].append({"symbol": "k", "label": "decay rate", "expression": "1 / tau", "unit": "1/s"})
    result = analysis_chain.solve(spec)
    assert "signal frequency f = 1000 Hz" in result["paragraphs"][0]
    units = {step["symbol"]: step["unit"] for step in result["steps"]}
    assert units["fc"] == "Hz" and units["w"] == "1/s" and units["k"] == "1/s"
    assert "= 159.15 Hz." in result["paragraphs"][1]
    plan = {"abstract": [["p", "The illustrative signal at 1000 Hz lies above the 159.2 Hz cut-off."]], "body": []}
    assert "159.2 Hz" in provenance._rounded_analysis_quantities(plan, result).splitlines()


def test_rounded_decibel_level_in_prose_is_supported():
    result = analysis_chain.solve(filter_spec())
    plan = {"abstract": [["p", "The filter gives an illustrative attenuation of -16.07 dB at 1 kHz."]], "body": []}
    assert provenance._rounded_analysis_quantities(plan, result) == "-16.07 dB"
    plan["abstract"] = [["p", "The filter gives an illustrative attenuation of -15.9 dB at 1 kHz."]]
    assert provenance._rounded_analysis_quantities(plan, result) == ""
