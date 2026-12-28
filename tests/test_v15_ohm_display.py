"""Resistance written as ohm in a plan prints with the Ω symbol."""

import pytest

from portal.pdf_engine import analysis_chain


@pytest.mark.parametrize("label,shown", [
    ("ohm", "Ω"), ("kohm", "kΩ"), ("Mohm", "MΩ"), ("ohm*m", "Ω·m"), ("V/ohm", "V/Ω"), ("ohms", "Ω"),
])
def test_ohm_labels_print_as_the_symbol(label, shown):
    assert analysis_chain.display_unit(label) == shown


def test_divider_analysis_prints_ohm_symbols():
    out = analysis_chain.solve({
        "type": "chain", "assumptions": "Ideal resistors.", "checks": [],
        "inputs": {
            "Vin": {"value": 9, "unit": "V", "meaning": "input voltage"},
            "Ra": {"value": 3, "unit": "ohm", "meaning": "upper resistor"},
            "Rb": {"value": 6, "unit": "ohm", "meaning": "lower resistor"},
        },
        "steps": [
            {"symbol": "Rs", "label": "divider resistance", "expression": "Ra + Rb", "unit": "ohm"},
            {"symbol": "Vout", "label": "output voltage", "expression": "Vin * Rb / Rs", "unit": "V"},
        ],
    })
    text = " ".join(out["paragraphs"])
    assert "upper resistor Ra = 3 Ω" in text and "= 9 Ω." in text and "ohm" not in text
    assert out["table"]["rows"][1][2] == "9 Ω"
