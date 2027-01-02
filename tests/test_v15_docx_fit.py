"""Word pages are fitted to the pages of the PDF without losing content."""
import copy
import io
import json
from pathlib import Path

import pytest
from docx import Document

from portal import docx_fit, report_docx
from portal.pdf_engine import code_export_check

ROOT = Path(__file__).resolve().parents[1]


def _case(monkeypatch, kind, pages):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import preflight_report_matrix as matrix
    from portal import routes_assignments as routes
    from portal.pdf_engine import planner

    seed = json.loads((ROOT / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))
    d = routes._prepare_render_input({"reportType": kind, "pinnedTemplate": seed,
                                      "draft": {**matrix.FORM, "totalPages": pages}, "files": []}, "modern")
    return d, copy.deepcopy(planner.build_offline_example(d)), seed


def _doc(*args):
    return Document(io.BytesIO(report_docx.build(*args)))


def _table(doc, first):
    return next(t for t in doc.tables if t.cell(0, 0).text == first)


@pytest.mark.parametrize("style", ["modern", "classic"])
def test_shared_contents_page_is_fitted_and_complete(monkeypatch, style):
    d, plan, seed = _case(monkeypatch, "mini", 12)
    doc = _doc(d, plan, seed, style)
    units = _table(doc, "Symbol")
    assert [[c.text for c in r.cells] for r in units.rows][1:] == [list(u) for u in plan["units"]]
    cell = units.cell(1, 0).paragraphs[0]
    assert cell.paragraph_format.space_after.pt < 2
    assert cell.runs[0].font.size.pt >= 9.5
    figures = next(p for p in doc.paragraphs if p.text == "List of Figures")
    assert not figures.paragraph_format.page_break_before


def test_longer_reports_keep_indexes_on_their_own_page(monkeypatch):
    d, plan, seed = _case(monkeypatch, "mini", 13)
    doc = _doc(d, plan, seed, "modern")
    assert next(p for p in doc.paragraphs if p.text == "List of Figures").paragraph_format.page_break_before
    cell = _table(doc, "Symbol").cell(1, 0).paragraphs[0]
    assert cell.paragraph_format.space_after.pt == 2 and cell.runs[0].font.size.pt == 10.5


def test_dense_page_is_fitted_and_others_are_untouched(monkeypatch):
    d, plan, seed = _case(monkeypatch, "caseStudy", 9)
    dense = [f"Paragraph {i}. " + "The measured value follows from the stated inputs. " * 22 for i in range(5)]
    dense = [t.strip() for t in dense]
    plan["body"][1] = (plan["body"][1][0], "", [("p", t) for t in dense] + [("code", "x = 1\nprint(x)", "Listing")])
    doc = _doc(d, plan, seed, "modern")
    by_text = {p.text: p for p in doc.paragraphs}
    fitted = by_text[dense[0]]
    assert fitted.paragraph_format.line_spacing.pt >= 13.7
    size = fitted.runs[0].font.size
    assert size is None or size.pt >= 11
    other = next(b[1] for b in plan["body"][2][2] if b[0] == "p")
    assert by_text[other].paragraph_format.line_spacing is None
    assert not code_export_check.docx_plan_issue(doc, plan, "caseStudy")


def test_floors_match_the_pdf_renderer():
    assert all(f.size >= 11 and (f.lead is None or f.lead >= 1.25 * f.size) for f in docx_fit.BODY)
    assert all(f.size >= 9.5 for f in docx_fit.INDEX)
    huge = [("p", "word " * 3000)]
    assert docx_fit.Measure("Calibri").fit_body(huge, "mini", None) == docx_fit.BODY[-1]
