"""Every planned chain needs two connected steps, because it becomes the verified results table."""

import pytest

from portal.pdf_engine import academic_plan, planner
from tests.test_v15_academic import ENTRIES, SECTIONS, planning_answer

CODE = {"language": "Python", "source": "items = [4, 2, 9]\nassert max(items) == 9\nprint(max(items))"}


def chain(*steps):
    return {
        "type": "chain",
        "assumptions": "Illustrative cache workload.",
        "inputs": {
            "n": {"value": 2000, "unit": "1", "meaning": "requests per batch"},
            "hit": {"value": 0.9, "unit": "1", "meaning": "cache hit fraction"},
        },
        "steps": list(steps),
        "checks": [],
    }


HITS = {"symbol": "nHit", "label": "requests served from cache", "expression": "n * hit", "unit": "1"}
MISSES = {"symbol": "nMiss", "label": "requests sent to storage", "expression": "n - nHit", "unit": "1"}


def test_single_step_chain_is_rejected_for_any_discipline():
    with pytest.raises(ValueError, match="at least two connected calculation steps"):
        academic_plan.validate(
            planning_answer(analysis=chain(HITS), code=CODE), SECTIONS, ENTRIES, "Cache design", ["software"],
        )


def test_saved_single_step_plan_is_rebuilt():
    from portal.pdf_engine import analysis_chain

    saved = {"analysis": analysis_chain.solve(chain(HITS)), "analysisSpec": chain(HITS)}
    issue = academic_plan.saved_plan_issue(saved, "Cache design", ["software"])
    assert issue == "Provide at least two connected calculation steps."
    saved = {"analysis": analysis_chain.solve(chain(HITS, MISSES)), "analysisSpec": chain(HITS, MISSES)}
    assert academic_plan.saved_plan_issue(saved, "Cache design", ["software"]) == ""


def test_two_step_chain_gives_a_table_the_planner_can_place():
    plan = academic_plan.validate(
        planning_answer(analysis=chain(HITS, MISSES), code=CODE), SECTIONS, ENTRIES, "Cache design", ["software"],
    )
    table = plan["analysis"]["table"]
    block = planner._parse_optional_table(table)
    assert block is not None and block[3] == table["title"]
