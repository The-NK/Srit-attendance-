"""Production export gates for code listings, and rechecks of saved plans."""

import copy
import io

import pytest
from docx import Document

from portal import report_docx
from portal.pdf_engine import academic_plan, analysis_chain, code_alignment, paired_export, planner, report
from portal.pdf_engine import code_export_check as export, quality_gate
from tests.test_quality_gate import _make_render_input
from tests.test_v15_circular_checks import circular_spec
from tests.test_v15_code_alignment import CASE, GOOD, validate
from tests.test_v15_preflight_lifecycle import flow  # noqa: F401

LABEL = "Python · external timer supplies the HALF-OPEN transition"


def with_code(plan, source=GOOD, label=LABEL):
    plan = copy.deepcopy(plan)
    name, chapter, blocks = plan["body"][1]
    plan["body"][1] = (name, chapter, [b for b in blocks if b[0] in ("h", "p")][:2] + [("code", source, label)])
    return plan


@pytest.fixture(scope="module")
def base():
    d = _make_render_input("caseStudy", "modern")
    return d, with_code(planner.build_offline_example(d))


def pdf_errors(pdf, plan):
    errors = []
    quality_gate._audit_plan_content(quality_gate._page_texts_and_geometry(pdf), plan, "caseStudy", errors)
    return errors


def drop_last_line(real):
    def build(*args):
        doc = Document(io.BytesIO(real(*args)))
        for p in doc.paragraphs:
            if p.runs and p.runs[0].font.name == "Consolas":
                p.runs[-1]._r.getparent().remove(p.runs[-1]._r)
        out = io.BytesIO()
        doc.save(out)
        return out.getvalue()
    return build


def test_pdf_audit_refuses_lost_code_and_lost_label(base, monkeypatch):
    d, plan = base
    assert pdf_errors(report.render(d, plan), plan) == []
    real = report.Report.code_block
    with monkeypatch.context() as m:
        m.setattr(report.Report, "code_block",
                  lambda self, y, s, label="", draw=True: real(self, y, s.rsplit("\n", 1)[0], label, draw))
        assert any("code block is missing" in e for e in pdf_errors(report.render(d, plan), plan))
    with monkeypatch.context() as m:
        m.setattr(report.Report, "code_block",
                  lambda self, y, s, label="", draw=True: real(self, y, s, "", draw))
        assert any("code label missing" in e for e in pdf_errors(report.render(d, plan), plan))


def test_hyphen_ending_a_code_line_is_not_lost(base):
    d, plan = base
    plan = with_code(plan, "x = 1  # half-\ny = 2\nassert x + y == 3")
    pages = quality_gate._page_texts_and_geometry(report.render(d, plan))
    errors = []
    quality_gate._audit_glyphs(pages, errors)
    quality_gate._audit_plan_content(pages, plan, "caseStudy", errors)
    assert errors == []


@pytest.mark.parametrize("kind", ["caseStudy", "mini", "seminar"])
def test_word_gate_accepts_intact_listings_in_every_style(kind):
    d = _make_render_input(kind, "modern")
    wide = "def f(x):\n\treturn x  # " + "long " * 30 + "\n\nassert f(1) == 1"
    plan = with_code(planner.build_offline_example(d), wide)
    if kind == "mini":
        plan["abstract"] = list(plan["abstract"]) + [("code", GOOD, LABEL)]
    for style in report.STYLES:
        assert paired_export.checked_word({"input": d, "plan": plan, "template": None}, style)


def test_word_gate_refuses_a_clipped_listing(base, monkeypatch):
    d, plan = base
    snapshot = {"input": d, "plan": plan, "template": None}
    doc = Document(io.BytesIO(report_docx.build(d, plan, None, "modern")))
    assert export.docx_plan_issue(doc, plan, "caseStudy") == ""
    assert "label" in export.docx_plan_issue(doc, with_code(plan, label="Another label"), "caseStudy")
    monkeypatch.setattr(report_docx, "build", drop_last_line(report_docx.build))
    with pytest.raises(ValueError, match="lost or altered"):
        paired_export.prepare(snapshot, ["modern"])


def test_clipped_listing_is_not_published(flow, monkeypatch):
    async def add(plan):
        plan["body"][0][2].append(["code", GOOD, LABEL])
    flow.review_hook = add
    with monkeypatch.context() as m:
        m.setattr(report_docx, "build", drop_last_line(report_docx.build))
        failed = flow.generate()
    assert failed.status_code == 503 and "WORD_EXPORT_FAILED" in failed.text
    assert not flow.published()
    assert flow.generate().status_code == 200


# ------------------------------------------------------------------ saved plans and other forced transitions

def test_saved_plan_with_a_circular_check_is_rebuilt():
    saved = validate(GOOD)
    args = (CASE["topic"], CASE["disciplines"])
    assert academic_plan.saved_plan_issue(saved, *args) == ""
    spec = circular_spec()
    stale = dict(saved, analysisSpec=spec, analysis=analysis_chain.solve(spec))
    assert "no independent verification" in academic_plan.saved_plan_issue(stale, *args)


def test_saved_code_without_a_note_gains_one():
    old = {"language": "Python", "source": GOOD, "status": "executed"}
    new = code_alignment.annotate(dict(old), None)
    assert "note" not in old and code_alignment.label(new) == LABEL


def test_forced_transitions_in_other_forms():
    pair = ("def step(ok, st):\n    if st['s'] == 'HALF': st['s'] = 'CLOSED'\n"
            "    elif not ok: st['s'] = 'OPEN'\n    return st['s']\nst = {'s': 'CLOSED', 'n': 0}\n"
            "assert step(False, st) == 'OPEN'\nst['s'], st['n'] = 'HALF', 0\nassert step(True, st) == 'CLOSED'")
    assert code_alignment.forced(pair) == (("OPEN", "HALF"),)
    pure = ("def step(s, ok):\n    if s == 'HALF': return 'CLOSED' if ok else 'OPEN'\n"
            "    if s == 'OPEN': return 'OPEN'\n    return 'CLOSED' if ok else 'OPEN'\ns = 'CLOSED'\n"
            "s = step(s, False)\nassert s == 'OPEN'\ns = 'HALF'\nassert step(s, True) == 'CLOSED'")
    assert code_alignment.forced(pure) == (("OPEN", "HALF"),)
    # Choosing another input for a plain function is not a forced transition.
    plain = "def cost(kind):\n    return 2 if kind == 'air' else 1\nk = 'sea'\nassert cost(k) == 1\nk = 'air'\nassert cost(k) == 2"
    assert code_alignment.forced(plain) == ()
