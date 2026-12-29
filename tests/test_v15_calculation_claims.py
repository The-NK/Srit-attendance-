"""Claims, diagrams and sensitivity statements stay within what the calculation did."""

import asyncio

import pytest

from portal.pdf_engine import (analysis_chain as ac, analysis_validity as av, diagram_semantics as ds, entailment,
                               substance_audit as sa)
from tests.test_v15_analysis_page_capacity import TASKS, assign, page_spec
from tests.test_v15_meaning_recovery import ON, report
from tests.test_v15_paragraph_repair import chain

TRANSIT = chain({"c": (5, "fare per passenger"), "k": (80, "daily trips"), "w": (3, "depot wage")},
                [("r", "Daily revenue", "c * k"), ("o", "Operating cost", "w * 40"), ("s", "Net surplus", "r - o")])
TRANSIT["checks"] = [{"left": "r", "relation": "<=", "right": 900, "label": "Revenue cap"}]
TRANSIT["sensitivity"] = {"output": "s", "inputs": ["c", "k", "w"]}
FIELD = chain({"a": (20, "sown area"), "y": (4, "grain yield"), "f": (2, "storage loss")},
              [("h", "Harvest volume", "a * y"), ("l", "Lost volume", "f * 5"), ("m", "Marketed grain", "h - l")])
FIELD["checks"] = [{"left": "h", "relation": "<=", "right": 200, "label": "Harvest cap"}]
FIELD["sensitivity"] = {"output": "m", "inputs": ["a", "y", "f"]}
CASES = [(TRANSIT, "Daily revenue", "Operating cost", "Revenue"), (FIELD, "Harvest volume", "Lost volume", "Harvest")]


@pytest.mark.parametrize("spec", [TRANSIT, FIELD])
def test_coupled_inputs_leave_the_sensitivity_statement(spec):
    names = spec["sensitivity"]["inputs"]
    seen = []

    async def call(prompt, payload):
        seen.append(payload)
        return {"sound": True, "problem": "", "coupled": [names[0], "unknown"]}
    verdict = asyncio.run(av.check(spec, "Topic", call, "", "Method"))
    assert verdict == {"issue": "", "coupled": [names[0]]} and set(seen[-1]["variedInputs"]) == set(names)
    kept = ac.solve(ac.without_coupled(spec, verdict["coupled"]))
    assert {r["input"] for r in kept["sensitivity"]} == set(names[1:])
    assert "sensitivity" not in ac.without_coupled(spec, names)
    assert ac.without_coupled(spec, []) is spec and spec["sensitivity"]["inputs"] == names
    assert asyncio.run(av.check(spec, "Topic", call)) == {"issue": ""}


@pytest.mark.parametrize("spec", [TRANSIT, FIELD])
def test_calculation_goes_under_the_worked_example(spec):
    assert assign(page_spec(TASKS), ac.solve(spec))["analysisSection"] == 1
    assert assign(page_spec(TASKS[:1] + TASKS[2:]), ac.solve(spec))["analysisSection"] == 0


@pytest.mark.parametrize("spec,checked,unchecked,word", CASES)
def test_diagrams_show_only_performed_checks(spec, checked, unchecked, word):
    out = ac.solve(spec)
    assert ds.unperformed_check("flow", ["Inputs", "Fatigue Check"], out)
    assert not ds.unperformed_check("flow", ["Inputs", f"{word} Check", "Sensitivity check", "Final check", "Check Done", "State check"], out)
    side = {"leftTitle": "Method Advantages", "leftPoints": ["Fatigue check"],
            "rightTitle": "Model Limitations", "rightPoints": ["Corrosion check"]}
    assert "Fatigue" in ds.unperformed_check("compare", side, out)
    assert not ds.unperformed_check("compare", dict(side, leftPoints=[f"{word} check"]), out)
    plan = report(("Results", "The procedure applies the governing relation."))
    plan["body"][0][2].append(["fig", "flow", "Steps.", ["Inputs", "Fatigue Check"]])
    assert "diagrams_and_charts" in sa.audit(plan, {"analysisSpec": spec})


@pytest.mark.parametrize("spec,checked,unchecked,word", CASES)
def test_prose_claims_only_performed_checks(spec, checked, unchecked, word):
    out = ac.solve(spec)
    wrong = f"This illustrative analysis proceeds by checking {checked} and {unchecked} against design limits."
    right = f"This illustrative analysis proceeds by checking {checked} against design limits."
    with entailment.scope(ON):
        assert unchecked in ac.unsupported_relation(wrong, out)
        assert not ac.unsupported_relation(right, out)
        assert not ac.unsupported_relation(f"Planners check {unchecked} against design limits.", out)
    assert not ac.unsupported_relation(wrong, out)
    assert "numerical_accuracy" in sa.audit(report(("Results", wrong)), {"analysisSpec": spec})


@pytest.mark.parametrize("spec", [TRANSIT, FIELD])
def test_audit_flags_a_misplaced_calculation(spec):
    calc = ac.solve(spec)["paragraphs"][1]
    lead = "The procedure applies the governing relation."
    assert "set aside" in str(sa.audit(report(("4.1 Operation", calc), ("4.2 Worked Example", lead)),
                                       {"analysisSpec": spec}))
    assert "set aside" not in str(sa.audit(report(("4.1 Operation", lead), ("4.2 Worked Example", calc)),
                                           {"analysisSpec": spec}))


def test_audit_flags_crowded_sections():
    long = " ".join(["water"] * 40)
    assert "fewer than 30" in str(sa.audit(report(*[(f"Part {i}", "Short text here.") for i in range(6)])))
    assert "fewer than 30" not in str(sa.audit(report(*[(f"Part {i}", long) for i in range(6)])))


@pytest.mark.parametrize("spec", [TRANSIT, FIELD])
def test_chart_sentence_is_protected_and_sits_with_results(spec):
    from portal.pdf_engine import independent_review as review, planner
    out = ac.solve(spec)
    own = planner.clean(ac.chart_sentence(ac.chart_series(out)), kind="caseStudy")
    plan = report(("7.2 Benefits", own))
    assert review.protected_blocks(plan, out) == set()
    with entailment.scope(ON):
        assert review.protected_blocks(plan, out) == {"1.1"}
        assert review.protected_blocks(report(("7.2 Benefits", own + " Extra.")), out) == set()
    fig = ("fig", "bar", "Values.", {})
    blocks = [("h", "7.1 Results"), ("p", "R"), ("h", "7.2 Benefits"), ("p", "B"), ("p", own), fig]
    assert planner.chart_under_results(blocks)[2:5] == [("p", own), fig, ("h", "7.2 Benefits")]
    other = [("h", "6. Methodology"), ("p", own), fig]
    assert planner.chart_under_results(list(other)) == other
