"""A table cell whose unsupported quantity survives recovery is removed with its row, never kept."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from portal.pdf_engine.claim_recovery import verify_generated
from portal.pdf_engine.provenance import verify_claims


def plan(header=("Design check", "Criterion")):
    return dict(
        body=[("Evaluation", "", [
            ("p", "The exchanger design is reviewed against the documented inspection criteria."),
            ("table", [
                list(header),
                ["Tube material", "Stainless steel"],
                ["Shell pressure rating", "< 1600 kPa"],
                ["Fouling allowance", "Passed (0.35 mm)"],
            ], None, "Design checks"),
        ])],
        refs=[],
    )


def recover(draft, replacements):
    call = AsyncMock(return_value={"replacements": replacements})
    asyncio.run(verify_generated(draft, "", "", [], "", call))
    return call


def test_unrepaired_cells_drop_their_rows_and_keep_the_table():
    draft = plan()
    call = recover(draft, ["< 1600 kPa", "Passed (0.35 mm)"])
    assert call.await_count == 2
    rows = draft["body"][0][2][1][1]
    assert rows == [["Design check", "Criterion"], ["Tube material", "Stainless steel"]]
    verify_claims(draft, "")


def test_repaired_cell_is_kept():
    draft = plan()
    recover(draft, ["Rated for the design pressure", "Checked against the allowance"])
    rows = draft["body"][0][2][1][1]
    assert ["Shell pressure rating", "Rated for the design pressure"] in rows
    verify_claims(draft, "")


def test_unsupported_quantity_in_a_header_still_fails_closed():
    draft = plan(header=("Design check", "Limit 1600 kPa"))
    draft["body"][0][2][1][1][2:] = []
    with pytest.raises(ValueError, match="changed evidence or citation markers"):
        recover(draft, ["Limit 1600 kPa"])
