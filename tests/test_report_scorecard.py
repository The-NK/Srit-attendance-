import copy
import io

from reportlab.pdfgen.canvas import Canvas

from portal.pdf_engine.planner import build_offline_example
from portal.pdf_engine.quality_gate import audit_pdf_bytes
from portal.pdf_engine.report import render
from portal.pdf_engine.scorecard import LABELS, assess
from tests.test_quality_gate import _make_render_input


def test_layout_only_does_not_award_academic_scores():
    out = io.BytesIO()
    c = Canvas(out)
    c.drawString(72, 720, "A neatly printed page.")
    c.save()
    audit = dict(ok=True, pages=1, errors=[], warnings=[], bodyPages=[1],
                 page_metrics=[dict(page=1, body=True, vertical_fill_pct=92,
                                    band_coverage_pct=80, largest_internal_gap_pt=10)])
    card = assess(out.getvalue(), audit=audit)
    assert list(card["scores"]) == list(LABELS)
    for name in ("academic_presentation", "diagrams_and_charts", "numerical_accuracy",
                 "technical_depth", "research_and_references"):
        assert card["scores"][name] is None
        assert card["categories"][name]["status"] == "unassessed"
    assert card["academicPass"] is None


def test_content_changes_affect_independent_categories():
    d = _make_render_input("caseStudy", style="modern")
    plan = build_offline_example(d)
    pdf = render(d, plan)
    audit = audit_pdf_bytes(pdf, kind=d["kind"], style="modern", plan=plan, strict_fill=True)
    good = assess(pdf, kind=d["kind"], plan=plan, audit=audit)
    assert all(v is None or v < 10 for v in good["scores"].values())

    bad = copy.deepcopy(plan)
    bad["body"][-1][2].append(["p", "The calculated value is 3 × 4 = 15 [99]."])
    bad["refs"] = []
    changed = assess(pdf, kind=d["kind"], plan=bad, audit=audit)
    assert changed["scores"]["numerical_accuracy"] < good["scores"]["numerical_accuracy"]
    assert changed["scores"]["research_and_references"] == 0
    assert changed["scores"]["page_utilization"] == good["scores"]["page_utilization"]
    assert changed["scores"]["typography_and_alignment"] == good["scores"]["typography_and_alignment"]


def test_qualitative_report_does_not_require_numbers():
    from portal.pdf_engine import evidence

    d = dict(input="Competing interpretations of the abolition of the Corn Laws", kind="seminar")
    plan = dict(title=d["input"], body=[
        ("Conclusion", "", [["p", "Historians offer competing interpretations because the surviving accounts reflect different interests."]])
    ], refs=[])
    plan["evidenceLedger"] = evidence.build_ledger(plan, d)
    out = io.BytesIO()
    c = Canvas(out)
    c.drawString(72, 720, "Qualitative discussion.")
    c.save()
    audit = dict(ok=True, pages=1, errors=[], warnings=[], bodyPages=[], page_metrics=[])
    card = assess(out.getvalue(), kind="seminar", plan=plan, audit=audit)
    assert card["categories"]["numerical_accuracy"]["status"] == "not-applicable"
