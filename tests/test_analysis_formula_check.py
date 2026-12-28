import asyncio

import pytest

from portal.pdf_engine import academic_plan

SPEC = {
    "type": "chain",
    "assumptions": "Independent observations with a common variance.",
    "inputs": {
        "n": {"value": 60, "unit": "1", "meaning": "sample size"},
        "s2": {"value": 2.0, "unit": "1", "meaning": "observation variance"},
    },
    "steps": [
        {"symbol": "se2", "label": "variance of the sample mean", "expression": "s2 / n", "unit": "1"},
        {"symbol": "mix", "label": "variance of the estimate", "expression": "se2 + s2 / (n - 1)", "unit": "1"},
    ],
}


def scripted(*answers):
    calls = []

    async def call(prompt, payload):
        calls.append((prompt, payload))
        return answers[min(len(calls), len(answers)) - 1]

    return call, calls


def test_incorrect_step_is_reported_with_its_symbol_and_reason():
    call, calls = scripted({"results": [
        {"symbol": "se2", "correct": True, "reason": ""},
        {"symbol": "mix", "correct": False, "reason": "Adds a bias-type term to a variance; the variance is s2 / n."},
    ]})
    verdict = asyncio.run(academic_plan.formula_check(SPEC, "Sampling variance", call))
    assert verdict["issue"].startswith("Analysis step mix does not use an established formula")
    assert "the variance is s2 / n" in verdict["issue"]
    assert [s["expression"] for s in calls[0][1]["steps"]] == ["s2 / n", "se2 + s2 / (n - 1)"]
    assert calls[0][0].startswith("ANALYSIS FORMULA CHECK")


def test_correct_analysis_gives_a_truthy_verdict_without_an_issue():
    call, _ = scripted({"results": [
        {"symbol": "se2", "correct": True}, {"symbol": "mix", "correct": True},
    ]})
    verdict = asyncio.run(academic_plan.formula_check(SPEC, "Sampling variance", call))
    assert verdict == {"issue": ""} and verdict


def test_incomplete_answer_is_retried_once_then_recoverable():
    call, calls = scripted({"results": [{"symbol": "se2", "correct": True}]})
    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(academic_plan.formula_check(SPEC, "Sampling variance", call))
    assert len(calls) == 2 and "every step symbol" in calls[1][0]


def test_create_passes_the_formula_correction_to_the_first_planning_request():
    prompts = []

    async def call(prompt, payload):
        prompts.append(prompt)
        raise ValueError("stop after the first request")

    d = {"input": "Sampling variance", "kind": "mini", "notes": ""}
    contract = {"disciplines": ["quantitative"], "standardEquations": []}
    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(academic_plan.create(
            d, [(0, 0, 1)], contract, {"entries": []}, call, {0: ["Overview"]}, [], ["Intro"],
            correction="Analysis step mix does not use an established formula",
        ))
    assert "Correct the previous planning error: Analysis step mix" in prompts[0]
