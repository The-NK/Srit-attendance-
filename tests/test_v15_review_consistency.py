import asyncio

import pytest

from portal.pdf_engine import academic_plan, independent_review
from tests.test_v15_academic import D, ENTRIES, passing_review, report_plan


def review_inventory(plan):
    inventory = independent_review.sections(plan, D["kind"])
    return inventory, passing_review({"sections": inventory})


def test_planning_chapter_follows_subject_discipline():
    original = ["Introduction", "Literature Review", "Trigonometric Models in Engineering", "Operation and Analysis"]
    assert academic_plan.planning_chapters("mini", "Tidal stream turbines", original, ["quantitative"])[2] == (
        "Principles and Mathematical Analysis"
    )
    assert academic_plan.planning_chapters("mini", "Graph algorithms", original, ["software"])[2] == (
        "System Design and Implementation"
    )
    assert academic_plan.planning_chapters("mini", "Trigonometry in surveying", original, ["quantitative"]) == original
    assert academic_plan.planning_chapters("caseStudy", "Tidal stream turbines", original, ["quantitative"]) == original
    assert original[2] == "Trigonometric Models in Engineering"


@pytest.mark.parametrize("identifier,valid", [
    ("2.1#1", True),
    ("2.1#99", False),
    ("1.1#1", False),
])
def test_reviewer_statement_identifier_in_claim_field(identifier, valid):
    inventory, answer = review_inventory(report_plan())
    sid = "s2.0"
    answer["reviews"][sid]["claims"][0]["claim"] = identifier
    accepted, errors = independent_review._validate_reviews(
        answer, {sid: inventory[sid]}, {"1": ENTRIES[0]}, D, None,
    )
    if valid:
        assert not errors
        assert accepted[sid]["claims"][0]["claim"] == inventory[sid]["blocks"]["2.1"]
    else:
        assert sid not in accepted and errors


@pytest.mark.parametrize("message,severity", [
    ("The source abstract does not explicitly confirm that these sites are the most viable.", "major"),
    ("The cited passage does not support this conclusion.", "major"),
    ("The sentence would read more smoothly with shorter wording.", "minor"),
])
def test_reported_lack_of_source_support_blocks_acceptance(message, severity):
    inventory, answer = review_inventory(report_plan())
    sid = "s1.0"
    answer["reviews"][sid]["findings"] = [dict(
        block="1.1", severity="minor", category="citation",
        evidence="European printers distributed books", message=message,
    )]
    accepted, errors = independent_review._validate_reviews(
        answer, {sid: inventory[sid]}, {"1": ENTRIES[0]}, D, None,
    )
    assert not errors
    assert accepted[sid]["findings"][0]["severity"] == severity
    assert accepted[sid]["verdict"] == ("fail" if severity == "major" else "pass")


def test_mismatched_specialized_heading_is_repaired_without_changing_prose():
    plan = report_plan()
    plan["body"][1][2][0][1] = "2.1 Trigonometric Models"
    original = plan["body"][1][2][1][1]
    repairs = []

    async def call(prompt, payload):
        if prompt == independent_review.REPAIR_PROMPT:
            repairs.append(payload["blocks"])
            return {"changes": {"2.0": "2.1 Latin and Vernacular Readership"}}
        return passing_review(payload)

    result, review = asyncio.run(independent_review.enforce(plan, D, call))
    assert repairs == [{"2.0": "2.1 Trigonometric Models"}]
    assert result["body"][1][2][0][1] == "2.1 Latin and Vernacular Readership"
    assert result["body"][1][2][1][1] == original
    assert review["status"] == "passed"
