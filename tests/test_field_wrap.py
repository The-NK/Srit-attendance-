from copy import deepcopy
import re
import pymupdf
import pytest
from portal.pdf_engine.report import render, STYLES, FieldOverflow, fit, B
from portal.pdf_engine.planner import build_offline_example
from portal.pdf_engine.quality_gate import audit_pdf_bytes
from tests.test_quality_gate import _make_render_input

TITLE = "A sociotechnical architecture design for transparent coordination of field observations and independent survey verification"
CAPTION = "A sociotechnical architecture design for coordinating field observations, instrument calibration and independent verification of survey results."
HEADING = "Field observation procedures and independent verification of the elevation survey under practical measurement constraints"


def norm(s):
    return re.sub(r"\s+", "", s).casefold()


def fixture(kind, style, pages):
    from portal.pdf_engine.worked_examples import TOPICS

    d = _make_render_input(
        kind,
        style,
        totalPages=pages,
        topicInput=TOPICS[kind][0] if pages == 24 else "Trigonometry",
    )
    plan = build_offline_example(d)
    plan["title"] = TITLE
    found = set()
    for index, (title, chapter, blocks) in enumerate(plan["body"]):
        if index == (0 if kind == "mini" else 1):
            plan["body"][index] = (HEADING, chapter, blocks)
        for i, b in enumerate(blocks):
            if b[0] in found:
                continue
            if b[0] == "fig":
                blocks[i] = (*b[:2], CAPTION, *b[3:])
            elif b[0] == "table":
                blocks[i] = (*b[:3], CAPTION.replace("coordinating", "documenting"))
            else:
                continue
            found.add(b[0])
    if kind == "mini" and "table" not in found:
        for i, b in enumerate(plan["abstract"]):
            if b[0] == "table":
                plan["abstract"][i] = (
                    *b[:3],
                    CAPTION.replace("coordinating", "documenting"),
                )
    return d, plan


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize(
    "kind,pages",
    [("mini", 12), ("mini", 17), ("mini", 24), ("caseStudy", 9), ("seminar", 9)],
)
def test_wrapping(style, kind, pages):
    d, plan = fixture(kind, style, pages)
    original = deepcopy(plan)
    pdf = render(d, plan)
    assert plan == original
    qa = audit_pdf_bytes(
        pdf, pages, kind=kind, style=style, plan=plan, strict_fill=True
    )
    assert qa["ok"], qa["errors"]
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        assert len(doc) == pages
        text = [norm(pg.get_text()) for pg in doc]
        assert norm(TITLE) in text[0]
        assert any(norm(HEADING) in t for t in text[2:])
        assert any(norm(CAPTION) in t for t in text[2:])
        if kind == "mini":
            assert norm(HEADING) in text[6]
            n = 6 if pages == 12 else 7
            for caption in [CAPTION, CAPTION.replace("coordinating", "documenting")]:
                assert norm(caption) in text[n]
                targets = {
                    link["page"] for link in doc[n].get_links() if link["kind"] == 1
                }
                assert any(
                    norm(caption) in text[target] for target in targets if target != n
                )


def test_diagnostics():
    with pytest.raises(FieldOverflow) as exc:
        fit(CAPTION, "Ser", 10, B - 90, 7, field="figure list", page=7, style="modern")
    assert (
        exc.value.field,
        exc.value.page,
        exc.value.style,
        exc.value.available_width,
    ) == ("figure list", 7, "modern", B - 90)
