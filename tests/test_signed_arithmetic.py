from copy import deepcopy

import pytest
import pymupdf

from portal.pdf_engine.planner import build_offline_example
from portal.pdf_engine.quality_gate import (
    audit_pdf_bytes,
    check_inline_arithmetic,
    restore_generated_signs,
    validate_and_polish_plan,
)
from portal.pdf_engine.report import render, STYLES
from portal.pdf_engine.worked_examples import TOPICS
from tests.test_quality_gate import _make_render_input

BAD = "6.4 * -0.20 = 1.28"
GOOD = "6.4 * -0.20 = -1.28"


@pytest.mark.parametrize("style", STYLES)
def test_page_21_table_recovery(style):
    topic, pages = TOPICS["mini"]
    d = _make_render_input("mini", style, totalPages=pages, topicInput=topic)
    plan = build_offline_example(d)
    table = next(b for b in plan["body"][12][2] if b[0] == "table")
    table[1][0][1] = BAD
    with pytest.raises(ValueError, match="Arithmetic mismatch"):
        validate_and_polish_plan("mini", deepcopy(plan))
    broken = audit_pdf_bytes(
        render(d, plan), pages, kind="mini", style=style, plan=plan
    )
    assert any(
        "Page 21: Arithmetic mismatch" in err for err in broken["errors"]
    ), broken["errors"]
    expected = deepcopy(plan)
    next(b for b in expected["body"][12][2] if b[0] == "table")[1][0][1] = GOOD
    restore_generated_signs(plan)
    restore_generated_signs(plan)
    assert plan == expected
    validate_and_polish_plan("mini", plan)
    pdf = render(d, plan)
    qa = audit_pdf_bytes(
        pdf, pages, kind="mini", style=style, plan=plan, strict_fill=True
    )
    assert qa["ok"], qa["errors"]
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        assert GOOD in " ".join(doc[20].get_text().split())


def test_signed_terms_and_citations():
    assert not check_inline_arithmetic("x - 2 = 8")
    assert not check_inline_arithmetic("x - 2 * 3 = 6")
    assert not check_inline_arithmetic("−6.4 × −0.20 = 1.28")
    assert check_inline_arithmetic("−6.4 × −0.20 = − 1.28")
    assert not check_inline_arithmetic("6.4 × −0.20 = − 1.28")
    plan = dict(
        abstract=[("p", BAD + " [2].")],
        body=[
            (
                "Heading",
                "",
                [("eq", BAD), ("fig", "flow", BAD + ".", []), ("code", BAD)],
            )
        ],
    )
    restore_generated_signs(plan)
    assert plan["abstract"][0][1] == GOOD + " [2]."
    assert plan["body"][0][2] == [
        ("eq", GOOD),
        ("fig", "flow", GOOD + ".", []),
        ("code", BAD),
    ]


@pytest.mark.parametrize(
    "text", ["6.4 * -0.20 = 1.29", "6.4 * -0.20 = 1.28 + 2", "6.4 * -0.20 = 1.28e3"]
)
def test_no_speculative_rewrite(text):
    plan = dict(body=[("Heading", "", [("p", text)])])
    restore_generated_signs(plan)
    assert plan["body"][0][2][0][1] == text
