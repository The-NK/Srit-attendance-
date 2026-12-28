"""Money in an analysis keeps its currency, and different currencies never combine."""

import pytest

from portal.pdf_engine import analysis_chain
from portal.pdf_engine.quality_gate import check_inline_arithmetic


def chain(inputs, steps):
    return analysis_chain.solve({
        "type": "chain", "assumptions": "Illustrative figures.", "inputs": inputs, "steps": steps, "checks": [],
    })


def test_costs_keep_their_currency_through_the_chain():
    out = chain(
        {
            "F": {"value": 40000, "unit": "INR/year", "meaning": "annual fixed cost"},
            "p": {"value": 25, "unit": "INR/unit", "meaning": "selling price"},
            "cv": {"value": 15, "unit": "INR/unit", "meaning": "variable cost"},
            "Q": {"value": 6000, "unit": "units/year", "meaning": "annual sales"},
        },
        [
            {"symbol": "Qbe", "label": "break-even volume", "expression": "F / (p - cv)", "unit": "units/year"},
            {"symbol": "Pr", "label": "annual profit", "expression": "Q * (p - cv) - F", "unit": "INR/year"},
        ],
    )
    text = " ".join(out["paragraphs"])
    assert "Qbe = F / (p - cv) = 40000 / (25 - 15) = 4000 units/year." in text
    assert "Pr = Q × (p - cv) - F = 6000 × (25 - 15) - 40000 = 20000 INR/year." in text
    assert check_inline_arithmetic(text) == []
    assert out["table"]["rows"][2][2] == "20000 INR/year"


def test_a_per_unit_holding_cost_gives_an_annual_cost():
    out = chain(
        {
            "h": {"value": 4, "unit": "USD/unit/year", "meaning": "holding cost"},
            "n": {"value": 300, "unit": "units", "meaning": "average stock"},
        },
        [{"symbol": "Ch", "label": "annual holding cost", "expression": "h * n", "unit": "USD/year"}],
    )
    assert out["table"]["rows"][1][2] == "1200 USD/year"


def test_a_rate_per_calendar_period_reads_as_per_period():
    out = chain(
        {
            "D": {"value": 9000, "unit": "1/year", "meaning": "annual demand"},
            "q": {"value": 600, "unit": "1", "meaning": "batch size"},
            "f": {"value": 50, "unit": "1/s", "meaning": "sampling rate"},
        },
        [
            {"symbol": "n", "label": "batches", "expression": "D / q", "unit": "1/year"},
            {"symbol": "T", "label": "sampling interval", "expression": "1 / f", "unit": "s"},
        ],
    )
    text = " ".join(out["paragraphs"])
    assert "D = 9000 per year" in text
    assert "n = D / q = 9000 / 600 = 15 per year." in text
    assert out["table"]["rows"][1][2] == "15 per year"
    assert check_inline_arithmetic(text) == []


def test_amounts_in_different_currencies_are_rejected():
    with pytest.raises(ValueError):
        chain(
            {
                "a": {"value": 100, "unit": "INR", "meaning": "local price"},
                "b": {"value": 2, "unit": "EUR", "meaning": "import price"},
            },
            [{"symbol": "t", "label": "total price", "expression": "a + b", "unit": "INR"}],
        )
