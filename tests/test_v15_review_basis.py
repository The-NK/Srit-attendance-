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
