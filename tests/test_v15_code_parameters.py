"""Code constants and loop bounds are compared only with analysis inputs of the same role."""

import copy
import json
from pathlib import Path

import pytest

from portal.pdf_engine import academic_plan as plan, analysis_chain, code_parameters
from tests.test_v15_bloom_consistency import BLOOM, THREE_HASH_CODE

CASE = json.loads((Path(__file__).parent / "fixtures" / "live9e_code_recovery.json").read_text(encoding="utf-8"))
SPEC = copy.deepcopy(CASE["answer"]["analysis"])
SPEC["steps"][-1]["expression"] = "(1 - failRate) * tToOpen / totalCycle"
ANALYSIS = analysis_chain.solve(SPEC)
HASHES = analysis_chain.solve(BLOOM)


def issue(src, analysis=ANALYSIS):
    return plan.code_parameter_issue(src, analysis)


@pytest.mark.parametrize("name", ["state", "ctx", "sleep", "window", "failures"])
def test_renaming_a_parameter_does_not_bind_a_test_loop(name):
    assert issue(f"def checker({name}):\n    return {name}\n"
                 "assert [checker(False) for i in range(3)] == [False]*3") == ""


@pytest.mark.parametrize("src", [CASE["repairs"][1], CASE["repairs"][5]])
def test_recorded_test_loops_are_not_durations(src):
    assert issue(src) == ""


@pytest.mark.parametrize("src", [
    "tSleep = 3", "nFailMax = 3", "nFailMax = 5", "T_SLEEP = 3", "sleep_time = 3", "failure_threshold = 5",
    "max_failures = 3", "base = 3\ntSleep = base", "def f():\n    nFailMax = 3\n    return nFailMax",
    "def f(x, tSleep=3):\n    return x", "cfg = {'fail_threshold': 3}", "sleep_ms = 3000",
])
def test_true_mismatches_are_rejected(src):
    assert "same configuration" in issue(src)


@pytest.mark.parametrize("src", [
    "tSleep = 5", "nFailMax = 10", "sleep_time = 5", "sleep_ms = 5000", "failure_threshold = 10",
    "failures = 0\nfailures += 1", "state_count = 3", "window_size = 4", "request_count = 3",
    "fail_window = 4", "open_count = 2",
])
def test_matching_or_unrelated_values_pass(src):
    assert issue(src) == ""


def test_wrong_bound_equal_to_another_input_is_rejected():
    spec = copy.deepcopy(BLOOM)
    spec["inputs"]["r"] = {"value": 3, "unit": "count", "meaning": "storage replicas"}
    spec["steps"].append({"symbol": "R", "label": "Replicated bits", "expression": "r * m1", "unit": "bits"})
    assert "k = 7" in issue(THREE_HASH_CODE, analysis_chain.solve(spec))


def test_nested_loops_bind_only_the_related_bound():
    src = "def hash_of(x, i):\n    return x + i\ndef run(xs):\n    for row in range(4):\n" \
          "        for i in range({n}):\n            hash_of(row, i)\n"
    assert "3 times" in issue(src.format(n=3), HASHES)
    assert issue(src.format(n=7), HASHES) == ""


def test_ambiguous_names_stay_reviewable():
    found = code_parameters.assess("threshold = 3", ANALYSIS)
    assert not found["conflicts"] and found["ambiguous"][0]["symbol"] == "nFailMax"
