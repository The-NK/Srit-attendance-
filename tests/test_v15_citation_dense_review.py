"""A section with more citations than the general claim allowance can still be reviewed completely."""

from portal.pdf_engine import independent_review
from tests.test_v15_academic import D, PASSAGE, report_plan


def _prompt():
    return " ".join(independent_review.REVIEW_PROMPT.split())


def test_prompt_does_not_cap_required_citation_records():
    prompt = _prompt()
    assert "up to six claims per section" not in prompt
    assert "one record for every citation listed in requiredCitations, however many there are" in prompt


def test_seven_citation_records_in_one_section_are_accepted():
    plan = report_plan()
    sentences = [f"Regional printers supplied books to market town number {i} [1]." for i in range(7)]
    plan["body"][0][2][1][1] = " ".join(sentences)
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    review = dict(
        verdict="pass", assessment="Each cited statement is reviewed.",
        claims=[
            dict(block=block, claim=s, basis="published", citation=1, quote=PASSAGE)
            for s in sentences
        ],
        findings=[],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    accepted, errors = independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, D, analysis,
    )
    assert not errors
    assert len(accepted[sid]["claims"]) == 7
