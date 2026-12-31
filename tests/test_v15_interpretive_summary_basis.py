"""Qualitative conclusions of interpretive reports are not treated as unverified calculations."""

import pytest

from portal.pdf_engine import independent_review

SYNTHESIS = (
    "The evidence reviewed in this seminar suggests that cheaper print shifted religious debate "
    "from clerical circles to urban readers, although rural literacy changed slowly."
)


def review(text, basis, section_name="Conclusion", interpretive=True, analysis=None):
    section = dict(id="s5.0", page=9, section=section_name, chapter=section_name, blocks={"5.0": text})
    answer = {"reviews": {"s5.0": {
        "verdict": "pass",
        "assessment": "The section summarizes the argument developed in the body.",
        "claims": [dict(block="5.0", claim=text, basis=basis)],
        "findings": [],
    }}}
    accepted, errors = independent_review._validate_reviews(
        answer, {"s5.0": section}, {}, {"notes": ""}, analysis, interpretive,
    )
    assert not errors
    return accepted["s5.0"]


@pytest.mark.parametrize("basis", ["computed", "user-supplied"])
@pytest.mark.parametrize("section_name", ["Conclusion", "Synthesis and Conclusion", "Abstract"])
def test_interpretive_summary_restating_the_argument_passes(basis, section_name):
    result = review(SYNTHESIS, basis, section_name)
    assert result["verdict"] == "pass"
    assert result["claims"][0]["basis"] == "scope"
    assert result["claims"][0]["reviewerBasis"] == basis


def test_dates_do_not_make_a_summary_quantitative():
    text = "By the 1520s, printed pamphlets had made the Reformation debate a public argument."
    assert review(text, "computed")["verdict"] == "pass"


@pytest.mark.parametrize("text", [
    "Print runs rose by 40 percent, which shifted religious debate to urban readers.",
    "Our survey results show that readers preferred vernacular pamphlets.",
])
def test_quantities_and_student_evidence_still_need_support(text):
    result = review(text, "computed")
    assert result["verdict"] == "fail"
    assert result["findings"][0]["severity"] == "major"


def test_body_sections_still_need_evidence():
    assert review(SYNTHESIS, "computed", section_name="Printers and Religious Institutions")["verdict"] == "fail"


def test_quantitative_reports_without_analysis_still_fail():
    assert review(SYNTHESIS, "computed", interpretive=False)["verdict"] == "fail"


def test_saved_reviews_are_refreshed_with_the_current_rule():
    section = dict(id="s5.0", page=9, section="Conclusion", chapter="Conclusion", blocks={"5.0": SYNTHESIS})
    saved = {
        "verdict": "fail",
        "assessment": "Summary.",
        "claims": [dict(block="5.0", claim=SYNTHESIS, basis="computed", supported=False)],
        "findings": [dict(
            block="5.0", severity="major", category="unsupported calculation",
            message="No checked calculation or supplied data supports this result.", evidence=SYNTHESIS,
        )],
    }
    refreshed = independent_review.refresh_saved_review(saved, {"notes": ""}, None, section, True)
    assert refreshed["verdict"] == "pass" and not refreshed["findings"]
    unchanged = independent_review.refresh_saved_review(saved, {"notes": ""}, None, section, False)
    assert unchanged["verdict"] == "fail"
