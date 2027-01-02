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


def test_malformed_review_statement_field_is_recovered():
    import pytest
    from portal.ai_provider import _parse_llm_json_lenient

    text = '{"reviews":{"s1.0":{"verdict":"fail","claims":[{"block":"1.0","claim":"statement":"1.0#2","basis":"published"}],"findings":[]}}}'
    parsed = _parse_llm_json_lenient(text)
    review = parsed["reviews"]["s1.0"]
    assert review["verdict"] == "fail"
    assert review["claims"][0] == {"block": "1.0", "statement": "1.0#2", "basis": "published"}
    with pytest.raises(ValueError):
        _parse_llm_json_lenient(text[:-8])

def _resolve(claim, blocks=None, code=()):
    blocks = blocks or {"2.1": "Heat crosses the wall by conduction. The wall has two layers."}
    section = dict(id="s2.0", page=3, section="Analysis", chapter="Analysis", blocks=blocks, codeBlocks=list(code))
    answer = {"reviews": {"s2.0": {
        "verdict": "pass", "assessment": "The section states standard heat transfer.",
        "claims": [dict({"basis": "foundational"}, **claim)], "findings": [],
    }}}
    return independent_review._validate_reviews(answer, {"s2.0": section}, {}, {}, None)


def test_unambiguous_statement_references_resolve_to_exact_text():
    one = {"2.1": "Heat crosses the wall by conduction."}
    accepted, errors = _resolve({"block": "2.1", "statement": "2.1"}, one)
    assert not errors and accepted["s2.0"]["claims"][0]["claim"] == one["2.1"]
    accepted, errors = _resolve({"block": "2.1", "statement": "The wall has two layers."})
    assert not errors and accepted["s2.0"]["claims"][0]["claim"] == "The wall has two layers."
    code = {"2.1": "x = 2\nassert x == 2"}
    accepted, errors = _resolve({"block": "2.1", "statement": "2.1#1", "basis": "computed"}, code, ["2.1"])
    assert not errors and accepted["s2.0"]["claims"][0]["claim"] == code["2.1"]


def test_ambiguous_or_foreign_statement_references_stay_rejected():
    for claim in ({"block": "2.1", "statement": "2.1"}, {"block": "2.1", "statement": "2.1#9"},
                  {"block": "2.1", "statement": "7.4"}, {"block": "2.1", "statement": "An invented sentence about walls."}):
        accepted, errors = _resolve(claim)
        assert not accepted and errors == ["s2.0: claim refers to an unknown report statement"]
    assert "block#number" in independent_review.review_retry_prompt(errors[0])

def _recover(extra, **row):
    section = dict(id="s2.0", page=3, section="Analysis", chapter="Analysis",
                   blocks={"2.1": "Heat crosses the wall by conduction. The wall has two layers."})
    good = {"block": "2.1", "statement": "2.1#1", "basis": "foundational"}
    review = dict({"verdict": "pass", "assessment": "The section states standard heat transfer.",
                   "claims": [good, dict({"block": "2.1", "statement": "2.1#9"}, **extra)], "findings": []}, **row)
    return independent_review._recover_omitted_citations({"reviews": {"s2.0": review}}, {"s2.0": section}, {}, {}, None)


def test_after_retries_no_unlocatable_claim_is_set_aside():
    assert not hasattr(independent_review, "_without_unresolved_claims")
    for basis in ("scope", "foundational", "proposed", "illustrative"):
        assert not _recover({"basis": basis})
    good = {"block": "2.1", "statement": "2.1#1", "basis": "scope"}
    assert len(_recover({}, claims=[good])["s2.0"]["claims"]) == 1
    assert not _recover({}, claims=[good, "not a claim record"])
    assert not _recover({"basis": "computed"})
    assert not _recover({"basis": "published", "citation": "4"})
    assert not _recover({"basis": "scope"}, verdict="fail")
    assert not _recover({}, claims=[{"block": "2.1", "statement": "2.1#9", "basis": "scope"}])