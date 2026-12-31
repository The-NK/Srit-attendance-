"""A passing section review with no claims is rejected, and the retry explains what to return."""

from portal.pdf_engine import independent_review as review

SECTION = {
    "id": "s1.0", "page": 1, "section": "Overview", "chapter": "Introduction",
    "blocks": {"1.0": "Lighthouses guided ships past hazardous coasts before radio navigation existed."},
}


def test_empty_pass_review_is_not_accepted():
    answer = {"reviews": {"s1.0": {
        "verdict": "pass", "assessment": "The overview is clear and accurate.", "claims": [], "findings": [],
    }}}
    accepted, errors = review._validate_reviews(answer, {"s1.0": SECTION}, [], {}, None)
    assert accepted == {}
    assert errors == ["s1.0: no claim was reviewed"]


def _foundational(statement):
    return {"block": "1.0", "statement": statement, "basis": "foundational", "citation": None, "quote": ""}


def test_passing_review_without_findings_key_reports_no_findings():
    answer = {"reviews": {"s1.0": {
        "verdict": "pass", "assessment": "The overview states standard maritime history.",
        "claims": [_foundational("1.0#1")],
    }}}
    accepted, errors = review._validate_reviews(answer, {"s1.0": SECTION}, [], {}, None)
    assert errors == []
    assert accepted["s1.0"]["verdict"] == "pass"


def test_failing_review_or_empty_review_still_needs_findings_list():
    for row in (
        {"verdict": "fail", "assessment": "The overview is unsupported.", "claims": [_foundational("1.0#1")]},
        {"verdict": "pass", "assessment": "The overview is clear and accurate.", "claims": []},
    ):
        accepted, errors = review._validate_reviews({"reviews": {"s1.0": row}}, {"s1.0": SECTION}, [], {}, None)
        assert accepted == {}
        assert errors == ["s1.0: missing findings list; return [] when there are none"]


def test_section_prefixed_statement_ids_resolve_only_to_existing_statements():
    answer = {"reviews": {"s1.0": {
        "verdict": "pass", "assessment": "The overview states standard maritime history.",
        "claims": [_foundational("s1.0#1")], "findings": [],
    }}}
    accepted, errors = review._validate_reviews(answer, {"s1.0": SECTION}, [], {}, None)
    assert errors == []
    answer["reviews"]["s1.0"]["claims"] = [_foundational("s1.0#7")]
    accepted, errors = review._validate_reviews(answer, {"s1.0": SECTION}, [], {}, None)
    assert accepted == {}
    assert errors == ["s1.0: claim refers to an unknown report statement"]


def test_retry_prompt_explains_how_to_review_sections_without_claims():
    prompt = review.review_retry_prompt("s1.0: no claim was reviewed; s2.0: no claim was reviewed")
    assert prompt.startswith(review.REVIEW_PROMPT)
    assert "An empty claims list is not a review" in prompt
    assert "scope for the report's own aims" in prompt


def test_retry_prompt_omits_empty_claim_guidance_for_other_problems():
    prompt = review.review_retry_prompt("s1.0: citation review missing for block 1.0: 1")
    assert "An empty claims list" not in prompt
    assert "citation review missing" in prompt
    assert review.review_retry_prompt("") == review.REVIEW_PROMPT
