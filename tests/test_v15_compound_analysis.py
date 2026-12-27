import asyncio
from copy import deepcopy
from unittest.mock import AsyncMock

import pytest

from portal.pdf_engine import analysis_chain, independent_review
from portal.pdf_engine.claim_recovery import verify_generated


def heat_spec():
    return {
        "type": "chain",
        "assumptions": "Steady one-dimensional heat transfer through a composite wall.",
        "inputs": {
            "kIns": {"value": 0.04, "unit": "W/(m*K)", "meaning": "insulation conductivity"},
            "kWall": {"value": 0.7, "unit": "W/(m*K)", "meaning": "wall conductivity"},
            "LIns": {"value": 0.1, "unit": "m", "meaning": "insulation thickness"},
            "LWall": {"value": 0.15, "unit": "m", "meaning": "wall thickness"},
            "hIn": {"value": 10, "unit": "W/(m^2*K)", "meaning": "interior convection coefficient"},
            "hOut": {"value": 25, "unit": "W/(m²*K)", "meaning": "exterior convection coefficient"},
            "TIn": {"value": 20, "unit": "°C", "meaning": "interior temperature"},
            "TOut": {"value": -5, "unit": "Cel", "meaning": "exterior temperature"},
        },
        "steps": [
            {"symbol": "RIn", "label": "interior resistance", "expression": "1 / hIn", "unit": "m^2*K/W"},
            {"symbol": "RWall", "label": "wall resistance", "expression": "LWall / kWall", "unit": "m^2*K/W"},
            {"symbol": "RIns", "label": "insulation resistance", "expression": "LIns / kIns", "unit": "m^2*K/W"},
            {"symbol": "ROut", "label": "exterior resistance", "expression": "1 / hOut", "unit": "m^2*K/W"},
            {"symbol": "RTotal", "label": "total resistance", "expression": "RIn + RWall + RIns + ROut", "unit": "m^2*K/W"},
            {"symbol": "QFlux", "label": "heat flux", "expression": "(TIn - TOut) / RTotal", "unit": "W/m^2"},
        ],
        "checks": [
            {"label": "Total resistance", "left": "RTotal", "right": "RIn + RWall + RIns + ROut", "relation": "="},
            {"label": "Positive heat flux", "left": "QFlux", "right": "0", "relation": ">"},
        ],
    }


def test_compound_units_temperature_conversion_and_compaction():
    spec = heat_spec()
    before = deepcopy(spec)
    result = analysis_chain.solve(spec)
    resistance = 1 / 10 + 0.15 / 0.7 + 0.1 / 0.04 + 1 / 25
    assert result["steps"][-1]["value"] == pytest.approx(25 / resistance)
    assert "TIn: 20 °C = 293.15 K" in result["paragraphs"][0]
    compact, shortened = analysis_chain.compact_chain(spec)
    assert len(shortened["steps"]) == 5
    assert shortened["steps"][-1]["symbol"] == "QFlux"
    assert shortened["steps"][-1]["value"] == pytest.approx(25 / resistance)
    assert analysis_chain.solve(compact)["steps"][-1]["value"] == pytest.approx(25 / resistance)
    assert spec == before


def test_compound_units_and_zero_checks_remain_strict():
    spec = heat_spec()
    spec["steps"][0]["unit"] = "W/(m*K)"
    with pytest.raises(ValueError, match="Incompatible units"):
        analysis_chain.solve(spec)
    spec = heat_spec()
    spec["checks"][1]["right"] = "1"
    with pytest.raises(ValueError, match="incompatible units"):
        analysis_chain.solve(spec)
    spec = heat_spec()
    spec["inputs"]["TIn"]["value"] = -300
    with pytest.raises(ValueError, match="absolute zero"):
        analysis_chain.solve(spec)
    with pytest.raises(ValueError):
        analysis_chain._unit("W/(m*unknownunit)")


def test_temperature_difference_does_not_add_offset():
    spec = {
        "type": "chain",
        "assumptions": "Illustrative temperature changes.",
        "inputs": {"dT": {"value": 5, "unit": "°C", "meaning": "temperature difference"}},
        "steps": [{"symbol": "T", "label": "doubled difference", "expression": "2 * dT", "unit": "K"}],
    }
    assert analysis_chain.solve(spec)["steps"][0]["value"] == pytest.approx(10)


@pytest.mark.parametrize("position", ["first", "middle", "last"])
def test_failed_claim_repair_removes_only_unsupported_sentence(position):
    retained = [
        "The proposed experiment uses matched samples under controlled conditions.",
        "Researchers would compare each sample with an untreated control.",
    ]
    unsupported = "The treatment reduced activity by 45% [1]."
    index = {"first": 0, "middle": 1, "last": 2}[position]
    parts = list(retained)
    parts.insert(index, unsupported)
    plan = dict(
        body=[("Methods", "", [("p", " ".join(parts))])],
        refs=["Clinical study https://doi.org/10.1234/clinical"],
    )
    call = AsyncMock(return_value={"replacements": ["The treatment reduced activity by 40% [1]."]})
    asyncio.run(verify_generated(plan, "", "", [], "", call))
    assert plan["body"][0][2][0][1] == " ".join(retained)
    assert call.await_count == 2


@pytest.mark.parametrize("excerpt,valid", [
    ("Archival records describe the village... later historians examined taxation.", True),
    ("Later historians examined taxation... archival records describe the village.", False),
    ("Archival records describe the village... the government approved every demand.", False),
])
def test_review_expands_only_exact_ordered_fragments(excerpt, valid):
    text = "Archival records describe the village and its residents, while later historians examined taxation."
    section = dict(
        id="s1.0", page=2, section="Sources", chapter="Sources", blocks={"1.1": text},
    )
    answer = {"reviews": {"s1.0": {
        "verdict": "pass",
        "assessment": "The section distinguishes archival and later accounts.",
        "claims": [{"block": "1.1", "claim": excerpt, "basis": "foundational", "citation": None, "quote": ""}],
        "findings": [],
    }}}
    accepted, errors = independent_review._validate_reviews(answer, {"s1.0": section}, {}, {}, None)
    if valid:
        assert not errors
        assert accepted["s1.0"]["claims"][0]["claim"] in text
        assert "while later historians" in accepted["s1.0"]["claims"][0]["claim"]
    else:
        assert errors and not accepted
