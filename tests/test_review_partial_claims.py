"""A review retry keeps the valid claims of an attempt that missed only some citations."""

import asyncio

import pytest

from portal.pdf_engine import evidence, independent_review

HEAT = "Glaciers retreated as summer melt exceeded winter snowfall over several decades."
DUST = "Dark dust deposited on the ice surface lowered its albedo and increased melting."
FIRST = "Glaciers retreated as summer melt exceeded winter snowfall over several decades [1]."
SECOND = "Dark dust deposited on the ice surface lowered its albedo and increased melting [2]."
D = {"kind": "caseStudy", "input": "Alpine glacier retreat", "notes": ""}


def glacier_plan():
    plan = {
        "title": "Alpine glacier retreat",
        "abstract": [],
        "body": [
            ["Mass balance", "", [["h", "Mass balance"], ["p", f"{FIRST} {SECOND}"]]],
            ["Conclusion", "", [["h", "Conclusion"], ["p", "Glacier mass loss follows the balance of melt and snowfall."]]],
        ],
        "refs": [
            "Ice Group (2020). Glacier mass balance. https://doi.org/10.1234/ice",
            "Albedo Survey (2021). Surface dust. https://doi.org/10.1234/dust",
        ],
    }
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15, "disciplines": ["interpretive"],
        "researchLedger": [
            {"citation": 1, "title": "Glacier mass balance", "url": "https://doi.org/10.1234/ice",
             "passage": HEAT, "metadataStatus": "verified", "evidenceScope": "abstract only"},
            {"citation": 2, "title": "Surface dust", "url": "https://doi.org/10.1234/dust",
             "passage": DUST, "metadataStatus": "verified", "evidenceScope": "abstract only"},
        ],
    })
    return plan


def reviewer(cited_per_attempt):
    calls = []

    async def call(prompt, payload):
        attempt = len(calls)
        calls.append(prompt)
        reviews = {}
        for sid, section in payload["sections"].items():
            claims = []
            for block, content in section["blocks"].items():
                if FIRST in content and 1 in cited_per_attempt[attempt]:
                    claims.append(dict(block=block, claim=FIRST, basis="published", citation=1, quote=HEAT))
                if SECOND in content and 2 in cited_per_attempt[attempt]:
                    claims.append(dict(block=block, claim=SECOND, basis="published", citation=2, quote=DUST))
                if "[" not in content:
                    claims.append(dict(block=block, claim=content, basis="foundational"))
            reviews[sid] = dict(verdict="pass", assessment="The section addresses its heading.", claims=claims, findings=[])
        return {"reviews": reviews}

    return call, calls


def test_retry_that_covers_only_the_missing_citation_completes_the_review():
    call, calls = reviewer([{1}, {2}, set()])
    reviews = asyncio.run(independent_review.review_sections(glacier_plan(), D, call))
    assert len(calls) == 2
    cited = sorted(c.get("citation") for r in reviews.values() for c in r["claims"] if c.get("citation"))
    assert cited == ["1", "2"]
    assert all(r["verdict"] == "pass" for r in reviews.values())


def test_a_review_that_omits_a_supported_citation_uses_the_passage():
    call, calls = reviewer([{1}, {1}, {1}])
    reviews = asyncio.run(independent_review.review_sections(glacier_plan(), D, call))
    cited = sorted(c.get("citation") for r in reviews.values() for c in r["claims"] if c.get("citation"))
    assert "2" in cited
    assert all(r["verdict"] == "pass" for r in reviews.values())
    assert len(calls) == 2


def test_an_omitted_canal_citation_fails_when_the_passage_does_not_support_it():
    sentence = "Canal lining raised the monsoon discharge at the head regulator [1]."
    plan = {
        "title": "Seepage on a lined irrigation canal",
        "abstract": [],
        "body": [
            ["Discharge", "", [["h", "Discharge"], ["p", sentence]]],
            ["Conclusion", "", [["h", "Conclusion"], ["p", "The lining changed the measured seepage."]]],
        ],
        "refs": ["Iyer (2018). Canal seepage on a lined distributary. https://doi.org/10.1234/canal"],
    }
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15, "disciplines": ["quantitative"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on a lined distributary",
            "url": "https://doi.org/10.1234/canal", "authors": ["Iyer"], "year": 2018,
            "passage": "The lined canal reduced measured seepage on the sampled distributary.",
            "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    data = {"kind": "caseStudy", "input": "Seepage on a lined irrigation canal", "notes": ""}

    async def call(prompt, payload):
        reviews = {}
        for sid, section in payload["sections"].items():
            claims = []
            for block, content in section["blocks"].items():
                claims.append(dict(block=block, claim=content, basis="foundational"))
            reviews[sid] = dict(
                verdict="pass", assessment="The section addresses its heading.",
                claims=claims, findings=[],
            )
        return {"reviews": reviews}

    reviews = asyncio.run(independent_review.review_sections(plan, data, call))
    failed = [review for review in reviews.values() if review["verdict"] == "fail"]
    assert failed
    assert any("does not establish" in item["message"] for review in failed for item in review["findings"])


def test_partial_claims_are_added_once():
    claim = dict(block="1.0", claim=FIRST, basis="published", citation=1, quote=HEAT)
    answer = {"reviews": {"s1.0": {"claims": [dict(claim)]}}}
    merged = independent_review._with_partial_claims(answer, {"s1.0": [dict(claim)], "s9.0": [dict(claim)]})
    assert merged["reviews"]["s1.0"]["claims"] == [claim]
    assert "s9.0" not in merged["reviews"]
