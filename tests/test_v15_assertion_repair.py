"""Assertion mismatches are repaired from an independent calculation, then re-executed."""

import asyncio
import copy
from unittest.mock import AsyncMock, patch

from portal.pdf_engine import academic_plan, analysis_chain, assertion_repair, independent_review
from portal.pdf_engine.code_evidence import check_code
from tests.test_v15_academic import ENTRIES, SECTIONS, planning_answer

SPEC = {
    "type": "chain",
    "assumptions": "Calculates the reliability of a sequential agent task across multiple reasoning steps.",
    "inputs": {
        "pStep": {"value": 0.95, "unit": "1", "meaning": "Probability of success for a single reasoning step"},
        "nSteps": {"value": 5, "unit": "1", "meaning": "Number of sequential steps in a complex task"},
        "pRecover": {"value": 0.5, "unit": "1", "meaning": "Probability of autonomous error correction per step"},
    },
    "steps": [
        {"symbol": "pBase", "label": "Baseline Success Probability", "expression": "pStep ** nSteps", "unit": "1"},
        {
            "symbol": "pStepAdj", "label": "Corrected Step Probability",
            "expression": "pStep + (1 - pStep) * pRecover", "unit": "1",
        },
        {"symbol": "pAgent", "label": "Agent Success Probability", "expression": "pStepAdj ** nSteps", "unit": "1"},
        {"symbol": "gain", "label": "Reliability Gain", "expression": "pAgent / pBase", "unit": "1"},
    ],
    "checks": [{"label": "Reliability Limit", "left": "pAgent", "right": "1.0", "relation": "<="}],
}
WRONG = """def reliability(p_s, n, p_r):
    if n < 0: return 1.0, 1.0
    p_b = p_s ** n
    p_a = (p_s + (1.0 - p_s) * p_r) ** n
    g = p_a / p_b if p_b > 0 else 0.0
    return round(p_a, 4), round(g, 4)
def verify():
    r5 = reliability(0.95, 5, 0.5)
    assert r5 == (0.8838, 1.1423)
    r0 = reliability(0.95, 0, 0.5)
    assert r0 == (1.0, 1.0)
verify()"""
HALF = "def half(n):\n return n / 2\nassert half(5) == 3"


def test_independent_solver_disagrees_with_the_failed_assertion():
    solved = analysis_chain.solve(SPEC)
    assert analysis_chain.fmt(solved["steps"][2]["value"]) == "0.8811"
    assert analysis_chain.fmt(solved["steps"][3]["value"]) == "1.1387"
    assert check_code(WRONG)["status"] == "failed"
    diagnosis = assertion_repair.diagnosis(WRONG, SPEC)
    assert "0.8811" in diagnosis and "1.1387" in diagnosis
    assert "program result matches" in diagnosis


def test_wrong_expected_values_are_corrected_and_rerun():
    repaired = assertion_repair.repair_source(WRONG, SPEC)
    assert "0.8838" not in repaired and "1.1423" not in repaired
    assert "assert r5 == (0.8811, 1.1387)" in repaired
    assert "return round(p_a, 4), round(g, 4)" in repaired
    assert repaired.count("assert ") == WRONG.count("assert ")
    assert check_code(repaired)["status"] == "executed"
    assert academic_plan.code_issue(repaired, analysis_chain.solve(SPEC)) == ""


def test_validate_updates_dependent_explanations_and_keeps_analysis():
    answer = planning_answer(SPEC, {"language": "Python", "source": WRONG})
    answer["sections"][1]["example"] = "The worked check reports 0.8838 and 1.1423."
    answer["method"] = "Compare the calculated gain 1.1423 with the baseline."
    checked = academic_plan.validate(answer, SECTIONS, ENTRIES, "AI Agents", ["software"])
    assert checked["code"]["status"] == "executed"
    assert "0.8811" in checked["code"]["source"]
    assert "1.1387" in checked["code"]["source"]
    assert "0.8838" not in checked["sections"][1]["example"]
    assert "1.1387" in checked["method"]
    assert checked["analysis"] == analysis_chain.solve(SPEC)
    assert check_code(checked["code"]["source"])["status"] == "executed"


def test_wrong_algorithm_is_not_accepted_by_copying_its_output():
    source = (
        "def reliability(p_s, n, p_r):\n"
        " return 0.8838, 1.1423\n"
        "assert reliability(0.95, 5, 0.5) == (0.8838, 1.1423)"
    )
    solved = analysis_chain.solve(SPEC)
    assert check_code(source)["status"] == "executed"
    assert academic_plan.code_issue(source, solved)
    repaired = assertion_repair.repair_source(source, SPEC)
    assert "0.8838" not in repaired and "1.1423" not in repaired
    assert check_code(repaired)["status"] == "executed"
    assert academic_plan.code_issue(repaired, solved) == ""
    checked = academic_plan.validate(
        planning_answer(SPEC, {"language": "Python", "source": source}),
        SECTIONS, ENTRIES, "AI Agents", ["software"],
    )
    assert "0.8838" not in checked["code"]["source"]
    assert checked["analysis"]["steps"][2]["value"] == solved["steps"][2]["value"]


def test_repair_guard_rejects_deleted_assertions_loose_checks_and_copied_output():
    assert "assertion" in assertion_repair.repair_guard(HALF, "def half(n):\n return n / 2\nprint(half(5))", None)
    assert "loosen" in assertion_repair.repair_guard(
        HALF, "def half(n):\n return n / 2\nassert abs(half(5) - 3) < 1", None,
    )
    assert "program output" in assertion_repair.repair_guard(
        HALF, "def half(n):\n return n / 2\nassert half(5) == 2.5", None,
    )
    verified = assertion_repair.repair_source(WRONG, SPEC)
    assert assertion_repair.repair_guard(WRONG, verified, SPEC) == ""


def test_optional_invalid_example_is_replaced_with_a_verified_example():
    plan = dict(
        disciplines=["quantitative", "software"],
        analysis=analysis_chain.solve(SPEC),
        analysisSpec=SPEC,
        code={"language": "Python", "source": "def broken(x):\n return x"},
        sections=[{"example": "An optional illustration."}],
    )

    async def call(prompt, payload):
        return {"code": {"language": "Python", "source": "def broken(x):\n return x"}}

    repaired = asyncio.run(academic_plan.repair_saved_code(
        copy.deepcopy(plan), {"input": "AI Agents"}, call, "The code example could not be executed.",
    ))
    assert repaired["code"]["status"] == "executed"
    assert check_code(repaired["code"]["source"])["status"] == "executed"
    assert "assert " in repaired["code"]["source"]
    assert repaired["analysis"] == plan["analysis"]


def test_planning_repairs_the_mismatch_without_a_model_retry():
    answer = planning_answer(SPEC, {"language": "Python", "source": WRONG})
    model = AsyncMock(return_value=answer)

    async def create():
        with patch.object(academic_plan, "outline", return_value=SECTIONS):
            return await academic_plan.create(
                {"kind": "mini", "input": "AI Agents", "notes": ""}, [], {"disciplines": ["software"]},
                {"entries": ENTRIES}, model, [], [], [],
            )

    result = asyncio.run(create())
    assert model.await_count == 1
    assert result["code"]["status"] == "executed"
    assert "0.8838" not in result["code"]["source"]
    assert check_code(result["code"]["source"])["output"] == result["code"]["output"]


def test_review_repairs_a_failed_assertion_and_the_dependent_sentence():
    solved = analysis_chain.solve(SPEC)
    plan = dict(
        title="AI Agents", abstract=[],
        academicPlan=dict(analysis=solved),
        body=[("Analysis", "", [
            ("h", "Analysis"),
            ("p", "The illustrative check reports a gain of 1.1423."),
            ("code", WRONG, "Python"),
        ])],
    )
    found = independent_review.deterministic(plan, dict(input="AI Agents", kind="caseStudy", notes=""), {}, solved)
    assert any(item["category"] == "code" for item in found)
    assert independent_review.repair_local_defects(plan, found, set(), "caseStudy")
    assert check_code(plan["body"][0][2][2][1])["status"] == "executed"
    assert "1.1423" not in plan["body"][0][2][1][1]
    assert "1.1387" in plan["body"][0][2][1][1]
