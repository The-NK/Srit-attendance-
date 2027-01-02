"""Section-review integrity: addressable content, snapshot binding and item-level retries."""

import asyncio
import copy

import pytest

from portal.pdf_engine import entailment, evidence, independent_review as review, review_integrity as ri
from tests.test_review_partial_claims import D, DUST, FIRST, HEAT, SECOND, glacier_plan

CODE = "def double(x):\n    return x * 2\nassert double(2) == 4"
A = "Heat crosses the wall by conduction."
B = "The wall has two brick layers [1]."
C = "Mortar joins the bricks in courses."
SECTION = dict(id="s3.0", page=4, section="Overview", chapter="Overview", codeBlocks=["3.3"], blocks={
    "3.1": f"{A} {B}", "3.2": C, "3.3": CODE,
    "3.4": {"title": "Wall parameters used here", "rows": [["Parameter", "Value"], ["Wall thickness", "200 mm"]]},
})


def row(*claims, findings=(), verdict="pass"):
    return dict(verdict=verdict, assessment="The section addresses its heading.",
                claims=list(claims), findings=list(findings))


def validate(*claims, section=SECTION, **kw):
    return review._validate_reviews({"reviews": {"s3.0": row(*claims, **kw)}}, {"s3.0": section}, {}, {}, None)


def claim(statement, **kw):
    return dict({"statement": statement, "basis": "foundational"}, **kw)


def test_every_block_kind_is_addressable():
    index = review._statement_index(SECTION)
    assert index["3.3#1"] == dict(block="3.3", text=CODE, kind="code")
    assert index["3.4#1"]["text"] == "Parameter | Value"
    assert index["3.4#2"]["text"] == "Wall thickness | 200 mm"
    assert {e["block"] for e in index.values()} == set(SECTION["blocks"])


@pytest.mark.parametrize("basis", ["published", "computed", "user-supplied", "foundational", None])
@pytest.mark.parametrize("ref", ["3.3#1", "3.3#4", "3.3"])
def test_code_claims_raise_no_spurious_finding(basis, ref):
    accepted, errors = validate(claim("3.1#1", basis="scope"), claim(ref, basis=basis, citation="1"),
                                section=dict(SECTION, blocks={"3.1": A, "3.3": CODE}))
    assert not errors and accepted["s3.0"]["verdict"] == "pass"
    assert accepted["s3.0"]["claims"][1]["claim"] == CODE


def test_reviewer_findings_on_code_still_block():
    finding = dict(block="3.3", severity="major", category="code", evidence="3.3#1", message="Wrong result.")
    accepted, _ = validate(claim("3.3#1"), findings=[finding], verdict="fail", section=PLAIN)
    assert accepted["s3.0"]["verdict"] == "fail" and accepted["s3.0"]["findings"][0]["evidence"] == CODE


PLAIN = dict(SECTION, blocks={"3.1": f"{A} {C}", "3.2": "Roofs shed rain water quickly.",
                              "3.3": CODE, "3.4": SECTION["blocks"]["3.4"]})


@pytest.mark.parametrize("ref,expected", [
    ("3.1#2", C), ("`3.1#2`", C), ("statementIndex 3.1#2", C), ("3.1 # 2", C),
    (f"3.1#2: {C}", C), ("3.2", "Roofs shed rain water quickly."), ("s3.2_st1", "Roofs shed rain water quickly."),
    ("Wall thickness 200 mm", "Wall thickness | 200 mm"), ("Wall parameters used here", "Wall parameters used here"),
])
def test_unambiguous_references_resolve(ref, expected):
    block = "3.4" if ref[0] in "TW" else ""
    accepted, errors = validate(claim(ref, block=block), section=PLAIN)
    assert not errors and accepted["s3.0"]["claims"][0]["claim"] == expected


@pytest.mark.parametrize("ref", [
    "3.1", "3.1#3", "3.4#9", "9.9#1", "s3.1_st1", "statementIndex 3.1.0", f"3.1#2: {A}", "first",
    "An invented sentence about walls.", {"id": "3.1#1"},
])
def test_ambiguous_or_unknown_references_are_rejected(ref):
    accepted, errors = validate(claim(ref), section=PLAIN)
    assert not accepted and errors == [f"s3.0: {review._UNKNOWN_STATEMENT}"]


def test_repeated_excerpt_is_ambiguous():
    section = dict(PLAIN, blocks={"3.1": f"{A} {A}"})
    assert validate(claim(A, block="3.1"), section=section)[1]


def test_identical_duplicates_collapse_and_conflicts_still_block():
    accepted, _ = validate(claim("3.1#1"), claim("3.1#1"), dict(block="3.1", claim=A, basis="foundational"),
                           section=PLAIN)
    assert len(accepted["s3.0"]["claims"]) == 1
    bad = claim("3.1#1", basis="published", citation="1", quote="Nothing supports this at all.")
    accepted, _ = validate(claim("3.1#1"), bad, bad, section=PLAIN)
    assert accepted["s3.0"]["verdict"] == "fail" and len(accepted["s3.0"]["findings"]) == 1


def test_claim_ids_are_stable_and_unique():
    index = review._statement_index(PLAIN)
    one = dict(block="3.1", claim=A, basis="scope", supported=True)
    two = dict(one, basis="published", citation="1")
    first = ri.identify(dict(claims=[one, two, one]), index)["claims"]
    assert len({c["claimId"] for c in first}) == 3 and first[0]["statementId"] == "3.1#1"
    moved = ri.identify(dict(claims=[dict(one, block="5.0")]), {"5.0#1": dict(block="5.0", text=A)})
    assert moved["claims"][0]["claimId"] == first[0]["claimId"]


def test_binding_accepts_own_snapshot_and_refuses_others():
    answer = {"reviews": {"s3.0": row(claim("3.1#1@aaaa1111"))}}
    out, errors = ri.unbind(answer, "aaaa1111", strict=True)
    assert not errors and out["reviews"]["s3.0"]["claims"][0]["statement"] == "3.1#1"
    assert ri.unbind(answer, "bbbb2222")[1] == {"s3.0": ri.STALE}
    bare = {"reviews": {"s3.0": row(claim("3.1#1"))}}
    assert ri.unbind(bare, "aaaa1111", strict=True)[1] == {"s3.0": ri.UNBOUND}
    assert not ri.unbind(dict(bare, snapshot="aaaa1111"), "aaaa1111", strict=True)[1]
    assert ri.unbind(dict(bare, snapshot="bbbb2222"), "aaaa1111")[1] == {"s3.0": ri.STALE}


def plain_plan(text=f"{A} {C}"):
    plan = {"title": "Walls", "abstract": [], "refs": [],
            "body": [["Walls", "", [["h", "Walls"], ["p", text], ["p", "Roofs shed rain water quickly."]]]]}
    plan["evidenceContract"] = evidence.seal({"academicVersion": 15, "disciplines": ["quantitative"]})
    return plan


W = {"kind": "caseStudy", "input": "Walls", "notes": ""}


def scripted(*steps):
    calls = []

    async def call(prompt, payload):
        calls.append((prompt, copy.deepcopy(payload)))
        sid, section = next(iter(payload["sections"].items()))
        out = steps[min(len(calls), len(steps)) - 1](section)
        return {"snapshot": payload["snapshot"], "reviews": {sid: out}}
    return call, calls


def test_stale_response_from_another_candidate_is_refused():
    saved = {}

    async def first(prompt, payload):
        if "statementIndex" not in payload["sections"]["s1.0"]:
            return {"reviews": {"s1.0": row(claim("1.1#9"))}}
        key = next(iter(payload["sections"]["s1.0"]["statementIndex"]))
        saved["answer"] = {"reviews": {"s1.0": row(claim(key))}}
        return copy.deepcopy(saved["answer"])

    assert asyncio.run(review.review_sections(plain_plan(), W, first))["s1.0"]["verdict"] == "pass"

    async def replay(prompt, payload):
        return copy.deepcopy(saved["answer"])

    with pytest.raises(review.RecoverableAcademicError, match=ri.STALE):
        asyncio.run(review.review_sections(plain_plan("Stone walls store heat through the day."), W, replay))


def test_live_path_requires_binding(monkeypatch):
    async def skip(*a, **k):
        return None
    monkeypatch.setattr(entailment, "judge_plan", skip)

    async def bare(prompt, payload):
        return {"reviews": {"s1.0": row(claim("1.1#1"))}}

    async def tagged(prompt, payload):
        return {"reviews": {"s1.0": row(claim(next(iter(payload["sections"]["s1.0"]["statementIndex"]))))}}

    with entailment.scope({"entailment": entailment.VERSION}):
        with pytest.raises(review.RecoverableAcademicError, match=ri.UNBOUND):
            asyncio.run(review.review_sections(plain_plan(), W, bare))
        out = asyncio.run(review.review_sections(plain_plan(), W, tagged))
    assert out["s1.0"]["claims"][0]["statementId"] == "1.1#1"


def test_retry_asks_only_for_the_unresolved_item():
    call, calls = scripted(lambda s: row(claim("1.1#1"), claim("1.1#9")),
                           lambda s: row(claim("1.1#2", resolves="u1")))
    out = asyncio.run(review.review_sections(plain_plan(), W, call))
    assert [c["claim"] for c in out["s1.0"]["claims"]] == [A, C]
    assert all(c["claimId"] for c in out["s1.0"]["claims"])
    retry = calls[1][1]["sections"]["s1.0"]["retry"]
    assert [i["id"] for i in retry["unresolvedItems"]] == ["u1"] and len(retry["keptClaims"]) == 1
    assert "unresolvedItems" in calls[1][0]


@pytest.mark.parametrize("again", [row(), row(claim("1.1#1")), row(claim("1.1#8"))])
def test_omitting_the_unresolved_item_never_passes(again):
    call, calls = scripted(lambda s: row(claim("1.1#1"), claim("1.1#9", basis="scope")), lambda s: again)
    with pytest.raises(review.RecoverableAcademicError, match=ri.UNRESOLVED):
        asyncio.run(review.review_sections(plain_plan(), W, call))
    assert len(calls) == 2


def test_explicit_correction_may_name_a_kept_claim():
    call, _ = scripted(lambda s: row(claim("1.1#1"), claim("1.1#9")),
                       lambda s: row(claim("1.1#1", resolves="u1")))
    assert len(asyncio.run(review.review_sections(plain_plan(), W, call))["s1.0"]["claims"]) == 1


def test_findings_survive_a_partial_retry():
    finding = dict(block="1.2", severity="major", category="fact", evidence="Roofs shed rain", message="Wrong.")
    call, _ = scripted(lambda s: row(claim("1.1#9"), findings=[finding], verdict="fail"),
                       lambda s: row(claim("1.1#1")))
    out = asyncio.run(review.review_sections(plain_plan(), W, call))
    assert out["s1.0"]["verdict"] == "fail" and len(out["s1.0"]["findings"]) == 1


def test_malformed_finding_must_be_corrected():
    broken = dict(block="1.2", severity="major", category="fact", evidence="", message="Wrong.")
    call, _ = scripted(lambda s: row(claim("1.1#1"), findings=[broken], verdict="fail"), lambda s: row())
    with pytest.raises(review.RecoverableAcademicError, match=ri.UNRESOLVED):
        asyncio.run(review.review_sections(plain_plan(), W, call))
    call, _ = scripted(lambda s: row(claim("1.1#1"), findings=[broken], verdict="fail"),
                       lambda s: row(findings=[dict(broken, evidence="Roofs shed rain", resolves="u1")]))
    assert asyncio.run(review.review_sections(plain_plan(), W, call))["s1.0"]["verdict"] == "fail"


def test_retry_lists_only_missing_citations():
    seen = []

    async def call(prompt, payload):
        seen.append(payload)
        out = {}
        for sid, section in payload["sections"].items():
            block, text = next(iter(section["blocks"].items()))
            if FIRST in text:
                n, quote = ("1", HEAT) if len(seen) == 1 else ("2", DUST)
                out[sid] = row(claim(f"{block}#{n}", basis="published", citation=n, quote=quote))
            else:
                out[sid] = row(dict(block=block, claim=text, basis="foundational"))
        return {"reviews": out}

    out = asyncio.run(review.review_sections(glacier_plan(), D, call))
    assert list(seen[1]["sections"]["s1.0"]["requiredCitations"].values()) == [["2"]]
    assert sorted(c["citation"] for c in out["s1.0"]["claims"]) == ["1", "2"]


def test_coverage_gaps_are_detected():
    section = dict(PLAIN, blocks={"3.1": f"{FIRST} {SECOND}"})
    one = dict(block="3.1", claim=FIRST, basis="published", citation="1")
    two = dict(block="3.1", claim=SECOND, basis="published", citation="2")
    assert review._coverage_gaps(dict(verdict="pass", claims=[one, two]), section, {}) == []
    assert review._coverage_gaps(dict(verdict="pass", claims=[one]), section, {}) == ["3.1: 2"]
    assert review._coverage_gaps(None, section, {})


def failing(code):
    calls = []

    async def call(prompt, payload):
        calls.append(prompt)
        error = ValueError("provider unavailable")
        error.provider_failure, error.provider_code = True, code
        raise error
    return call, calls


def test_provider_outage_stops_retrying_and_keeps_its_cause():
    call, calls = failing("AI_RATE_LIMITED")
    with pytest.raises(review.RecoverableAcademicError) as caught:
        asyncio.run(review.review_sections(plain_plan(), W, call))
    assert len(calls) == 1
    assert caught.value.provider_failure is True and caught.value.provider_code == "AI_RATE_LIMITED"


def test_invalid_schema_is_still_retried():
    call, calls = failing("AI_INVALID_SCHEMA")
    with pytest.raises(review.RecoverableAcademicError) as caught:
        asyncio.run(review.review_sections(plain_plan(), W, call))
    assert len(calls) == 2 and not getattr(caught.value, "provider_failure", False)
