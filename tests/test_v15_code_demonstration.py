import asyncio

import pytest

from portal.pdf_engine import academic_plan, independent_review
from portal.pdf_engine.code_evidence import check_code, demonstration_issue
from tests.test_v15_academic import ENTRIES, SECTIONS, planning_answer
from tests.test_v15_protected_layout import analysis_plan


UNCALLED = "def double(x):\n return min([x], key=lambda y: y)\n"


@pytest.mark.parametrize("source", [
    UNCALLED,
    "def double(x):\n return 2 * x\nprint(3)",
    "x = 3\nassert True",
])
def test_planned_code_must_demonstrate_behavior(source):
    if source == UNCALLED:
        # Defining a function does not execute or verify its body.
        assert check_code(source)["status"] == "executed"
    with pytest.raises(ValueError):
        academic_plan.validate(
            planning_answer(code={"language": "Python", "source": source}),
            SECTIONS, ENTRIES, "Sorting algorithm", ["software"],
        )


@pytest.mark.parametrize("branch, reason", [
    (" try:\n  y = 1\n except ValueError:\n  y = 2", "Try"),
    (" import os", "heapq, math and collections"),
    (" y = x.__class__", "Private attributes"),
    (" y = (z := 3)", "NamedExpr"),
])
def test_unsupported_syntax_in_unexecuted_branch_is_rejected(branch, reason):
    source = f"x = 2\nif x == 3:\n{branch}\nassert x == 2"
    assert reason in demonstration_issue(source)


def test_saved_code_repair_preserves_analysis():
    _, analysis = analysis_plan()
    saved = dict(code={"language": "Python", "source": "def f(x):\n return x + 1"}, analysis=analysis)
    corrected = "def f(x):\n return x + 1\nassert f(2) == 3"

    async def call(prompt, payload):
        return {"code": {"language": "Python", "source": corrected}}

    result = asyncio.run(academic_plan.repair_saved_code(
        saved, {"input": "Increment"}, call, demonstration_issue(saved["code"]["source"]),
    ))
    assert result["code"]["source"] == corrected
    assert result["analysis"] == analysis
    assert saved["code"]["source"] != corrected


TOOL_DISPATCH = '''def run_agent(goal, tools, limit):
    if not goal or not tools:
        return [], "empty_input"
    plan = [task for task in goal if task in tools]
    if not plan:
        return [], "no_tool"
    log = []
    for i, task in enumerate(plan[:limit]):
        res = tools[task](task)
        log.append((i + 1, task, res))
    status = "done" if len(log) == len(plan) else "budget_hit"
    return log, status
lib = {"s": lambda q: f"f:{q}", "c": lambda q: f"ok:{q}"}
assert run_agent([], lib, 3) == ([], "empty_input")
assert run_agent(["x"], lib, 3) == ([], "no_tool")
log, st = run_agent(["s", "c"], lib, 2)
assert st == "done" and log[1][2] == "ok:c"
'''


def test_dictionary_tool_dispatch_is_verified():
    assert demonstration_issue(TOOL_DISPATCH) == ""
    assert check_code(TOOL_DISPATCH)["status"] == "executed"


def test_failed_assertion_reports_the_compared_values():
    source = "def half(n):\n return n / 2\nassert half(5) == 3"
    issue = demonstration_issue(source)
    assert "An assertion in the code sample failed." in issue
    assert "2.5" in issue
    assert "3" in issue
    assert check_code(source)["status"] == "failed"


def test_calling_a_non_function_from_a_dictionary_is_rejected():
    source = 'ops = {"n": 3}\nassert ops["n"]() == 3'
    assert "Unsupported call" in demonstration_issue(source)


def test_duplicate_calculation_table_is_flagged():
    plan, analysis = analysis_plan()
    rows = analysis["table"]["rows"]
    plan["body"][0][2].append(("table", rows, "", analysis["table"]["title"]))
    plan["body"].append(("Discussion", "", [
        ("h", "Comparison"),
        ("table", [rows[0], ["Outward", "v * t", "12 m"], ["Return", "2 * d", "24 m"]], "", "Another calculation table"),
    ]))
    plan["body"].append(("Conclusion", "", [("p", "Uniform motion gives a proportional distance over time.")]))
    found = independent_review.deterministic(
        plan, dict(input="Uniform motion", kind="caseStudy", notes=""), {}, analysis,
    )
    duplicates = [f for f in found if f["category"] == "repeated calculation"]
    assert [f["section"] for f in duplicates] == ["Comparison"]
