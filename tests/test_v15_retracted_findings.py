"""A review finding that concludes the statement is correct is not a defect."""

import pytest

from portal.pdf_engine.independent_review import _retracted


@pytest.mark.parametrize("message", [
    "Halving the wavelength doubles the photon energy, which follows from E = hc/λ. Is there an error? "
    "The statement is actually technically correct.",
    "The stated flow rate follows from Q = A × v. There is no error.",
    "Doubling the mass doubles the weight. This is correct.",
])
def test_self_retracted_findings_are_detected(message):
    assert _retracted(message)


def test_review_with_a_retracted_finding_is_sent_back():
    from portal.pdf_engine import independent_review
    from tests.test_v15_academic import D, ENTRIES, passing_review, report_plan

    inventory = independent_review.sections(report_plan(), "caseStudy")
    answer = passing_review({"sections": inventory})
    first = next(iter(answer["reviews"]))
    block = next(iter(inventory[first]["blocks"]))
    answer["reviews"][first]["verdict"] = "fail"
    answer["reviews"][first]["findings"] = [dict(
        block=block, severity="major", category="technical accuracy", evidence="the stated relation",
        message="The relation gives the stated value. The statement is actually technically correct.",
    )]
    accepted, errors = independent_review._validate_reviews(answer, inventory, {"1": ENTRIES[0]}, D, None)
    assert first not in accepted
    assert any("concludes that the statement is correct" in e for e in errors)


def test_technical_verdict_that_retracts_itself_is_not_a_finding():
    import asyncio

    from portal.pdf_engine import independent_review
    from tests.test_v15_academic import D, report_plan

    plan = report_plan()

    async def call(prompt, payload):
        reason = (
            "Doubling L doubles M, which is mathematically correct. Is there an error? "
            "The statement is actually technically correct."
        )
        return {"results": [
            dict(id=s["id"], correct=False, evidence=s["text"], reason=reason if i == 0 else "The rate is wrong.")
            for i, s in enumerate(payload["statements"])
        ]}

    findings = asyncio.run(independent_review.technical_findings(plan, D, call))
    assert len(findings) == 2
    assert all(f["message"] == "The rate is wrong." for f in findings)


@pytest.mark.parametrize("message", [
    "The small-angle formula is valid only below about 10 degrees, so the claim is overstated.",
    "The derivation is correct, but the cited source does not report this value.",
    "The stated result is not correct: halving the wavelength doubles the energy.",
    "Only the first equation is correct.",
    "The rate is correct for laminar flow; the section applies it to turbulent flow.",
    "The claim is incorrect.",
])
def test_genuine_findings_are_kept(message):
    assert not _retracted(message)
