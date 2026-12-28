"""Unsupported figures inside diagram labels are repaired like sentences and cells, or fail closed."""

import asyncio
from copy import deepcopy
from unittest.mock import AsyncMock

import pytest

from portal.pdf_engine.claim_recovery import verify_generated
from portal.pdf_engine.provenance import UnsupportedQuantity, verify_claims

CAPTION = "Figure 2. Stages of the irrigation network design."


def recover(plan, call):
    asyncio.run(verify_generated(plan, "", "", [], "", call))


def plan_with(data):
    return dict(
        body=[("Design", "", [
            ("p", "The network is designed in three stages."),
            ("fig", "flow", CAPTION, data),
        ])],
        refs=[],
    )


def test_unsupported_list_label_is_rewritten_and_block_shape_kept():
    plan = plan_with(["Survey field", "Lay 350 m main pipe", "Commission valves"])
    call = AsyncMock(return_value={"replacements": ["Lay main pipe"]})
    recover(plan, call)
    figure = plan["body"][0][2][1]
    assert isinstance(figure, tuple)
    assert figure == ("fig", "flow", CAPTION, ["Survey field", "Lay main pipe", "Commission valves"])
    assert call.await_args.args[1]["items"] == [dict(kind="label", text="Lay 350 m main pipe")]
    verify_claims(plan, "")


def test_nested_comparison_labels_are_reached():
    data = {"left": ["Drip lines", "Emitters every 45 cm"], "right": ["Sprinklers", "Wider coverage"]}
    plan = plan_with(data)
    with pytest.raises(UnsupportedQuantity):
        verify_claims(deepcopy(plan), "")
    recover(plan, AsyncMock(return_value={"replacements": ["Closely spaced emitters"]}))
    assert plan["body"][0][2][1][3]["left"] == ["Drip lines", "Closely spaced emitters"]


def test_label_that_keeps_the_figure_fails_closed():
    plan = plan_with(["Survey field", "Lay 350 m main pipe"])
    before = deepcopy(plan)
    with pytest.raises(ValueError):
        recover(plan, AsyncMock(return_value={"replacements": ["Lay 350 metre main pipe"]}))
    assert plan == before
    with pytest.raises(UnsupportedQuantity):
        verify_claims(plan, "")
