import asyncio
import copy
import math
from unittest.mock import AsyncMock

import pypdfium2 as pdfium
import pytest

from portal.pdf_engine import academic_plan, analysis_chain, evidence, independent_review, provenance, quality_gate
from portal.pdf_engine.claim_recovery import verify_generated
from tests.test_v15_academic import D, ENTRIES, PASSAGE, SECTIONS, passing_review, planning_answer, report_plan


POWER = {
    "type": "chain",
    "assumptions": "Steady flow and constant conversion efficiency.",
    "inputs": {
        "rho": {"value": 1025, "unit": "kg/m^3", "meaning": "water density"},
        "A": {"value": 314.16, "unit": "m^2", "meaning": "swept area"},
        "v": {"value": 2.5, "unit": "m/s", "meaning": "maximum flow speed"},
    },
    "steps": [
        {"symbol": "V", "label": "Instantaneous speed", "expression": "v * sin(1.0472)", "unit": "m/s"},
        {"symbol": "P", "label": "Power", "expression": "0.5 * rho * A * 0.42 * V**3", "unit": "W"},
    ],
}

PROBABILITY = {
    "type": "chain",
    "assumptions": "Illustrative independent events.",
    "inputs": {
        "a": {"value": 190, "unit": "1", "meaning": "true positive count"},
        "b": {"value": 1170, "unit": "1", "meaning": "positive count"},
    },
    "steps": [
        {"symbol": "PPV", "label": "Positive predictive value", "expression": "a / b", "unit": "1"},
        {"symbol": "Q", "label": "Complementary probability", "expression": "1 - PPV", "unit": "1"},
    ],
}


def test_large_calculated_values_retain_integer_precision():
    result = analysis_chain.solve(POWER)
    expected = 0.5 * 1025 * 314.16 * 0.42 * (2.5 * math.sin(1.0472)) ** 3
    assert result["table"]["rows"][-1][-1] == f"{expected:.0f} W"
    for paragraph in result["paragraphs"]:
        assert quality_gate.check_inline_arithmetic(paragraph) == []
    assert quality_gate.check_inline_arithmetic("1000 × 686.322 = 686290")
    assert analysis_chain.input_fmt(123456.75) == "123456.75"
    assert analysis_chain.fmt(-123456.7) == "-123457"


def verify_probability(text):
    plan = {"abstract": [], "body": [("Analysis", "", [("p", text)])], "refs": []}
    token = evidence.active.set({"analysisSpec": copy.deepcopy(PROBABILITY)})
    try:
        return provenance.verify_claims(plan, "", "")
    finally:
        evidence.active.reset(token)


@pytest.mark.parametrize("shown", ["16.2%", "16.24 percent"])
def test_verified_probability_can_be_expressed_as_percentage(shown):
    verify_probability(f"The illustrative positive predictive value is {shown}.")


@pytest.mark.parametrize("text", [
    "The illustrative positive predictive value is 18.2%.",
    "The illustrative positive predictive value is 16.28%.",
    "The population growth rate increased by 16.24%.",
])
def test_incorrect_or_unrelated_percentages_remain_unsupported(text):
    with pytest.raises(provenance.UnsupportedQuantity):
        verify_probability(text)


def test_claim_recovery_retries_only_invalid_replacements():
    plan = {
        "abstract": [],
        "body": [("Evaluation", "", [(
            "p", "The method reduced delays by 45%. The method reduced costs by 30%.",
        )])],
        "refs": [],
    }
    call = AsyncMock(side_effect=[
        {"replacements": [
            "Evaluating delays requires a comparison with usual practice.",
            "Evaluating costs requires a comparison [2].",
        ]},
        {"replacements": ["Evaluating costs requires a comparison of resource use."]},
    ])
    asyncio.run(verify_generated(plan, "", "", [], "", call))
    assert call.await_count == 2
    assert len(call.await_args_list[1].args[1]["items"]) == 1
    assert plan["body"][0][2][0][1] == (
        "Evaluating delays requires a comparison with usual practice. "
        "Evaluating costs requires a comparison of resource use."
    )


def test_review_retry_uses_indexed_report_statements():
    calls = []

    async def call(prompt, payload):
        calls.append(payload)
        answer = passing_review(payload)
        first = next(iter(answer["reviews"]))
        if len(calls) == 1:
            answer["reviews"][first]["claims"][0]["claim"] = PASSAGE
        else:
            for sid, section in payload["sections"].items():
                for claim in answer["reviews"][sid]["claims"]:
                    sid_statement = next(
                        key for key, value in section["statementIndex"].items()
                        if value["block"] == claim["block"]
                    )
                    claim["statement"] = sid_statement
                    claim.pop("claim")
        return answer

    plan = report_plan()
    reviews = asyncio.run(independent_review.review_sections(plan, D, call))
    assert len(calls) == 2
    assert len(reviews) == 3
    first = "s1.0"
    assert reviews[first]["claims"][0]["claim"] == plan["body"][0][2][1][1]

    inventory = independent_review.sections(plan, "caseStudy")
    answer = passing_review({"sections": inventory})
    answer["reviews"][first]["claims"][0]["statement"] = "99.99#1"
    accepted, errors = independent_review._validate_reviews(answer, inventory, {"1": ENTRIES[0]}, D, None)
    assert first not in accepted and errors

    answer = passing_review({"sections": inventory})
    answer["reviews"][first]["claims"][0].update(statement="1.1#1", quote="An invented supporting quotation.")
    accepted, _ = independent_review._validate_reviews(answer, inventory, {"1": ENTRIES[0]}, D, None)
    assert accepted[first]["verdict"] == "fail"


def test_probabilistic_software_requires_probability_analysis():
    code = {"language": "Python", "source": "values = [1, 2]\nassert len(values) == 2"}
    with pytest.raises(ValueError, match="probabilistic algorithm"):
        academic_plan.validate(
            planning_answer(code=code), SECTIONS, ENTRIES,
            "Randomized algorithms for membership testing", ["software"],
        )
    result = academic_plan.validate(
        planning_answer(PROBABILITY, code), SECTIONS, ENTRIES,
        "Randomized algorithms for membership testing", ["software"],
    )
    assert result["analysis"]["type"] == "chain"
    assert not academic_plan.needs_probability_analysis("Sorting algorithm", ["software"])
    assert not academic_plan.needs_probability_analysis("History of randomized algorithms", ["interpretive"])


@pytest.mark.parametrize("style", ["modern", "classic", "original"])
def test_flow_diagram_adapts_to_available_page_space(style):
    from tests.test_v10_upgrades import _make_render_input
    from portal.pdf_engine.database_example import build
    from portal.pdf_engine.quality_gate import validate_and_polish_plan
    from portal.pdf_engine.report import render

    plan = validate_and_polish_plan("mini", build())
    d = _make_render_input("mini", style=style)
    d["pages"] = 24
    d["title"] = plan["title"]
    pdf = render(d, plan)
    audit = quality_gate.audit_pdf_bytes(
        pdf, expected_pages=24, kind="mini", style=style, plan=plan, strict_fill=True,
    )
    assert audit["ok"], audit["errors"]
    assert audit["page_metrics"][8]["vertical_fill_pct"] >= 85
    doc = pdfium.PdfDocument(pdf)
    text = doc[8].get_textpage().get_text_range()
    for label in ("Define facts", "Derive dependencies", "Decompose relations", "Run acceptance checks"):
        assert label in " ".join(text.split())
    doc.close()
