"""Exact controls for the accumulated-failure duty model and its service-quality ratios."""

import copy
import json
from fractions import Fraction as F
from pathlib import Path

import pytest

from portal.pdf_engine import academic_plan as plan
from portal.pdf_engine import analysis_chain, analysis_validity
from tests.test_v15_code_recovery import CASE, SPEC, chain, corrected_spec

ALIGNED = json.loads((Path(__file__).parent / "fixtures" / "live9e_aligned.json").read_text(encoding="utf8"))


def exact(k, rate, p, sleep):
    """Independent reference model. Returns None fields where a quantity is undefined."""
    k, rate, p, sleep = map(F, (k, rate, p, sleep))
    if not 0 <= p <= 1 or rate < 0 or sleep < 0 or k <= 0:
        raise ValueError("invalid")
    if rate == 0:
        return dict(closed=None, cycle=None, blocked=None, duty=None, success=None)
    if p == 0:
        return dict(closed=None, cycle=None, blocked=F(0), duty=F(1), success=F(1))
    closed = k / (rate * p)
    cycle = closed + sleep
    return dict(closed=closed, cycle=cycle, blocked=rate * sleep, duty=closed / cycle,
                success=(1 - p) * closed / cycle)


def spec(expression=None, label=None, **values):
    s = copy.deepcopy(ALIGNED["analysis"])
    for name, value in values.items():
        s["inputs"][name]["value"] = value
    if expression:
        s["steps"][-1]["expression"] = expression
    if label:
        s["steps"][-1]["label"] = label
    return s


def values(s):
    return {r["symbol"]: r["value"] for r in analysis_chain.solve(s)["steps"]}


def issue(s):
    return analysis_validity.issue(analysis_chain.solve(s))


def validate(s, code=None, **fields):
    answer = dict(copy.deepcopy(CASE["answer"]), analysis=s, code=code or ALIGNED["code"], **fields)
    return plan.validate(answer, CASE["sections"], CASE["entries"], CASE["topic"], CASE["disciplines"])


def test_reference_values():
    ref = exact(10, 1000, F(1, 2), 5)
    assert ref == dict(closed=F(1, 50), cycle=F(251, 50), blocked=5000, duty=F(1, 251), success=F(1, 502))
    got = values(spec())
    for name, key in (("tToOpen", "closed"), ("totalCycle", "cycle"), ("reqSaved", "blocked"), ("okShare", "success")):
        assert got[name] == pytest.approx(float(ref[key]), rel=1e-12)
    assert values(SPEC)["availEff"] == pytest.approx(float(ref["duty"]), rel=1e-12)
    assert "availEff" in issue(SPEC) and issue(spec()) == ""


@pytest.mark.parametrize("k,rate,p,sleep", [(10, 1000, "1/2", 5), (10, 1000, "1", 5), (10, 1000, "1/2", 0),
                                            (3, 40, "1/8", 2), (7, 250, "3/4", "1/4")])
def test_solver_matches_exact_model(k, rate, p, sleep):
    ref = exact(k, rate, F(p), F(sleep))
    s = spec(nFailMax=k, lambdaReq=rate, failRate=float(F(p)), tSleep=float(F(sleep)))
    got = values(s)
    assert got["tToOpen"] == pytest.approx(float(ref["closed"]))
    assert got["totalCycle"] == pytest.approx(float(ref["cycle"]))
    assert got["reqSaved"] == pytest.approx(float(ref["blocked"]))
    assert got["okShare"] == pytest.approx(float(ref["success"]), abs=1e-15)
    assert issue(s) == ""


def test_all_failing_service_cannot_claim_availability():
    assert "okShare" in issue(spec("tToOpen / totalCycle", "Effective availability", failRate=1))


def test_never_opening_system_is_explained():
    assert exact(10, 1000, 0, 5)["closed"] is None
    with pytest.raises(ValueError, match="never"):
        validate(spec(failRate=0))


def test_zero_rate_is_explained():
    assert exact(10, 0, F(1, 2), 5)["success"] is None
    with pytest.raises(ValueError, match="no arrivals"):
        validate(spec(lambdaReq=0))


def test_undefined_denominator_is_explained():
    s = dict(type="chain", assumptions="Illustrative share.",
             inputs=dict(a=dict(value=0, unit="1", meaning="Served requests"),
                         b=dict(value=0, unit="1", meaning="Offered requests")),
             steps=[dict(symbol="r", label="Served share", expression="a / b", unit="1"),
                    dict(symbol="q", label="Twice served", expression="2 * a", unit="1")])
    with pytest.raises(ValueError, match="undefined"):
        validate(s)


@pytest.mark.parametrize("p", [-0.1, 1.2, 50])
def test_invalid_probability_is_rejected(p):
    with pytest.raises(ValueError):
        exact(10, 1000, F(str(p)), 5)
    s = spec(failRate=p)
    s["checks"] = []
    assert "failRate" in issue(s)


def test_invalid_percent_and_negative_inputs():
    s = spec("(1 - failRate) * tToOpen / totalCycle", failRate=120)
    s["inputs"]["failRate"]["unit"] = "%"
    s["checks"] = []
    assert "failRate" in issue(s)
    s = spec(tSleep=-1)
    s["checks"] = []
    assert "tSleep" in issue(s)
    s = spec(lambdaReq=-10)
    s["checks"] = []
    assert "lambdaReq" in issue(s)


def test_unrelated_probability_wording_is_untouched():
    s = dict(type="chain", assumptions="Illustrative.",
             inputs=dict(o=dict(value=3, unit="1", meaning="Log odds of failure probability"),
                         n=dict(value=4, unit="1", meaning="Number of trials")),
             steps=[dict(symbol="a", label="Scaled odds", expression="o * n", unit="1"),
                    dict(symbol="b", label="Doubled odds", expression="2 * o", unit="1")])
    assert issue(s) == ""


@pytest.mark.parametrize("rate,runit,sleep,sunit,out,scale", [
    (60000, "1/min", 5000, "ms", "ms", 1000), (3600000, "1/h", 5, "s", "s", 1), (1, "1/ms", 5, "s", "ms", 1000)])
def test_time_units_do_not_change_the_result(rate, runit, sleep, sunit, out, scale):
    s = spec(lambdaReq=rate, tSleep=sleep)
    s["inputs"]["lambdaReq"]["unit"] = runit
    s["inputs"]["tSleep"]["unit"] = sunit
    s["steps"][0]["unit"] = s["steps"][1]["unit"] = out
    got = values(s)
    assert got["tToOpen"] == pytest.approx(float(F(1, 50) * scale))
    assert got["reqSaved"] == pytest.approx(5000)
    assert got["okShare"] == pytest.approx(1 / 502)
    assert issue(s) == ""
    s["steps"][-1]["expression"] = "tToOpen / totalCycle"
    assert "okShare" in issue(s)


def test_rounding_near_a_threshold_uses_the_exact_value():
    # 1 - 1/200000 displays as 1 at five significant digits but lies below 0.999999.
    s = spec(failRate=0.000005, tSleep=0)
    ref = exact(10, 1000, F(5, 1000000), 0)["success"]
    assert ref == F(199999, 200000)
    s["checks"] = [dict(label="Share reaches target", left="okShare", right="0.999999", relation=">=")]
    with pytest.raises(ValueError, match="consistency check failed"):
        analysis_chain.solve(s)
    s["checks"][0]["right"] = "0.99999"
    assert analysis_chain.solve(s)["steps"][-1]["value"] == pytest.approx(float(ref))


@pytest.mark.parametrize("expression", [
    "tToOpen / totalCycle", "1 - tSleep / totalCycle", "1 / (1 + tSleep / tToOpen)",
    "1 / (totalCycle / tToOpen)", "tToOpen * totalCycle ** -1", "(tToOpen - 0 * failRate * tToOpen) / totalCycle",
    "failRate * tToOpen / totalCycle", "(1 - failRate) * (1 - failRate) * tToOpen / totalCycle",
    "(1 - failRate / 2) * tToOpen / totalCycle", "tToOpen / totalCycle * 1",
    "(tToOpen + failRate * tToOpen) / totalCycle", "lambdaReq * tToOpen / (lambdaReq * totalCycle)",
])
def test_other_forms_of_the_undiscounted_ratio_are_rejected(expression):
    s = spec(expression, "Effective availability", failRate=0.2)
    s["checks"] = []
    assert "okShare" in issue(s)


@pytest.mark.parametrize("label", [
    "Successful share of offered requests", "Share of requests that succeed", "Service reliability",
    "Fraction of requests served successfully", "Effective throughput ratio", "Percent of successful calls",
    "Successful request ratio", "SLI for served requests", "Proportion of requests completed",
])
def test_other_quality_labels_are_covered(label):
    assert "okShare" in issue(spec("tToOpen / totalCycle", label))


@pytest.mark.parametrize("expression", [
    "(1 - failRate) * tToOpen / totalCycle", "(1 - failRate) * (1 - tSleep / totalCycle)",
    "(1 - failRate) / (1 + tSleep / tToOpen)", "(tToOpen - failRate * tToOpen) / totalCycle",
    "(lambdaReq * tToOpen - nFailMax) / (lambdaReq * totalCycle)", "tToOpen / totalCycle - failRate * tToOpen / totalCycle",
])
def test_equivalent_discounted_forms_pass(expression):
    assert issue(spec(expression, failRate=0.2)) == ""


def test_percent_and_intermediate_forms():
    s = spec("100 * tToOpen / totalCycle", "Availability percentage")
    s["checks"] = []
    assert "okShare" in issue(s)
    s["steps"][-1]["expression"] = "100 * (1 - failRate) * tToOpen / totalCycle"
    assert issue(s) == ""
    s = spec("duty", "Availability")
    s["steps"].insert(3, dict(symbol="duty", label="Fraction of time closed", expression="tToOpen / totalCycle", unit="1"))
    assert "okShare" in issue(s)
    s = spec("ok * tToOpen / totalCycle")
    s["steps"].insert(0, dict(symbol="ok", label="Success probability per request", expression="1 - failRate", unit="1"))
    s["steps"][1]["expression"] = "nFailMax / (lambdaReq * (1 - ok))"
    assert issue(s) == ""
    s["steps"][-1]["expression"] = "tToOpen / totalCycle"
    assert "okShare" in issue(s)


def test_success_input_and_absolute_goodput():
    s = spec("tToOpen / totalCycle", "Availability")
    s["inputs"]["failRate"] = dict(value=0.8, unit="1", meaning="Success probability per request")
    s["steps"][0]["expression"] = "nFailMax / (lambdaReq * (1 - failRate))"
    assert "okShare" in issue(s)
    s["steps"][-1]["expression"] = "failRate * tToOpen / totalCycle"
    assert issue(s) == ""
    s = spec("lambdaReq * tToOpen / totalCycle", "Goodput")
    s["steps"][-1]["unit"] = "1/s"
    s["checks"] = []
    assert "okShare" in issue(s)
    s["steps"][-1]["expression"] = "(1 - failRate) * lambdaReq * tToOpen / totalCycle"
    assert issue(s) == ""


def test_honest_duty_labels_pass():
    for label in ("Fraction of time closed", "Closed-time fraction", "Duty cycle", "Share of time in closed state"):
        assert issue(spec("tToOpen / totalCycle", label)) == ""


def test_classical_availability_on_other_topics():
    def model(inputs, steps):
        return dict(type="chain", assumptions="Steady-state availability.",
                    inputs={k: dict(value=v, unit=u, meaning=m) for k, (v, u, m) in inputs.items()},
                    steps=[dict(symbol=a, label=b, expression=c, unit=d) for a, b, c, d in steps])

    pump = model(dict(lam=(0.001, "1/h", "Pump failure rate"), mu=(0.099, "1/h", "Repair rate")),
                 [("mttf", "Mean time to failure", "1 / lam", "h"),
                  ("a", "Steady-state availability", "mttf / (mttf + 1 / mu)", "1")])
    assert values(pump)["a"] == pytest.approx(0.99) and issue(pump) == ""
    bus = model(dict(up=(990, "h", "Mean uptime"), down=(10, "h", "Mean repair time"),
                     e=(0.01, "1", "Sensor error probability")),
                [("c", "Mean cycle", "up + down", "h"), ("a", "Fleet availability", "up / c", "1")])
    assert values(bus)["a"] == pytest.approx(float(F(99, 100))) and issue(bus) == ""
    pair = model(dict(q=(0.1, "1", "Failure probability of one replica")),
                 [("both", "Probability both fail", "q ** 2", "1"), ("a", "System availability", "1 - both", "1")])
    assert issue(pair) == ""
    # The same error on another topic is still caught.
    assert "multiply that share by (1 - p)" in analysis_validity.issue(chain("1 - rest / (up + rest)"))


# ------------------------------------------------------------------ assumptions and dependents

def test_assumptions_state_the_model_conditions():
    result = validate(corrected_spec())
    text = result["analysis"]["assumptions"].lower()
    for word in ("constant arrival rate", "reset", "accumulat", "no requests are served", "negligible", "illustrative"):
        assert word in text
    assert result["analysisSpec"]["assumptions"] == result["analysis"]["assumptions"]
    assert analysis_chain.solve(result["analysisSpec"]) == result["analysis"]
    assert "constant arrival rate" in result["analysis"]["paragraphs"][0].lower()


def test_long_assumptions_still_fit():
    s = corrected_spec()
    s["assumptions"] = " ".join(["The service handles steady traffic from many clients."] * 7)
    result = validate(s)
    assert len(result["analysisSpec"]["assumptions"]) <= 420
    assert "constant arrival rate" in result["analysisSpec"]["assumptions"].lower()


def test_claims_beyond_the_model_are_rejected():
    for claim in ("Observed performance of the production service.", "This gives the guaranteed SLA of the service.",
                  "Expected time to trip for a sliding window of recent calls."):
        s = spec()
        s["assumptions"] = claim
        assert issue(s)


def test_dependents_follow_the_corrected_metric():
    from tests.test_v15_code_alignment import drive

    answer = copy.deepcopy(CASE["answer"])
    answer["sections"][6]["example"] = "Effective system availability of 0.003984 (0.398%) under load."
    answer["sections"][6]["objective"] = "Compute the effective system availability of the breaker."
    answer["limitations"] = ["The effective system availability of 0.003984 holds only for this load."]
    answer["method"] = "Model the breaker and compute effective system availability from its threshold."
    result, calls = drive(answer, [ALIGNED])
    assert len(calls) == 2
    text = json.dumps([result[k] for k in ("sections", "limitations", "method", "objectives")])
    assert "0.003984" not in text and "0.398%" not in text
    assert "effective system availability" not in text.lower()
    assert "0.001992" in result["sections"][6]["example"] and "0.199%" in result["sections"][6]["example"]
    assert "successful share of offered requests" in result["method"]
    assert "availability" not in result["objectives"][2].lower()


def test_stale_assumptions_and_check_labels_follow_the_metric():
    from tests.test_v15_code_alignment import drive

    s = corrected_spec()
    s["steps"][-1]["label"] = "Successful share of offered requests"
    result, _ = drive(CASE["answer"], [dict(analysis=s, code=ALIGNED["code"])])
    shown = " ".join(result["analysis"]["paragraphs"]).lower()
    assert "availability" not in shown
