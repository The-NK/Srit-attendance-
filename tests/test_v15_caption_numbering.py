"""The renderer numbers captions and table titles; numbers written by the model are dropped."""

import pytest

from portal.pdf_engine import planner

NODES = ["Collect samples", "Filter debris", "Measure turbidity", "Record results"]


@pytest.mark.parametrize("caption", [
    "Figure 1. Steps in the water quality survey.",
    "Fig. 2: Steps in the water quality survey.",
    "Table 1. Steps in the water quality survey.",
    "figure 3 - Steps in the water quality survey.",
])
def test_figure_caption_loses_a_supplied_number(caption):
    fig, _ = planner._parse_diagram_unchecked(
        {"caption": caption, "nodes": NODES, "diagram": {"type": "flow", "nodes": NODES}}, "flow", "mini", 0,
    )
    assert fig[2] == "Steps in the water quality survey."


def test_caption_that_only_mentions_a_figure_is_kept():
    caption = "Survey steps that feed the readings in Table 2."
    fig, _ = planner._parse_diagram_unchecked(
        {"caption": caption, "nodes": NODES, "diagram": {"type": "flow", "nodes": NODES}}, "flow", "mini", 0,
    )
    assert fig[2] == caption


def test_table_title_loses_a_supplied_number():
    table = planner._parse_optional_table({
        "title": "Table 4: Turbidity readings by site",
        "rows": [["Site", "Reading"], ["Upstream", "4 NTU"], ["Downstream", "9 NTU"]],
    })
    assert table[3] == "Turbidity readings by site"
