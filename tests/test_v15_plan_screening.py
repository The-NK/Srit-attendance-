"""Saved plans must pass the current screens, and screening and sandbox messages must be actionable."""

import asyncio

from portal.pdf_engine import academic_plan
from portal.pdf_engine.code_evidence import SANDBOX_RULES, diagnostic


def test_saved_plan_without_the_current_screening_is_rebuilt():
    issue = academic_plan.screening_issue({"analysis": None, "rejectedSources": []})
    assert issue == "The saved plan predates the current analysis formula and source credibility checks."
    assert academic_plan.screening_issue({"screening": academic_plan.SCREENING - 1}) == issue
    assert academic_plan.screening_issue(None) == issue


def test_screened_saved_plan_is_kept():
    assert academic_plan.screening_issue({"screening": academic_plan.SCREENING}) == ""


def test_formula_check_is_told_that_declared_units_convert():
    prompts = []

    async def call(prompt, payload):
        prompts.append(prompt)
        return {"results": [{"symbol": "Ek", "correct": True, "reason": ""}]}

    spec = {
        "type": "chain",
        "assumptions": "A particle moving well below the speed of light.",
        "inputs": {
            "m": {"value": 2, "unit": "kg", "meaning": "mass"},
            "v": {"value": 3, "unit": "m/s", "meaning": "speed"},
        },
        "steps": [{"symbol": "Ek", "label": "kinetic energy", "expression": "0.5 * m * v ^ 2", "unit": "kJ"}],
    }
    assert asyncio.run(academic_plan.formula_check(spec, "Kinetic energy", call)) == {"issue": ""}
    prompt = " ".join(prompts[0].split())
    assert "an energy computed in joules and declared in eV needs no division by e" in prompt
    assert "Never require an explicit unit-conversion factor." in prompt


def test_underscore_loop_variable_is_named_in_the_sandbox_diagnostic():
    source = "pairs = [(1, 2), (3, 4)]\nseconds = [b for _, b in pairs]\nassert seconds == [2, 4]\n"
    assert diagnostic(source) == "Unsupported variable name _: names may not start with an underscore."
    renamed = source.replace("_, b", "first, b")
    assert diagnostic(renamed) != diagnostic(source)
    assert "may not start with an underscore" in SANDBOX_RULES
