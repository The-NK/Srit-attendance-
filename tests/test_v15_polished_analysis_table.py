"""A verified analysis table typeset by the polisher (Greek symbol names) is still the verified table."""

import pytest

from portal.pdf_engine import analysis_chain, independent_review
from portal.pdf_engine.quality_gate import check_clean

SPEC = {
    "type": "chain",
    "assumptions": "Linear elastic member under a static load.",
    "inputs": {
        "F": {"value": 400, "unit": "N", "meaning": "applied load"},
        "k": {"value": 20000, "unit": "N/m", "meaning": "stiffness"},
        "L": {"value": 0.25, "unit": "m", "meaning": "free length"},
    },
    "steps": [
        {"symbol": "delta", "label": "deflection", "expression": "F / k", "unit": "m"},
        {"symbol": "theta", "label": "relative compression", "expression": "delta / L", "unit": "1"},
    ],
}


def published(result):
    return [[check_clean(cell) for cell in row] for row in result["table"]["rows"]]


def test_polisher_typesets_greek_symbol_names_in_the_table():
    result = analysis_chain.solve(SPEC)
    assert any("δ =" in cell for row in published(result) for cell in row)


def test_polished_table_matches_verified_rows():
    result = analysis_chain.solve(SPEC)
    assert analysis_chain.matches_verified_table(published(result), result["table"]["rows"])


def test_changed_value_is_still_rejected():
    result = analysis_chain.solve(SPEC)
    rows = published(result)
    rows[1][-1] = "0.03 m"
    assert not analysis_chain.matches_verified_table(rows, result["table"]["rows"])


def plan_with(rows, result):
    return {"abstract": [], "body": [("Analysis", "", [("table", rows, None, result["table"]["title"])])]}


def test_validate_plan_tables_accepts_polished_table_and_rejects_altered_one():
    result = analysis_chain.solve(SPEC)
    analysis_chain.validate_plan_tables(plan_with(published(result), result), result)
    altered = published(result)
    altered[2][-1] = "0.5"
    with pytest.raises(ValueError, match="altered"):
        analysis_chain.validate_plan_tables(plan_with(altered, result), result)


def test_review_protects_the_polished_analysis_table():
    result = analysis_chain.solve(SPEC)
    plan = {"abstract": [], "body": [("Analysis", "", [("table", published(result), None, result["table"]["title"])])]}
    assert independent_review.protected_blocks(plan, result)
