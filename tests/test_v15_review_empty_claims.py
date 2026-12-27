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
