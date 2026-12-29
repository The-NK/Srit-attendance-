"""Open defects survive a resumed review, and restated official figures are caught."""

import asyncio

import pytest

from portal import model_tiers as mt
from portal.gemini_router import Router
from portal.pdf_engine import academic_plan, entailment, independent_review as review, paragraph_repair as pr
from portal.pdf_engine import research_expansion as rx
from tests.test_router_capacity import scripted
from tests.test_v15_grounded_repair import job
from tests.test_v15_meaning_recovery import CAPABLE, GOOD, ON, engine, route
from tests.test_v15_paragraph_repair import D, REWORDED, official, plan_for

DEFECT = dict(block="1.1", kind="empty", evidence="", reason="The paragraph says nothing specific.")
FRESH = REWORDED + " Reopening blocked creeks can bring propagules back without a nursery."


def interrupted():
    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(review.enforce(plan_for(GOOD, **ON), D, engine(lambda row: row["paragraph"], [DEFECT]),
                                   grounded=True))


def test_resumed_review_keeps_an_untouched_defect_open():
    with job() as saved:
        interrupted()
        assert saved.get(review.OPEN_SUBSTANCE)
        with pytest.raises(academic_plan.RecoverableAcademicError):
            asyncio.run(review.enforce(plan_for(GOOD, **ON), D, engine(lambda row: row["paragraph"]), grounded=True))


def test_resumed_review_clears_the_defect_once_repaired():
    with job() as saved:
        interrupted()
        plan, result = asyncio.run(review.enforce(plan_for(GOOD, **ON), D, engine(lambda row: FRESH), grounded=True))
        assert result["status"] == "passed" and plan["body"][0][2][1][1] == FRESH
        assert not saved.get(review.OPEN_SUBSTANCE)


def test_substance_review_goes_to_a_capable_model(monkeypatch):
    monkeypatch.delenv("SRIT_REQUIRE_CAPABLE_MODELS", raising=False)
    mt.reset()
    post, _ = scripted({})
    assert route(Router(), pr.SUBSTANCE_PROMPT, post)[2] == CAPABLE[0]


def literacy():
    series = " ".join(rx.statistic_sentences("Ghana", "Literacy rate (% of people)", [(2000, 57.9), (2021, 80.4)]))
    return {"1": dict(official()["1"], passage=series)}


CASES = [
    (official, "Forest area in Peru fell from 60.5% in 1990 to 56.2% in 2020 [1].",
     "Between 1990 and 2020, forest area in Peru dropped from 60.5% to 56.2% [1].",
     "In 2020, forest area in Peru was 56.2% of land area [1]."),
    (literacy, "The literacy rate in Ghana rose from 57.9% in 2000 to 80.4% in 2021 [1].",
     "From 2000 to 2021 the literacy rate in Ghana climbed from 57.9% to 80.4% [1].",
     "In 2021, the literacy rate in Ghana was 80.4% [1]."),
]


def repeats(first, second, src, apart=False, on=True):
    plan = plan_for(first, **ON)
    if apart:
        plan["body"][1][2][1][1] = second
    else:
        plan["body"][0][2].append(["p", second])
    with entailment.scope(ON if on else {}):
        found = pr.findings(plan, D, review.sections(plan, "caseStudy"), src(), None, set())
    return [f["block"] for f in found if f["category"] == "repetition"]


@pytest.mark.parametrize("src,first,second,single", CASES)
def test_restated_official_figures_are_flagged(src, first, second, single):
    assert repeats(first, second, src) == ["1.2"]
    assert repeats(first, single, src) == []
    assert repeats(first, second, src, apart=True) == []
    assert repeats(first, second, src, on=False) == []
