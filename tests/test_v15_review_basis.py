"""A cited claim without an explicit basis is reviewed as published, with full quotation checks."""

import pytest

from portal.pdf_engine import independent_review
from tests.test_v15_academic import D, PASSAGE, report_plan


def _validate(claim):
    plan = report_plan()
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    text = inventory[sid]["blocks"][block]
    review = dict(
        verdict="pass", assessment="The cited statement is reviewed.",
        claims=[dict(dict(block=block, claim=text), **claim)], findings=[],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    return sid, independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, D, analysis,
    )


@pytest.mark.parametrize("basis", [None, "", " Published "])
def test_cited_claim_without_usable_basis_is_published(basis):
    claim = dict(citation=1, quote=PASSAGE)
    if basis is not None:
        claim["basis"] = basis
    sid, (accepted, errors) = _validate(claim)
    assert not errors
    assert accepted[sid]["claims"][0]["basis"] == "published"


def test_inferred_published_claim_still_needs_a_supporting_quote():
    sid, (accepted, errors) = _validate(dict(citation=1, quote="A passage that the source never states."))
    assert not errors
    assert accepted[sid]["verdict"] == "fail"
    [finding] = accepted[sid]["findings"]
    assert (finding["severity"], finding["category"]) == ("major", "unsupported claim")


def test_uncited_claim_without_basis_is_rejected():
    _, (accepted, errors) = _validate({})
    assert errors and "invalid claim basis" in "; ".join(errors)


METHOD = (
    "The priority-based dispatcher begins its operation by ingesting an unsorted batch of tasks "
    "defined by numerical priorities, unique identifiers, and tool requirements."
)


def _method_review(text, heading="4.1 Operation of the Model"):
    section = dict(id="s7.0", page=15, section=heading, chapter="Operation and Analysis", blocks={"7.1": text})
    answer = {"reviews": {"s7.0": {
        "verdict": "pass",
        "assessment": "The section describes the report's own procedure.",
        "claims": [dict(block="7.1", claim=text, basis="computed")],
        "findings": [],
    }}}
    accepted, errors = independent_review._validate_reviews(
        answer, {"s7.0": section}, {}, {"notes": ""}, None, False,
    )
    assert not errors
    return accepted["s7.0"]


def test_method_sentence_mislabeled_as_computed_is_scope():
    result = _method_review(METHOD)
    assert result["verdict"] == "pass"
    assert result["claims"][0]["basis"] == "scope"
    assert result["claims"][0]["reviewerBasis"] == "computed"
    assert not result["findings"]


def test_method_section_result_still_needs_a_checked_calculation():
    text = "The dispatcher processed 100 tasks and recorded a completion rate of 92 percent."
    result = _method_review(text)
    assert result["verdict"] == "fail"
    assert result["findings"][0]["message"] == "No checked calculation or supplied data supports this result."


def test_saved_method_review_drops_the_false_calculation_finding():
    section = dict(
        id="s7.0", page=15, section="4.1 Operation of the Model",
        chapter="Operation and Analysis", blocks={"7.1": METHOD},
    )
    saved = {
        "verdict": "fail",
        "assessment": "Method.",
        "claims": [dict(block="7.1", claim=METHOD, basis="computed", supported=False)],
        "findings": [dict(
            block="7.1", severity="major", category="unsupported calculation",
            message="No checked calculation or supplied data supports this result.", evidence=METHOD,
        )],
    }
    refreshed = independent_review.refresh_saved_review(saved, {"notes": ""}, None, section, False)
    assert refreshed["verdict"] == "pass" and not refreshed["findings"]
    assert refreshed["claims"][0]["basis"] == "scope"
