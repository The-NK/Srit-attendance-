import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest

from portal.pdf_engine.academic import graph
from portal.pdf_engine.provenance import UnsupportedQuantity, extended_checks, quantities, verify_claims
from portal.pdf_engine.quality_gate import normalize_math_and_prose
from portal.pdf_engine import subject_review


def report(*blocks):
    return {"body": [("Analysis", "", list(blocks))]}


def test_pressure_and_force_require_evidence():
    with pytest.raises(UnsupportedQuantity):
        verify_claims(report(("table", [["Parameter", "Limit"], ["Stress", "Max 250 MPa"]])), "")
    with pytest.raises(UnsupportedQuantity):
        verify_claims(report(("table", [["Parameter", "Limit (MPa)"], ["Stress", "250"]])), "")
    with pytest.raises(UnsupportedQuantity):
        verify_claims(report(("p", "The applied force is 900 N.")), "The applied force is 120 kN.")


def test_exact_unit_conversions_are_accepted():
    plan = report(("p", "A load of 120,000 N acts on 1500 mm², producing 0.08 GPa."))
    verify_claims(plan, "Load 120 kN, area 1500 mm^2, stress 80 MPa.")
    assert quantities("Area 1500 mm².") == {(Decimal("1500"), "mm^2")}
    with pytest.raises(UnsupportedQuantity):
        verify_claims(report(("p", "The length is 1500 mm.")), "Area 1500 mm².")


def test_legacy_quantity_checks_remain_available():
    token = extended_checks.set(False)
    try:
        verify_claims(report(("p", "The limit is 250 MPa.")), "")
    finally:
        extended_checks.reset(token)


def test_generated_notation_is_typeset():
    assert normalize_math_and_prose("Area 1500 mm^2 and sigma = 80 MPa.") == "Area 1500 mm² and σ = 80 MPa."
    assert normalize_math_and_prose("Axial Stress (sigma)") == "Axial Stress (σ)"
    assert normalize_math_and_prose("Six sigma methods improve quality.") == "Six sigma methods improve quality."
    assert normalize_math_and_prose("SELECT mm^2 FROM samples") == "SELECT mm^2 FROM samples"


def test_diagrams_support_physical_and_conceptual_relationships():
    data = {
        "nodes": ["Deck", "Members", "Supports"],
        "edges": [[0, 1, "load"], [1, 2, "load"]],
    }
    assert [e["type"] for e in graph(data)["edges"]] == ["load", "load"]
    data["edges"] = [[0, 1, "flow"], [1, 2, "relation"]]
    assert [e["type"] for e in graph(data)["edges"]] == ["flow", "relation"]


def test_review_uses_fewer_requests_and_downgrades_invalid_quotes():
    plan = {
        "title": "Sample",
        "body": [("Analysis", "", [("p", f"Proposed analysis number {i}.") for i in range(60)])],
    }

    async def answer(instruction, payload):
        return {
            "checks": {
                key: {
                    "level": 2,
                    "finding": "Proposed analysis is clearly identified.",
                    "support": [{"ref": "1", "quote": "This quotation does not exist in any source."}]
                    if key == "1.0" else [],
                }
                for key in payload["blocks"]
            }
        }

    call = AsyncMock(side_effect=answer)
    with patch.object(subject_review, "source_material", AsyncMock(return_value={})):
        result = asyncio.run(subject_review.review(plan, call))
    assert call.await_count == 2
    assert len(result["ledger"]) == 60
    assert result["ledger"]["1.0"]["level"] == 1
    assert result["ledger"]["1.0"]["support"] == []
