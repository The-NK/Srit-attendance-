"""Physical constants far below 1e-10 are printed and checked, not shown as zero."""

import pytest

from portal.pdf_engine import analysis_chain
from portal.pdf_engine.quality_gate import check_inline_arithmetic

SPEC = {
    "type": "chain",
    "assumptions": "One-dimensional rectangular barrier.",
    "inputs": {
        "V0": {"value": 2.0, "unit": "eV", "meaning": "barrier height"},
        "E": {"value": 1.0, "unit": "eV", "meaning": "particle energy"},
        "eVtoJ": {"value": 1.602e-19, "unit": "J/eV", "meaning": "joules per electronvolt"},
    },
    "steps": [
        {"symbol": "dU", "label": "energy deficit", "expression": "(V0 - E) * eVtoJ", "unit": "J"},
        {"symbol": "z", "label": "balance", "expression": "0.3 * V0 - 0.1 * V0 - 0.2 * V0", "unit": "eV"},
    ],
}


def test_small_si_values_are_printed_rather_than_zero():
    result = analysis_chain.solve(SPEC)
    assert result["steps"][0]["value"] == pytest.approx(1.602e-19)
    assert result["table"]["rows"][1][-1] == "1.602e-19 J"
    assert "eVtoJ = 1.602e-19 J/eV" in result["paragraphs"][0]
    assert "(2 - 1) × 1.602e-19 = 1.602e-19 J" in result["paragraphs"][1]


def test_cancelling_terms_still_give_exact_zero():
    result = analysis_chain.solve(SPEC)
    assert result["steps"][1]["value"] == 0.0
    assert result["table"]["rows"][2][-1] == "0 eV"


def test_gate_checks_scientific_notation_results():
    assert check_inline_arithmetic("dU = (2 - 1) × 1.602e-19 = 1.602e-19 J.") == []
    assert check_inline_arithmetic("dU = (2 - 1) × 1.602e-19 = 1.702e-19 J.")
    assert check_inline_arithmetic("dU = (2 - 1) × 1.602e-19 = 1.602 J.")


def test_zero_force_truss_member_prints_zero():
    spec = {
        "type": "truss",
        "joints": [
            {"id": "A", "x": 0, "y": 0, "support": "pin"},
            {"id": "B", "x": 4, "y": 0, "support": "roller"},
            {"id": "C", "x": 2, "y": 2, "fy": -10},
            {"id": "D", "x": 2, "y": 0},
        ],
        "members": [["A", "C"], ["B", "C"], ["A", "D"], ["D", "B"], ["C", "D"]],
    }
    rows = analysis_chain.solve(spec)["table"]["rows"]
    zero = [row for row in rows[1:] if row[-1] == "Zero force"]
    assert zero and all(row[2] == "0" for row in zero)
