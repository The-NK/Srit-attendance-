"""Sentences pairing an absolute guarantee with an exception get a focused, repeated contradiction check."""

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from portal.pdf_engine import academic_plan, checkpoints, independent_review
from tests.test_v15_academic import D, passing_review, report_plan

CONTRADICTION = (
    "A write-back cache never loses data on power failure, although dirty lines that have not yet "
    "been written back may be lost when power fails."
)
CONSISTENT = "Merge sort always finishes in O(n log n) time, although it may need O(n) extra memory."


def test_candidates_need_both_an_absolute_claim_and_an_exception():
    statements = {
        "1.1": "The scheduler always runs the oldest job first. Each job may then finish early.",
        "1.2": "Merge sort always finishes in O(n log n) time on every input it receives.",
        "1.3": "A heavier load may occasionally slow the queue during peak hours.",
        "1.4": "Setup is quick. " + CONTRADICTION,
    }
    assert independent_review.absolute_claim_candidates(statements) == {"1.4#1": CONTRADICTION}


@pytest.mark.parametrize("row, expected", [
    ({"sameOutcome": True, "correct": True}, False),
    ({"sameOutcome": "true"}, False),
    ({"sameOutcome": False, "correct": True}, True),
])
def test_same_outcome_marks_the_sentence_incorrect(row, expected):
    assert independent_review._technical_verdict(row) is expected


def _plan_with(sentence):
    plan = report_plan()
    plan["body"][1][2][1][1] = "Hardware caches trade speed for durability. " + sentence
    return plan


def _caller(flag_on_pass, sent):
    async def call(prompt, payload):
        if prompt == independent_review.ABSOLUTE_PROMPT:
            sent.append([s["id"] for s in payload["statements"]])
            attempt = len(sent) - 1
            return {"results": [
                dict(id=s["id"], sameOutcome=attempt in flag_on_pass, correct=attempt not in flag_on_pass,
                     reason="Unwritten dirty lines are exactly the data lost on power failure."
                     if attempt in flag_on_pass else "")
                for s in payload["statements"]
            ]}
        return passing_review(payload)
    return call


@pytest.mark.parametrize("flag_on_pass", [{0}, {1}])
def test_a_contradiction_found_in_any_pass_becomes_a_major_finding(flag_on_pass):
    sent = []
    findings = asyncio.run(independent_review.technical_findings(
        _plan_with(CONTRADICTION), D, _caller(flag_on_pass, sent),
    ))
    assert len(sent) == independent_review.ABSOLUTE_PASSES
    [finding] = findings
    assert (finding["block"], finding["category"], finding["severity"]) == ("2.1", "technical error", "major")
    assert finding["evidence"] == CONTRADICTION


def test_consistent_exception_passes_every_pass():
    sent = []
    assert asyncio.run(independent_review.technical_findings(_plan_with(CONSISTENT), D, _caller(set(), sent))) == []
    assert len(sent) == independent_review.ABSOLUTE_PASSES


def test_missing_absolute_verdict_fails_closed():
    async def call(prompt, payload):
        if prompt == independent_review.ABSOLUTE_PROMPT:
            return {"results": []}
        return passing_review(payload)

    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(independent_review.technical_findings(_plan_with(CONTRADICTION), D, call))


def test_unrepaired_contradiction_blocks_export_and_verdicts_are_saved():
    sent = []
    call = _caller({0}, sent)

    async def no_repair(prompt, payload):
        if prompt == independent_review.REPAIR_PROMPT:
            return {"changes": {}}
        return await call(prompt, payload)

    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("test-absolute", {"topic": "caches"}):
                with pytest.raises(academic_plan.RecoverableAcademicError):
                    asyncio.run(independent_review.enforce(_plan_with(CONTRADICTION), D, no_repair))
                calls = len(sent)
                asyncio.run(independent_review.technical_findings(_plan_with(CONTRADICTION), D, call))
    assert calls == independent_review.ABSOLUTE_PASSES
    assert len(sent) == calls
