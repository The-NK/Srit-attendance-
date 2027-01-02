"""A flow diagram turns vertical when its page would otherwise sit below the audited 88% fill."""

import pytest

from portal.pdf_engine import report
from portal.pdf_engine.classic import ClassicReport
from portal.pdf_engine.graphics import figure_height
from portal.pdf_engine.original import OriginalReport
from portal.pdf_engine.quality_gate import _density_metrics
from tests.test_quality_gate import _make_render_input

ENGINES = {"modern": report.Report, "classic": ClassicReport, "original": OriginalReport}
STEPS = ["Sum flow ratios", "Find cycle length", "Deduct lost time", "Split green time"]
HORIZONTAL = figure_height("flow", STEPS, width=report.B)
PROSE = "The signal timing design balances demand across both phases of the junction. " * 7


def _page(style, reserve):
    engine = ENGINES[style]({**_make_render_input("caseStudy", style), "title": "Signal timing"}, 2)
    engine.start("Cover")
    heights = []
    draw, equation = engine.figure, engine.equation

    def record(key, y, height, labels):
        heights.append(height)
        draw(key, y, height, labels)

    engine.figure = record
    # Vary the equation's height to place the page at a chosen fill.
    engine.equation = lambda y, s, draw=True: equation(y, s, draw) + reserve
    engine.body(("6. Methodology", "", [
        ("p", PROSE), ("eq", "C = 1.5 L + 5"), ("fig", "flow", "Signal timing steps.", STEPS),
        ("h", "7. Results"), ("p", PROSE),
    ]))
    metrics, errors = _density_metrics(engine.finish(), [2], style=style)
    assert not errors
    return metrics[2]["fill"], heights[0]


def _reserve_for(style, fill, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(report, "FILL_FLOOR", 0)
        baseline, height = _page(style, 0)
    assert height == HORIZONTAL
    reserve = (fill - baseline) * (report.FRAME_BOTTOM - report.frame_top(style))
    assert reserve >= 0
    return reserve


# The earlier threshold measured from below the heading and skipped pages at these fills.
@pytest.mark.parametrize("style,baseline", [("modern", 0.835), ("classic", 0.85), ("original", 0.855)])
def test_flow_turns_vertical_below_the_fill_band(style, baseline, monkeypatch):
    fill, height = _page(style, _reserve_for(style, baseline, monkeypatch))
    assert height > HORIZONTAL + 10
    assert 0.88 <= fill <= 0.95


@pytest.mark.parametrize("style", sorted(ENGINES))
def test_flow_stays_horizontal_inside_the_fill_band(style, monkeypatch):
    fill, height = _page(style, _reserve_for(style, 0.90, monkeypatch))
    assert height == HORIZONTAL
    assert fill == pytest.approx(0.90, abs=0.005)
