from portal.pdf_engine import independent_review


def review(claim):
    text = "The illustrative wall transfers heat by conduction under steady conditions."
    section = dict(id="s2.0", page=3, section="Analysis", chapter="Analysis", blocks={"2.1": text})
    answer = {"reviews": {"s2.0": {
        "verdict": "fail",
        "assessment": "The section needs to state the boundary conditions.",
        "claims": [dict(block="2.1", claim=claim, basis="illustrative")],
        "findings": [dict(
            block="2.1", severity="major", category="missing analysis",
            evidence=text, message="State the boundary conditions.",
        )],
    }}}
    return independent_review._validate_reviews(answer, {"s2.0": section}, {}, {}, None)


def test_prefixed_statement_identifier_preserves_reviewer_findings():
    accepted, errors = review("statement:2.1#1")
    assert not errors
    assert accepted["s2.0"]["verdict"] == "fail"
    assert accepted["s2.0"]["claims"][0]["claim"] == (
        "The illustrative wall transfers heat by conduction under steady conditions."
    )


def test_unknown_prefixed_statement_identifier_is_rejected():
    accepted, errors = review("statement:2.1#9")
    assert not accepted
    assert errors
