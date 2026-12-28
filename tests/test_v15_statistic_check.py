"""Dated real-world figures are checked against established records, not only against the cited passage."""

import asyncio

from portal.pdf_engine import independent_review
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


def _plan_with(sentence):
    plan = report_plan()
    plan["body"][1][2][1][1] = "Population counts shape public planning. " + sentence
    return plan


def _caller(correct, sent):
    async def call(prompt, payload):
        if prompt == independent_review.STATISTIC_PROMPT:
            sent.append([s["id"] for s in payload["statements"]])
            return {"results": [
                dict(id=s["id"], quantity="Kerala population, 2011 census", established="33.4 million",
                     correct=correct, reason="" if correct else "The 2011 census recorded 33.4 million (official census).")
                for s in payload["statements"]
            ]}
        return passing_review(payload)
    return call


def test_figure_that_conflicts_with_official_records_is_a_major_finding():
    sent = []
    findings = asyncio.run(independent_review.technical_findings(_plan_with(WRONG), D, _caller(False, sent)))
    assert len(sent) == 1
    [finding] = findings
    assert (finding["block"], finding["category"], finding["severity"]) == ("2.1", "technical error", "major")
    assert finding["evidence"] == WRONG
    assert finding["message"].startswith("The figure conflicts with established records: The 2011 census")


def test_figure_matching_records_passes():
    sent = []
    assert asyncio.run(independent_review.technical_findings(_plan_with(DATED), D, _caller(True, sent))) == []
    assert len(sent) == 1
