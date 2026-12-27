import asyncio
from unittest.mock import patch, AsyncMock
import pytest
from portal.pdf_engine import planner


def flow(page):
    spec = dict(diagramType="flow", pageId=3, diagramSubject="Water treatment")
    return asyncio.run(
        planner._checked_figure(page, spec, "mini", 0, "Water", "", set())
    )


nodes = ["Intake", "Coagulation", "Filtration", "Disinfection"]


def test_recover_matching_mirror():
    page = dict(
        caption=" ",
        nodes=nodes,
        diagram=dict(
            caption="Water treatment process",
            nodes=[{"name": "Intake"}, "", *nodes[2:]],
        ),
    )
    assert flow(page)[2:] == ("Water treatment process.", nodes)


def test_repair_retains_caption():
    page = dict(
        caption="Water treatment process.", diagram=dict(nodes=["", *nodes[1:]])
    )
    with patch.object(
        planner, "_cached_call", AsyncMock(return_value={"diagram": {"nodes": nodes}})
    ) as ai:
        assert flow(page)[2:] == (page["caption"], nodes)
        ai.assert_awaited_once()


def test_conflicting_mirror_rejected():
    page = dict(
        caption="Water treatment process.",
        nodes=nodes,
        diagram=dict(nodes=["Rainfall", "", *nodes[2:]]),
    )
    with patch.object(planner, "_cached_call", AsyncMock(return_value=page)):
        with pytest.raises(ValueError, match="step 2"):
            flow(page)


def test_zero_axis():
    page = dict(
        caption="Rise over time.",
        diagram=dict(title="Rise (m)", points=[dict(x=0, y=0), [1, 2], [2, 4]]),
    )
    fig, _ = planner._parse_diagram_unchecked(page, "line", "mini", 0)
    assert fig[3]["points"][0] == ["0", 0]
