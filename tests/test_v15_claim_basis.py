"""Reviewer claim bases are reconciled with the student's actual inputs."""

import pytest

from portal.pdf_engine import independent_review

ANALYSIS = {"type": "chain", "steps": [{"symbol": "Q", "value": 120.0}]}


def review(text, basis, notes="", analysis=ANALYSIS):
    section = dict(id="s6.0", page=14, section="Conclusion", chapter="Conclusion", blocks={"6.0": text})
    answer = {"reviews": {"s6.0": {
        "verdict": "pass",
        "assessment": "The conclusion summarizes the analysis.",
        "claims": [dict(block="6.0", claim=text, basis=basis)],
        "findings": [],
    }}}
    accepted, errors = independent_review._validate_reviews(
        answer, {"s6.0": section}, {}, {"notes": notes}, analysis,
    )
    assert not errors
    return accepted["s6.0"]


@pytest.mark.parametrize("text", [
    "This mini project investigates steady-state, one-dimensional heat transfer within composite building envelopes.",
    "This investigation establishes an analytical framework for modeling heat transfer through layered walls.",
])
def test_title_only_scope_statements_are_not_student_data(text):
    result = review(text, "user-supplied")
    assert result["verdict"] == "pass"
    assert result["claims"][0]["basis"] == "scope"
    assert result["claims"][0]["reviewerBasis"] == "user-supplied"


def test_title_only_result_must_come_from_verified_analysis():
    text = "Sensitivity analysis indicates that thicker insulation gives diminishing reductions in heat loss."
    assert review(text, "user-supplied")["verdict"] == "pass"
    unsupported = review(text, "user-supplied", analysis=None)
    assert unsupported["verdict"] == "fail"
    assert unsupported["findings"][0]["severity"] == "major"


@pytest.mark.parametrize("text", [
    "The student's measurements show that the wall loses 120 W.",
    "Our survey results confirm that residents prefer thicker insulation.",
    "We measured a surface temperature of 18 degrees on the inner face.",
    "Field data collected for this report show lower heat loss.",
])
def test_fabricated_student_evidence_remains_blocking(text):
    result = review(text, "user-supplied")
    assert result["verdict"] == "fail"
    assert "no student notes were supplied" in result["findings"][0]["message"]


def test_scope_statement_with_numbers_needs_analysis():
    text = "This report shows that insulation reduces heat loss by 63 percent."
    assert review(text, "user-supplied", analysis=None)["verdict"] == "fail"


def test_supplied_notes_allow_user_supplied_basis():
    text = "The supplied wall measurements give a total thermal resistance of 2.5 m²K/W."
    assert review(text, "user-supplied", notes="Wall resistance 2.5 m2K/W")["verdict"] == "pass"
