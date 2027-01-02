"""Deterministic code recovery, guard recovery, service-quality ratios and an offline replay."""

import ast
import asyncio
import copy
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from portal.pdf_engine import academic_plan as plan
from portal.pdf_engine import analysis_chain, analysis_validity, code_boundaries, code_layout

CASE = json.loads((Path(__file__).parent / "fixtures" / "live9e_code_recovery.json").read_text(encoding="utf8"))
SPEC = CASE["answer"]["analysis"]
ORIGINAL = CASE["answer"]["code"]["source"]
# The recorded repairs count 3 of 5 failures, so the full planning path needs an aligned repair.
ALIGNED = json.loads((Path(__file__).parent / "fixtures" / "live9e_aligned.json").read_text(encoding="utf8"))


def checks(source):
    return sorted(code_layout.assertions(ast.parse(source)))


LONG = """def grade(score, bonus):
    total = score + bonus
    if total > 100:
        total = 100
    if total >= 90:
        return 'A'
    if total >= 75:
        return 'B'
    if total >= 60:
        return 'C'
    if total >= 40:
        return 'D'
    return 'F'

assert grade(95, 0) == 'A'
assert grade(70, 10) == 'B'
assert grade(60, 0) == 'C'
assert grade(45, 0) == 'D'
assert grade(10, 5) == 'F'
assert grade(99, 50) == 'A'"""


def test_compaction_keeps_the_same_program_and_is_deterministic():
    assert plan.code_size_issue(LONG)
    out = plan.recover_code(LONG, None)
    assert not plan.code_size_issue(out)
    assert code_layout.same_program(LONG, out)
    assert out == plan.recover_code(LONG, None)


def test_long_expression_is_wrapped():
    src = ("def mean_of(first_value, second_value, third_value):\n"
           "    return (first_value + second_value + third_value) / 3\n"
           "assert mean_of(1, 2, 3) == 2")
    src = src.replace(
        "(first_value + second_value + third_value) / 3",
        "round((first_value + second_value + third_value + 0 * first_value + 0 * second_value) / 3, 2)")
    assert plan.code_size_issue(src)
    out = plan.recover_code(src, None)
    assert not plan.code_size_issue(out) and code_layout.same_program(src, out)


def test_rewrites_keep_behaviour_and_assertions():
    tree = ast.parse("import math\ndef f(x):\n    r = abs(x)\n    if r > 2:\n        return 'big'\n"
                     "    return 'small'\nassert f(-3) == 'big'\nassert math.floor(1.5) == 1")
    options = list(code_layout.rewrites(tree))
    assert options
    for option in options:
        assert sorted(code_layout.assertions(option)) == sorted(code_layout.assertions(tree))
        assert code_layout.behaviour(ast.unparse(option)) == code_layout.behaviour(ast.unparse(tree))


def test_transformed_code_is_boundary_tested_again():
    seen = []

    def reject(source):
        seen.append(source)
        return "Boundary check failed: synthetic"

    with patch.object(code_boundaries, "boundary_issue", reject):
        assert plan.recover_code(LONG, None) == plan.fit_generated_code(LONG)
    assert seen


def test_failing_assertion_is_never_recovered_away():
    bad = LONG.replace("grade(10, 5) == 'F'", "grade(10, 5) == 'A'")
    assert plan.code_issue(plan.recover_code(bad, None), None, planning=True)


LOCKOUT = """def login(ok, acct):
    if acct['mode'] == 'locked':
        if ok:
            acct['mode'] = 'active'
            return 'unlocked'
        return 'denied'
    if not ok:
        acct['fails'] += 1
        if acct['fails'] >= 3:
            acct['mode'] = 'locked'
            return 'locked'
        return 'wrong'
    return 'in'
a = {'mode': 'active', 'fails': 0}
assert [login(False, a) for i in [1, 2, 3]] == ['wrong', 'wrong', 'locked']
assert login(True, a) == 'unlocked'"""

MONITOR = """def probe(status, node):
    if node['health'] == 'down':
        if status == 'up':
            node['health'] = 'healthy'
        return node['health']
    node['errors'].append(status)
    if node['errors'].count('down') >= 2:
        node['health'] = 'down'
    return node['health']
n = {'health': 'healthy', 'errors': []}
assert probe('down', n) == 'healthy'
assert probe('down', n) == 'down'
assert probe('up', n) == 'healthy'"""


@pytest.mark.parametrize("source", [LOCKOUT, MONITOR])
def test_stale_guard_state_is_found_and_cleared(source):
    assert "after recovering" in code_boundaries.boundary_issue(source)
    fixed = plan.recover_code(source, None)
    assert fixed != source
    assert not code_boundaries.boundary_issue(fixed)
    assert checks(fixed) == checks(source)


def test_correct_guard_and_unrelated_state_pass():
    good = LOCKOUT.replace("acct['mode'] = 'active'", "acct['mode'] = 'active'\n            acct['fails'] = 0")
    assert not code_boundaries.boundary_issue(good)
    tank = """def pour(fill, t):
    if t['mode'] == 'full' and not fill:
        t['level'] -= 1
        t['mode'] = 'filling'
    elif fill:
        t['level'] += 1
        if t['level'] >= 3:
            t['mode'] = 'full'
    return t['mode']
t = {'mode': 'filling', 'level': 0}
assert pour(True, t) == 'filling'
assert pour(True, t) == 'filling'
assert pour(True, t) == 'full'
assert pour(False, t) == 'filling'"""
    assert "after recovering" not in code_boundaries.boundary_issue(tank)


def chain(expression, label="Effective availability", meaning="Request failure probability", p=0.2, unit="1"):
    return analysis_chain.solve(dict(
        type="chain", assumptions="Illustrative duty cycle of a monitored link.",
        inputs=dict(rate=dict(value=50, unit="1/s", meaning="Packet arrival rate"),
                    p=dict(value=p, unit=unit, meaning=meaning),
                    k=dict(value=5, unit="1", meaning="Errors tolerated before shutdown"),
                    rest=dict(value=2, unit="s", meaning="Shutdown duration")),
        steps=[dict(symbol="up", label="Time before shutdown", expression="k / (rate * p)", unit="s"),
               dict(symbol="q", label=label, expression=expression, unit="1")]))


@pytest.mark.parametrize("expression,label,meaning", [
    ("up / (up + rest)", "Effective availability", "Request failure probability"),
    ("(rate * up) / (rate * (up + rest))", "Request success rate", "Packet error rate"),
    ("up / (up + rest)", "Fraction of successful requests", "Timeout fraction"),
])
def test_duty_fraction_is_not_a_success_ratio(expression, label, meaning):
    assert "multiply that share by (1 - p)" in analysis_validity.issue(chain(expression, label, meaning))


@pytest.mark.parametrize("expression,label", [
    ("(1 - p) * up / (up + rest)", "Effective availability"),
    ("(up - p * up) / (up + rest)", "Request success rate"),
    ("up / (up + rest)", "Fraction of time the link is up"),
])
def test_discounted_or_honestly_labelled_ratio_passes(expression, label):
    assert not analysis_validity.issue(chain(expression, label))


def test_classical_availability_passes():
    solved = analysis_chain.solve(dict(
        type="chain", assumptions="Steady-state availability.",
        inputs=dict(mttf=dict(value=990, unit="h", meaning="Mean time to failure"),
                    mttr=dict(value=10, unit="h", meaning="Mean time to repair")),
        steps=[dict(symbol="cycle", label="Mean cycle length", expression="mttf + mttr", unit="h"),
               dict(symbol="a", label="Steady-state availability", expression="mttf / cycle", unit="1")]))
    assert not analysis_validity.issue(solved)


# ------------------------------------------------------------------ offline replay of the failed live case

def corrected_spec():
    spec = copy.deepcopy(SPEC)
    spec["steps"][-1]["expression"] = "(1 - failRate) * tToOpen / totalCycle"
    return spec


def replay(answer, replies):
    calls = []

    async def call(prompt, payload):
        calls.append((prompt, payload))
        if prompt.startswith("ACADEMIC PREWRITING PLAN"):
            return copy.deepcopy(answer)
        return copy.deepcopy(replies.pop(0))

    with patch.object(plan, "outline", return_value=CASE["sections"]):
        result = asyncio.run(plan.create(
            {"kind": CASE["kind"], "input": CASE["topic"], "notes": ""}, [],
            {"disciplines": CASE["disciplines"]}, {"entries": CASE["entries"], "expansion": 4},
            call, [], [], []))
    return result, calls


def code(source):
    return {"language": "Python", "source": source}


def test_replay_recovers_most_recorded_examples():
    solved = analysis_chain.solve(SPEC)
    examples = [ORIGINAL] + CASE["repairs"]
    recovered = 0
    for source in examples:
        out = plan.recover_code(source, solved)
        if not plan.code_issue(out, solved, planning=True):
            recovered += 1
            assert checks(out) == checks(code_layout.renamed_discards(source))
            assert ".clear()" in out
    assert recovered >= 6


def test_replay_rejects_the_availability_claim_and_completes():
    with pytest.raises(ValueError, match="availEff"):
        plan.validate(copy.deepcopy(CASE["answer"]), CASE["sections"], CASE["entries"], CASE["topic"],
                      CASE["disciplines"])
    result, calls = replay(CASE["answer"], [{"analysis": corrected_spec(), "code": ALIGNED["code"]}])
    assert plan.CODE_GUIDANCE in calls[0][1]["guidance"]
    assert calls[1][0].startswith("ACADEMIC ANALYSIS REPAIR") and "(1 - failRate)" in calls[1][0]
    assert result["code"]["status"] == "executed"
    assert result["analysis"]["steps"][-1]["value"] == pytest.approx(0.01 / 5.02)


def test_replay_code_repair_path():
    answer = dict(copy.deepcopy(CASE["answer"]), analysis=corrected_spec())
    result, calls = replay(answer, [{"code": ALIGNED["code"]}])
    assert calls[1][0].startswith("ACADEMIC CODE REPAIR")
    assert "after recovering" in calls[1][0] and "remove at least" in calls[1][0]
    assert checks(result["code"]["source"]) == checks(ALIGNED["code"]["source"])


def test_replay_never_accepts_dropped_assertions_or_missing_code():
    weak = code("def f(x):\n    return x + 1\nassert f(1) == 2")
    with pytest.raises(plan.RecoverableAcademicError):
        replay(CASE["answer"], [{"analysis": corrected_spec(), "code": weak}, {"code": weak}])
    with pytest.raises(plan.RecoverableAcademicError):
        replay(CASE["answer"], [{"analysis": corrected_spec(), "code": None}, {"code": None}])
