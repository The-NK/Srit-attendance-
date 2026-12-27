import io

import pytest
from reportlab.pdfgen.canvas import Canvas

from portal.pdf_engine.classic import ClassicReport
from portal.pdf_engine.original import OriginalReport
from portal.pdf_engine.report import Report
from portal.pdf_engine.quality_gate import _audit_captions, _page_texts_and_geometry


@pytest.mark.parametrize("engine", [Report, ClassicReport, OriginalReport])
@pytest.mark.parametrize("terminal", [".", ""])
def test_wrapped_caption_checks_actual_last_line(engine, terminal):
    output = io.BytesIO()
    report = object.__new__(engine)
    report.c = Canvas(output)
    caption = ("Figure 4. Comparison of practical advantages and technical limitations "
               "in nuclear waste management" + terminal)
    end = report.text(150, caption, 10.5, 13.2, w=394, font="It")
    report.text(end + 6, "This separate paragraph ends with a period.")
    report.c.save()
    pages = _page_texts_and_geometry(output.getvalue())
    assert len(pages[0]["rects"]) >= 3
    errors = []
    _audit_captions(pages, errors)
    if terminal:
        assert errors == []
    else:
        assert len(errors) == 1 and "full stop" in errors[0] and "management" in errors[0]


def test_saved_caption_repaired_before_cache_lookup(monkeypatch):
    from portal import routes_assignments as routes

    plan = {"body": [("Chapter", "", [("fig", "flow", "Waste management", [])])]}
    class CacheLookup(Exception):
        pass

    def inspect(fn, data, saved, template):
        assert saved["body"][0][2][0][2] == "Waste management."
        raise CacheLookup

    monkeypatch.setattr(routes.checkpoints, "render", inspect)
    with pytest.raises(CacheLookup):
        routes._render_binaries_sync({"source": "sample"}, plan, ["modern"], {})
