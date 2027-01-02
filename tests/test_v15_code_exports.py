"""Planned code and its forced-transition label survive both exports intact."""

import copy

import pytest

from portal import report_docx
from portal.pdf_engine import code_alignment, code_export_check as export, planner, report, verified_analysis
from tests.test_quality_gate import _make_render_input
from tests.test_v15_code_alignment import CASE, GOOD, GOOD_SPEC, INPUTS, sized, validate

D = dict(kind="caseStudy", input=CASE["topic"], notes="")


@pytest.fixture(scope="module")
def base():
    d = _make_render_input("caseStudy", "modern")
    return d, planner.build_offline_example(d)


def render(base, source, label):
    d, plan = base
    plan = copy.deepcopy(plan)
    name, chapter, blocks = plan["body"][1]
    prose = [b for b in blocks if b[0] in ("h", "p")][:2]
    block = planner._clean_code_snippet(source, label)
    plan["body"][1] = (name, chapter, prose + [block])
    return report.render(d, plan), report_docx.build(d, plan, None, "modern"), block


def test_aligned_example_and_label_reach_both_exports(base):
    label = code_alignment.label(validate(GOOD)["code"])
    pdf, docx, block = render(base, GOOD, label)
    assert export.pdf_issue(pdf, GOOD, label) == ""
    assert export.docx_issue(docx, GOOD, label) == ""


def test_code_at_every_limit_is_not_clipped(base):
    source = sized(lines=18, width=75)
    pdf, docx, _ = render(base, source, "Python · Illustrative implementation")
    assert export.pdf_issue(pdf, source) == ""
    assert export.docx_issue(docx, source) == ""
    # The checker notices a listing that lost its tail or the end of a line.
    cut = "\n".join(source.splitlines()[:-1])
    pdf, docx, _ = render(base, cut, "Python · Illustrative implementation")
    assert "lost 1 code line" in export.pdf_issue(pdf, source)
    assert export.docx_issue(docx, source)
    assert export.missing_lines(source, source[:-3]) == [source.splitlines()[-1]]


def test_recovered_example_reaches_both_exports(base):
    from portal.pdf_engine import academic_plan

    source = academic_plan.recover_code(INPUTS[6], None)
    label = code_alignment.label(code_alignment.annotate(dict(language="Python", source=source), None))
    pdf, docx, _ = render(base, source, label)
    assert export.pdf_issue(pdf, source, label) == "" and export.docx_issue(docx, source, label) == ""


def test_stated_conditions_pass_the_later_text_gates():
    from tests.test_v15_code_recovery import corrected_spec

    for spec in (GOOD_SPEC, corrected_spec()):
        assert verified_analysis.preflight(validate(GOOD, spec)["analysisSpec"], D) == ""
