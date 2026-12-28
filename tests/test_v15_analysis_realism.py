"""Analysis values far outside the typical range for the system described send the plan back for new inputs."""

import asyncio

import pytest

from portal.pdf_engine import academic_plan

SUSPENSION = {
    "type": "chain",
    "assumptions": "Quarter-car model of a passenger car suspension with a linear spring.",
    "inputs": {
        "m": {"value": 400, "unit": "kg", "meaning": "sprung mass per wheel"},
        "k": {"value": 2000000, "unit": "N/m", "meaning": "suspension spring stiffness"},
    },
    "steps": [
        {"symbol": "w", "label": "natural angular frequency", "expression": "sqrt(k / m)", "unit": "rad/s"},
        {"symbol": "f", "label": "ride frequency", "expression": "w / (2 * pi)", "unit": "Hz"},
    ],
}


def scripted(realism):
    calls = []

    async def call(prompt, payload):
        calls.append((prompt, payload))
        if prompt.startswith("ANALYSIS FORMULA CHECK"):
            return {"results": [dict(symbol=s["symbol"], correct=True) for s in payload["steps"]]}
        return realism(payload)

    return call, calls


def ranged(low, high, unit, symbol="f"):
    def answer(payload):
        return {"results": [
            dict(symbol=s["symbol"], low=low if s["symbol"] == symbol else None,
                 high=high if s["symbol"] == symbol else None, unit=unit, input="k",
                 reason="Passenger cars ride at about 1 to 1.5 Hz.")
            for s in payload["steps"]
        ]}
    return answer


def test_value_far_outside_the_typical_range_rebuilds_the_plan():
    call, calls = scripted(ranged(1, 1.5, "Hz"))
    issue = asyncio.run(academic_plan.formula_check(SUSPENSION, "Car suspension ride comfort", call))["issue"]
    assert issue.startswith("Analysis step f = 11.254 Hz lies well outside the typical range")
    assert "(1 to 1.5)" in issue and "choose a realistic value for k" in issue
    prompt, payload = calls[-1]
    assert prompt == academic_plan.REALISM_PROMPT
    assert [s["value"] for s in payload["steps"]] == ["70.711 rad/s", "11.254 Hz"]


@pytest.mark.parametrize("low, high, unit, flagged", [
    (0.001, 0.0015, "kHz", True),
    (5, 15, "Hz", False),
    (1, 8, "Hz", False),
    (1, 1.5, "1", False),
    (1, 1.5, "m", False),
    (None, None, "Hz", False),
])
def test_range_is_converted_to_the_step_unit_and_judged_with_a_margin(low, high, unit, flagged):
    call, _ = scripted(ranged(low, high, unit))
    issue = asyncio.run(academic_plan.realism_issue(SUSPENSION, "Car suspension ride comfort", call))
    assert bool(issue) is flagged


def test_money_ranges_are_not_compared_because_chain_units_may_omit_the_currency():
    spec = {
        "type": "chain",
        "assumptions": "A small rooftop photovoltaic system with no degradation.",
        "inputs": {
            "C": {"value": 150000, "unit": "1", "meaning": "installed cost"},
            "E": {"value": 4380, "unit": "kWh/year", "meaning": "annual generation"},
            "Y": {"value": 25, "unit": "year", "meaning": "service life"},
        },
        "steps": [{"symbol": "L", "label": "levelised cost of electricity", "expression": "C / (E * Y)",
                   "unit": "1/kWh"}],
    }
    call, _ = scripted(ranged(0.03, 0.15, "1/kWh", symbol="L"))
    assert asyncio.run(academic_plan.realism_issue(spec, "Rooftop solar economics", call)) == ""


def test_formula_errors_are_reported_before_realism_is_asked():
    calls = []

    async def call(prompt, payload):
        calls.append(prompt)
        return {"results": [dict(symbol=s["symbol"], correct=s["symbol"] != "f", reason="Use w / (2 * pi).")
                            for s in payload["steps"]]}

    issue = asyncio.run(academic_plan.formula_check(SUSPENSION, "Car suspension ride comfort", call))["issue"]
    assert issue.startswith("Analysis step f does not use an established formula")
    assert len(calls) == 1


def test_incomplete_realism_answer_is_retried_once_then_recoverable():
    call, calls = scripted(lambda payload: {"results": [dict(symbol="f", low="about one", high=None)]})
    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(academic_plan.realism_issue(SUSPENSION, "Car suspension ride comfort", call))
    assert len(calls) == 2 and "every step symbol" in calls[1][0]
