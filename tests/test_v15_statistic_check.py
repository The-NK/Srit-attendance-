"""Dated real-world figures are checked against established records, not only against the cited passage."""

import asyncio

import pytest

from portal.pdf_engine import academic_plan, independent_review
from tests.test_v15_academic import D, passing_review, report_plan

WRONG = "Kerala recorded a population of 12 million in the 2011 census, making it one of India's smaller states [1]."
DATED = "The 2011 census recorded 33.4 million residents in Kerala [1]."


def test_candidates_are_dated_figures_that_are_not_illustrative():
    statements = {
        "1.1": "Censuses began in 1872. " + WRONG,
        "1.2": "Assume 12000 households in 2024 for the illustrative survey.",
        "1.3": "Literacy rose steadily after 1991 across the state.",
        "1.4": "The survey sampled 400 households in each district.",
    }
    assert independent_review.statistic_candidates(statements) == {"1.1#1": WRONG}


@pytest.mark.parametrize("figures, correct", [
    ([{"stated": 12, "established": 33.4}], False),
    ([{"stated": 33.4, "established": 33.41}], True),
    ([{"stated": 34.9, "established": 33.4}], True),
    ([{"stated": 35.2, "established": 33.4}], False),
    ([{"stated": 12, "established": None}], True),
    ([{"stated": 300000, "bound": "at least", "established": 395995}], True),
    ([{"stated": 500000, "bound": "at least", "established": 395995}], False),
    ([{"stated": 500000, "bound": "at most", "established": 395995}], True),
    ([{"stated": 300000, "bound": "at most", "established": 395995}], False),
    ([], True),
])
def test_the_server_compares_stated_and_established_values(figures, correct):
    verdict = independent_review.statistic_verdict({"figures": figures})
    assert verdict["correct"] is correct


def test_a_model_verdict_without_figures_is_unusable():
    assert independent_review.statistic_verdict({"correct": True}) is None
    assert independent_review.statistic_verdict({"figures": ["33.4 million"]}) is None


def _plan_with(sentence):
    plan = report_plan()
    plan["body"][1][2][1][1] = "Population counts shape public planning. " + sentence
    return plan


def _caller(established, sent):
    async def call(prompt, payload):
        if prompt == independent_review.STATISTIC_PROMPT:
            sent.append([s["id"] for s in payload["statements"]])
            return {"results": [
                dict(id=s["id"], correct=True, reason="", figures=[dict(
                    quantity="Kerala population, 2011 census", stated=12 if "12 million" in s["text"] else 33.4,
                    established=established, source="the 2011 census",
                )])
                for s in payload["statements"]
            ]}
        return passing_review(payload)
    return call


def test_figure_that_conflicts_with_official_records_is_a_major_finding_whatever_the_model_concludes():
    sent = []
    findings = asyncio.run(independent_review.technical_findings(_plan_with(WRONG), D, _caller(33.4, sent)))
    assert len(sent) == 1
    [finding] = findings
    assert (finding["block"], finding["category"], finding["severity"]) == ("2.1", "technical error", "major")
    assert finding["evidence"] == WRONG
    assert finding["message"].startswith(
        "The figure conflicts with established records: Kerala population, 2011 census is 12 in the report "
        "but 33.4 in the 2011 census"
    )


@pytest.mark.parametrize("sentence, established", [(DATED, 33.4), (WRONG, None)])
def test_matching_or_unknown_figures_pass(sentence, established):
    sent = []
    assert asyncio.run(independent_review.technical_findings(_plan_with(sentence), D, _caller(established, sent))) == []
    assert len(sent) == 1


def test_missing_figures_fail_closed():
    async def call(prompt, payload):
        if prompt == independent_review.STATISTIC_PROMPT:
            return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
        return passing_review(payload)

    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(independent_review.technical_findings(_plan_with(WRONG), D, call))
