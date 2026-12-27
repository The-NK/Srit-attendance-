import pytest
from portal.pdf_engine.planner import build_offline_example
from portal.pdf_engine.quality_gate import audit_pdf_bytes, score_pdf_v10
from portal.pdf_engine.report import PageOverflow, render
from tests.test_quality_gate import _make_render_input


def crowded_page(style):
    data = _make_render_input("mini", style, totalPages=12, topicInput="Trigonometry")
    plan = build_offline_example(data)
    blocks = plan["body"][0][2]
    additions = iter([
        "The sight line must remain clear of nearby obstacles. The observer must also identify the correct base point.",
        "These names depend on which acute angle the surveyor selects. Switching angles swaps the opposite and adjacent sides.",
        "Each reciprocal exists only where its denominator is nonzero. This matters when the sight line approaches the vertical.",
        "A sloping tape reading cannot directly replace a horizontal distance. Doing so would bias the estimated height upward.",
        "A second observation from a different station provides an independent check. Disagreement warrants reviewing the field notes.",
    ])
    for i, block in enumerate(blocks):
        if block[0] == "p":
            blocks[i] = ("p", block[1] + " " + next(additions))
    return data, plan


@pytest.mark.parametrize("style", ["modern", "classic", "original"])
def test_crowded_mini_page_preserves_all_prose(style):
    data, plan = crowded_page(style)
    pdf = render(data, plan)
    audit = audit_pdf_bytes(pdf, 12, kind="mini", style=style, plan=plan, strict_fill=True)
    assert audit["ok"], audit["errors"]
    assert not audit["warnings"]
    assert score_pdf_v10(pdf, audit=audit)["average"] == 10


def test_impossible_layout_reports_measured_reduction():
    data, plan = crowded_page("modern")
    blocks = plan["body"][0][2]
    blocks.append(("p", "A separate observation checks the sight line. " * 55))
    with pytest.raises(PageOverflow, match="page 8") as error:
        render(data, plan)
    assert 0 < error.value.prose_ratio < 0.85
