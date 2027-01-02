"""Circular equality checks at planning time, and duty-model text under the consistency guards."""

import copy
import json

import pytest

from portal.pdf_engine import analysis_chain, circular_checks, consistency_guards, duty_model, verified_analysis
from tests.test_v15_code_alignment import CASE, GOOD, GOOD_SPEC, answer, drive, validate
from tests.test_v15_code_recovery import corrected_spec


def model(inputs, steps, left, right, relation="="):
    return dict(type="chain", assumptions="Illustrative values.",
                inputs={k: dict(value=v, unit="1", meaning=f"quantity {k}") for k, v in inputs.items()},
                steps=[dict(symbol=s, label=f"result {s}", expression=e, unit="1") for s, e in steps],
                checks=[dict(label="Balance", left=left, right=right, relation=relation)])


BASE = {"a": 6, "b": 3, "c": 2}
STEPS = [("m", "a * b / 4"), ("s", "m * c"), ("t", "a + b - c")]


@pytest.mark.parametrize("left,right", [
    ("m", "a * b / 4"), ("a * b / 4", "m"), ("m", "(b * a) / 4"), ("m", "0.25 * a * b"), ("m", "a / 4 * b"),
    ("s", "a * b * c / 4"), ("t", "b - c + a"), ("t", "t"),
])
def test_restatements_are_circular(left, right):
    assert "no independent verification" in circular_checks.issue(model(BASE, STEPS, left, right))


@pytest.mark.parametrize("inputs,steps,left,right", [
    (BASE, STEPS, "m", "4.5"),
    ({"a": 6, "b": 3, "c": 18}, STEPS, "a * b", "c"),
    ({"y1": 0.3, "y2": 0.25, "g": 40}, [("y", "y1 + y2"), ("g1", "g * y1 / y"), ("g2", "g * y2 / y")], "g1 + g2", "g"),
    ({"d": 12000, "o": 500, "h": 20}, [("q", "sqrt(2 * d * o / h)"), ("n", "d / q")], "d / q * o", "q / 2 * h"),
    ({"e": 5, "w": 2}, [("k", "e - w"), ("k2", "2 * k")], "e", "k + w"),
    ({"r": 5, "b": 10, "c": 1}, [("burst", "b / c"), ("x", "r * 2")], "burst", "b"),
])
def test_other_equalities_are_kept(inputs, steps, left, right):
    spec = model(inputs, steps, left, right)
    analysis_chain.solve(spec)
    assert circular_checks.issue(spec) == ""


def test_inequalities_and_malformed_specs_are_ignored():
    assert circular_checks.issue(model(BASE, STEPS, "m", "a * b / 4", "<=")) == ""
    for spec in (None, {}, {"checks": "x"}, {"type": "truss"}, {"checks": [{"left": "a"}]}):
        assert circular_checks.issue(spec) == ""


def circular_spec():
    spec = copy.deepcopy(GOOD_SPEC)
    spec["checks"] = [dict(label="Cycle balance", left="totalCycle", right="tSleep + tToOpen")]
    return spec


def test_circular_check_is_repaired_through_planning():
    result, calls = drive(answer(GOOD, circular_spec()), [{"analysis": GOOD_SPEC}])
    assert len(calls) == 2 and calls[1][0].startswith("ACADEMIC ANALYSIS REPAIR")
    assert "no independent verification" in calls[1][0]
    assert result["analysisSpec"]["checks"] == GOOD_SPEC["checks"]


def test_long_chain_is_judged_before_compaction():
    from tests.test_v15_compound_analysis import heat_spec

    with pytest.raises(ValueError, match="no independent verification"):
        validate(GOOD, heat_spec())


# ------------------------------------------------------------------ duty model and consistency guards

D = dict(kind="caseStudy", input=CASE["topic"], notes="")


def duty(**values):
    spec = corrected_spec()
    for k, v in values.items():
        spec["inputs"][k]["value"] = v
    spec["checks"] = []
    return spec


def stated(spec):
    out = duty_model.with_conditions(spec, analysis_chain.solve(spec))
    return out, analysis_chain.solve(out)


def report(analysis, close="The worked model ends here.", extra=()):
    rows = analysis["table"]["rows"]
    blocks = [("p", p) for p in analysis["paragraphs"]] + [("table", rows, [1] * len(rows[0]), "Results")]
    return dict(title="Breaker", abstract=[], refs=[], body=[
        ("1. Introduction", "", [("p", "This report studies a circuit breaker.")]),
        ("2. Analysis", "", blocks + [("p", x) for x in extra]), ("3. Conclusion", "", [("p", close)])])


VARIANTS = [dict(), dict(failRate=1), dict(tSleep=0), dict(tSleep=0.004), dict(failRate=0.01, lambdaReq=50)]


@pytest.mark.parametrize("values", VARIANTS)
def test_duty_text_raises_no_consistency_findings(values):
    spec, analysis = stated(duty(**values))
    assert "constant arrival rate" in spec["assumptions"].lower()
    assert consistency_guards.scan(report(analysis), D, analysis) == []
    assert verified_analysis.preflight(spec, D) == ""


def test_duty_sensitivity_and_rewritten_text_stay_clean():
    from portal.pdf_engine import metric_dependents

    result, _ = drive(CASE["answer"], [{"analysis": GOOD_SPEC, "code": {"language": "Python", "source": GOOD}}])
    spec = result["analysisSpec"]
    analysis = analysis_chain.solve(analysis_chain.with_sensitivity(spec))
    assert analysis.get("sensitivity")
    assert consistency_guards.scan(report(analysis), D, analysis) == []
    old = copy.deepcopy(CASE["answer"])
    old["method"] = "Effective system availability fell from 0.007968 to 0.003984, a decrease of 50%."
    moved = metric_dependents.update(dict(old, analysis=GOOD_SPEC), old["analysis"])["method"]
    assert consistency_guards.scan(report(analysis, extra=[moved]), D, analysis) == []
    notes = dict(D, notes="Use 1000 requests per second and a threshold of 10 failures.")
    text = "The supplied notes give 1000 requests per second."
    assert consistency_guards.scan(report(analysis, extra=[text]), notes, analysis, known=json.dumps(analysis)) == []


def test_guards_still_fire_beside_duty_text():
    _, analysis = stated(duty())
    bad = "The failure count rose from 10 to 20, an increase of 50%."
    assert consistency_guards.scan(report(analysis, extra=[bad]), D, analysis)
