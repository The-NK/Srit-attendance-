"""Body pages aim at the centre of the audited fill band, and saved renders follow layout changes."""

import tempfile
from pathlib import Path
from unittest.mock import patch

from portal.pdf_engine import checkpoints, report


def test_saved_render_is_redrawn_when_the_renderer_changes():
    calls = []

    def fn(d, plan, template=None):
        calls.append(1)
        return b"%PDF-" + str(len(calls)).encode()

    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("test-render", {"topic": "layout"}):
                d, plan = {"style": "modern"}, {"body": []}
                first = checkpoints.render(fn, d, plan, None)
                assert checkpoints.render(fn, d, plan, None) == first
                with patch.object(checkpoints, "_renderer", "changed-layout"):
                    assert checkpoints.render(fn, d, plan, None) != first
    assert len(calls) == 2


def test_fit_prose_picks_the_spacing_closest_to_the_target():
    def measure(draw, lead, gap, size):
        return 500 + lead * 12 + gap * 2, 300

    options = [(20.0, 17), (18.0, 14), (16.0, 8), (14.8, 6)]
    # Bottoms: 774, 744, 708 and 689.6.
    assert report._fit_prose(measure, options, 774, "too long", target=754) == 744
    assert report._fit_prose(measure, options, 774, "too long", target=715) == 708


def test_fill_target_is_inside_the_audited_band_for_every_style():
    for style, top in (("modern", 78.0), ("classic", 61.0), ("original", 55.0)):
        frame = report.FRAME_BOTTOM - report.frame_top(style)
        target = min(754, top + report.FILL_TARGET * frame)
        assert 0.88 <= (target - top) / frame <= 0.95
