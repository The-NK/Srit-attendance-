"""Citations attached to statements about the report's own scope become repairable findings."""

import asyncio
import copy
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from portal.pdf_engine import checkpoints, evidence, independent_review

HEAT = "Mass coral bleaching followed sustained marine heat stress above the local summer maximum."
WEEKS = "Several weeks of temperatures above the summer maximum caused widespread bleaching on shallow reefs."
SOURCED = "Mass coral bleaching followed sustained marine heat stress above the local summer maximum [1]."
SELF = "Finally, this report combines these observations into one evaluation of reef resilience [2]."
D = {"kind": "caseStudy", "input": "Coral reef bleaching", "notes": ""}


def reef_plan(paragraph=f"{SOURCED} {SELF}"):
    plan = {
        "title": "Coral reef bleaching",
        "abstract": [],
        "body": [
            ["Heat stress", "", [["h", "Heat stress"], ["p", paragraph]]],
            ["Recovery", "", [["h", "Recovery"], ["p", "Recovery depends on the interval between successive heat events."]]],
            ["Conclusion", "", [["h", "Conclusion"], ["p", "Reef resilience falls as heat events become more frequent."]]],
        ],
        "refs": [
            "Reef Group (2021). Reef heat stress. https://doi.org/10.1234/reef",
            "Ocean Survey (2022). Bleaching thresholds. https://doi.org/10.1234/bleach",
        ],
    }
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15, "disciplines": ["interpretive"],
        "researchLedger": [
            {"citation": 1, "title": "Reef heat stress", "url": "https://doi.org/10.1234/reef",
             "passage": HEAT, "metadataStatus": "verified", "evidenceScope": "abstract only"},
            {"citation": 2, "title": "Bleaching thresholds", "url": "https://doi.org/10.1234/bleach",
             "passage": WEEKS, "metadataStatus": "verified", "evidenceScope": "abstract only"},
        ],
    })
    return plan


def _validate(claims, paragraph=f"{SOURCED} {SELF}"):
    plan = reef_plan(paragraph)
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(b for b, v in inventory[sid]["blocks"].items() if "[1]" in v)
    review = dict(verdict="pass", assessment="Each cited statement was checked.",
                  claims=[dict(block=block, **c) for c in claims], findings=[])
    _, sources, analysis = independent_review.source_evidence(plan, D)
    accepted, errors = independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, D, analysis,
    )
    return sid, block, accepted, errors


SOURCED_CLAIM = dict(claim=SOURCED, basis="published", citation=1, quote=HEAT)


def test_cited_scope_statement_becomes_a_major_placement_finding():
    sid, block, accepted, errors = _validate([SOURCED_CLAIM, dict(claim=SELF, basis="scope")])
    assert not errors
    assert accepted[sid]["verdict"] == "fail"
    [finding] = accepted[sid]["findings"]
    assert (finding["block"], finding["category"], finding["severity"]) == (block, "citation placement", "major")
    assert "[2]" in finding["message"] and finding["evidence"] == SELF


def test_missing_citation_review_without_a_scope_classification_is_still_incomplete():
    _, _, accepted, errors = _validate([SOURCED_CLAIM])
    assert not accepted and "citation review missing" in errors[0]


def test_scope_classification_of_another_sentence_does_not_excuse_a_citation():
    other = "Recovery is assessed against the stated aims of this report."
    paragraph = f"{SOURCED} {other} Bleaching recurs when heat events cluster [2]."
    _, _, accepted, errors = _validate([SOURCED_CLAIM, dict(claim=other, basis="scope")], paragraph)
    assert not accepted and "citation review missing" in errors[0]


def test_every_sentence_carrying_the_citation_must_be_scope():
    paragraph = f"{SOURCED} {SELF} Shallow reefs bleach first in long heat events [2]."
    _, _, accepted, errors = _validate([SOURCED_CLAIM, dict(claim=SELF, basis="scope")], paragraph)
    assert not accepted and "citation review missing" in errors[0]


def _reviewer(payload):
    reviews = {}
    for sid, section in payload["sections"].items():
        claims = []
        for block, content in section["blocks"].items():
            if not isinstance(content, str):
                continue
            for sentence in (s for s in (SOURCED, SELF, content) if s in content):
                if sentence == SELF:
                    claims.append(dict(block=block, claim=SELF, basis="scope"))
                elif sentence == SOURCED:
                    claims.append(dict(block=block, claim=SOURCED, basis="published", citation=1, quote=HEAT))
                elif "[1, 2]" in sentence:
                    first = sentence.split(". ")[0] + "."
                    claims += [
                        dict(block=block, claim=first, basis="published", citation=1, quote=HEAT),
                        dict(block=block, claim=first, basis="published", citation=2, quote=WEEKS),
                    ]
                if sentence == content and not claims:
                    claims.append(dict(block=block, claim=content, basis="foundational"))
        reviews[sid] = dict(verdict="pass", assessment="The section addresses its heading.",
                            claims=claims, findings=[])
    return {"reviews": reviews}


def test_misplaced_citation_is_repaired_instead_of_stalling_the_review():
    repairs = []

    async def call(prompt, payload):
        if "statements" in payload:
            return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
        if prompt == independent_review.REPAIR_PROMPT:
            repairs.append(copy.deepcopy(payload["findings"]))
            block = payload["findings"][0]["block"]
            moved = (
                "Coral bleaching followed temperatures above the summer maximum [1, 2]. "
                + SELF.replace(" [2]", "")
            )
            return {"changes": {block: moved}}
        return _reviewer(payload)

    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("test-citation-placement", {"topic": "reefs"}):
                plan, result = asyncio.run(independent_review.enforce(reef_plan(), D, call))
    assert result["status"] == "passed"
    assert [f["category"] for f in repairs[0]] == ["citation placement"]
    text = plan["body"][0][2][1][1]
    assert "[1, 2]" in text and "resilience [2]" not in text
