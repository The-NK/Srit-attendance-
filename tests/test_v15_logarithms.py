import math

import pytest

from portal.pdf_engine import analysis_chain, quality_gate


def test_algorithm_analysis_supports_explicit_logarithms():
    spec = {
        "type": "chain",
        "assumptions": "Illustrative graph with a binary heap.",
        "inputs": {
            "V": {"value": 1024, "unit": "nodes", "meaning": "vertices"},
            "E": {"value": 5000, "unit": "edges", "meaning": "edges"},
        },
        "steps": [
            {"symbol": "T", "label": "Binary heap estimate", "expression": "E * log2(V)", "unit": "ops"},
            {"symbol": "L", "label": "Natural logarithm", "expression": "log(V)", "unit": "1"},
        ],
    }
    result = analysis_chain.solve(spec)
    assert result["steps"][0]["value"] == pytest.approx(50000)
    assert result["steps"][1]["value"] == pytest.approx(math.log(1024))
    assert result["steps"][1]["expression"] == "ln(V)"
    assert quality_gate.evaluate_numeric_expression("log2(1024)") == pytest.approx(10)
    assert quality_gate.check_inline_arithmetic("log2(1024) = 10") == []
    assert quality_gate.check_inline_arithmetic("log2(1024) = 12")

    spec["inputs"]["V"]["value"] = 0
    with pytest.raises(ValueError):
        analysis_chain.solve(spec)
