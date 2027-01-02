"""Identity-based recovery expectations, code/analysis alignment, forced transitions and repair paths."""

import ast
import asyncio
import copy
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from portal.pdf_engine import academic_plan as plan
from portal.pdf_engine import analysis_chain, code_boundaries, code_layout
from portal.pdf_engine.code_evidence import check_code
from tests.test_v15_code_recovery import CASE, LOCKOUT, ORIGINAL, SPEC, checks, code, corrected_spec

ALIGNED = json.loads((Path(__file__).parent / "fixtures" / "live9e_aligned.json").read_text(encoding="utf8"))
GOOD = ALIGNED["code"]["source"]
GOOD_SPEC = ALIGNED["analysis"]
INPUTS = [ORIGINAL] + CASE["repairs"]
IDS = [f"CODE-0{i}" for i in range(9)]
BEFORE = analysis_chain.solve(SPEC)
AFTER = analysis_chain.solve(corrected_spec())
GOOD_ANALYSIS = analysis_chain.solve(GOOD_SPEC)

# (lines, widest line, recovered) after recover_code, for each recorded input.
EXPECTED = {
    "CODE-00": (23, 57, False),
    "CODE-01": (18, 63, True),
    "CODE-02": (17, 70, True),
    "CODE-03": (17, 63, True),
    "CODE-04": (18, 63, True),
    "CODE-05": (18, 55, True),
    "CODE-06": (17, 67, True),
    "CODE-07": (18, 54, True),
    "CODE-08": (18, 57, True),
}


def drive(answer, replies):
    """Run academic_plan.create with scripted replies. Returns (result or error, calls)."""
    calls, replies = [], list(replies)

    async def call(prompt, payload):
        calls.append((prompt, copy.deepcopy(payload)))
        if prompt.startswith("ACADEMIC PREWRITING PLAN"):
            return copy.deepcopy(answer)
        assert replies, "unexpected extra call: " + prompt[:80]
        return copy.deepcopy(replies.pop(0))

    with patch.object(plan, "outline", return_value=CASE["sections"]):
        try:
            result = asyncio.run(plan.create(
                {"kind": CASE["kind"], "input": CASE["topic"], "notes": ""}, [],
                {"disciplines": CASE["disciplines"]}, {"entries": CASE["entries"], "expansion": 4},
                call, [], [], []))
        except plan.RecoverableAcademicError as exc:
            result = exc
    return result, calls


def answer(source, spec=GOOD_SPEC):
    return dict(copy.deepcopy(CASE["answer"]), analysis=copy.deepcopy(spec), code=code(source))


def validate(source, spec=GOOD_SPEC):
    return plan.validate(answer(source, spec), CASE["sections"], CASE["entries"], CASE["topic"], CASE["disciplines"])


def shared_lines(source):
    lines = [n.lineno for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Assert)]
    return len(lines) != len(set(lines))


def test_runs_the_production_pipeline():
    assert os.environ.get("SRIT_ACADEMIC_PIPELINE") == "1" and plan.enabled()


# ------------------------------------------------------------------ identity-based component expectations

@pytest.mark.parametrize("analysis", [BEFORE, AFTER], ids=["before", "after"])
@pytest.mark.parametrize("case", IDS)
def test_each_recorded_input_has_its_own_recovery_outcome(case, analysis):
    source = INPUTS[IDS.index(case)]
    lines, width, ok = EXPECTED[case]
    out = plan.recover_code(source, analysis)
    assert (len(out.splitlines()), max(map(len, out.splitlines()))) == (lines, width)
    issue = plan.code_issue(out, analysis, planning=True)
    assert (issue == "") is ok
    assert out == plan.recover_code(source, analysis)
    if not ok:
        assert out == source and issue == plan.CODE_LIMIT_MESSAGE
        return
    assert checks(out) == checks(source.replace("for _ in", "for i in"))
    assert ".clear()" in out and not shared_lines(out)
    assert code_boundaries.boundary_issue(out) == ""
    assert "tSleep" not in plan.code_parameter_issue(source, analysis)


def test_unused_underscore_loop_variable_is_renamed():
    src = "def total(xs):\n    return sum(xs)\nassert total([2 for _ in range(3)]) == 6"
    out = plan.recover_code(src, None)
    assert out == src.replace("for _ in", "for i in")
    taken = "i = 2\n" + src.replace("[2 for", "[i for")
    out = plan.recover_code(taken, None)
    assert "for j in" in out and check_code(out)["status"] == "executed"
    pairs = "def f(ps):\n    return [b for _, b in ps]\nassert f([(1, 2)]) == [2]"
    assert check_code(plan.recover_code(pairs, None))["status"] == "executed"


def test_used_underscore_variable_is_left_alone():
    src = "def f(n):\n    return [_ for _ in range(n)]\nassert f(2) == [0, 1]"
    assert plan.recover_code(src, None) == src
    assert plan.code_issue(src, None, planning=True)


def test_assertions_sharing_a_line_are_separated():
    src = "def f(x):\n    return x + 1\nassert f(1) == 2; assert f(2) == 3"
    assert "own line" in plan.code_issue(src, None, planning=True)
    out = plan.recover_code(src, None)
    assert not shared_lines(out) and code_layout.same_program(src, out)
    assert plan.code_issue(src, None) == ""  # Saved plans keep their earlier acceptance.


# ------------------------------------------------------------------ limits

def sized(lines=None, width=None, chars=None):
    head = ["def f(x):", "    return x + 1"]
    body = [f"assert f({i}) == {i + 1}" for i in range((lines or 18) - 2)]
    out = head + body
    if width:
        out[-1] = out[-1] + "  # " + "w" * (width - len(out[-1]) - 4)
    if chars:
        extra = chars - len("\n".join(out))
        for i in range(2, len(out)):
            take = min(extra, 75 - len(out[i]))
            if take >= 5:
                out[i] += "  # " + "c" * (take - 4)
                extra -= take
        assert extra == 0
    return "\n".join(out)


@pytest.mark.parametrize("kw,ok", [
    (dict(lines=17), True), (dict(lines=18), True), (dict(lines=19), False),
    (dict(width=74), True), (dict(width=75), True), (dict(width=76), False),
    (dict(chars=1099), True), (dict(chars=1100), True), (dict(chars=1101), False),
])
def test_code_limits_at_their_bounds(kw, ok):
    src = sized(**kw)
    assert check_code(src)["status"] == "executed"
    assert (plan.code_size_issue(src) == "") is ok
    assert code_layout.fits(src) is ok
    assert (plan.code_issue(src, None, planning=True) == "") is ok
    assert checks(plan.recover_code(src, None)) == checks(src)


def test_tab_counts_as_eight_columns():
    src = "def f(x):\n\treturn x + 1  # " + "w" * 52
    src += "\nassert f(1) == 2"
    assert len(src.splitlines()[1].expandtabs(8)) == 76 and plan.code_size_issue(src)
    assert plan.code_size_issue(src.replace("w", "", 1)) == ""


def test_guidance_is_not_a_limit():
    assert plan.code_issue(sized(lines=18, width=75), None, planning=True) == ""


# ------------------------------------------------------------------ alignment of executed behaviour

@pytest.mark.parametrize("case", IDS[1:])
def test_recorded_window_contradicts_the_ten_failure_model(case):
    from portal.pdf_engine import code_alignment

    out = plan.recover_code(INPUTS[IDS.index(case)], AFTER)
    issue = code_alignment.issue(out, AFTER)
    assert "3" in issue and "nFailMax = 10" in issue and "same mechanism" in issue
    with pytest.raises(ValueError, match="nFailMax = 10"):
        validate(INPUTS[IDS.index(case)], corrected_spec())


def test_aligned_fixture_passes_without_repair():
    from portal.pdf_engine import code_alignment

    assert code_alignment.issue(GOOD, GOOD_ANALYSIS) == ""
    result, calls = drive(answer(GOOD), [])
    assert len(calls) == 1 and result["code"]["source"] == GOOD
    assert result["analysisSpec"]["assumptions"] == GOOD_SPEC["assumptions"]


def test_off_by_one_threshold_is_rejected():
    from portal.pdf_engine import code_alignment

    off = GOOD.replace(">= 10", "> 10").replace("range(8)] == ['FAILURE'] * 8", "range(9)] == ['FAILURE'] * 9")
    assert check_code(off)["status"] == "executed"
    assert "11" in code_alignment.issue(off, GOOD_ANALYSIS)


def test_consecutive_and_window_policies_contradict_accumulation():
    from portal.pdf_engine import code_alignment

    consecutive = GOOD.replace("st['n'] += 0 if ok else 1", "st['n'] = 0 if ok else st['n'] + 1")
    assert "consecutive" in code_alignment.issue(consecutive, GOOD_ANALYSIS)
    window = ("from collections import deque\ndef breaker(ok, st, w):\n"
              "    if st['s'] == 'OPEN': return 'NO'\n    w.append(ok)\n"
              "    if w.count(False) >= 10: st['s'] = 'OPEN'; return 'OPEN'\n    return 'GO'\n"
              "st, w = {'s': 'CLOSED'}, deque(maxlen=12)\n"
              "assert [breaker(False, st, w) for i in range(10)][-1] == 'OPEN'")
    assert "window" in code_alignment.issue(window, GOOD_ANALYSIS)


def test_alignment_applies_to_other_guards():
    from portal.pdf_engine import code_alignment

    lock = plan.recover_code(LOCKOUT, None)

    def model(n, meaning="Failed login attempts before lockout"):
        return analysis_chain.solve(dict(
            type="chain", assumptions="Illustrative lockout policy.",
            inputs=dict(k=dict(value=n, unit="1", meaning=meaning),
                        t=dict(value=60, unit="s", meaning="Lockout duration")),
            steps=[dict(symbol="a", label="Attempts per lockout period", expression="k / t", unit="1/s"),
                   dict(symbol="b", label="Attempts in two periods", expression="2 * k", unit="1")]))

    assert code_alignment.issue(lock, model(3)) == ""
    assert "k = 5" in code_alignment.issue(lock, model(5))
    # An unrelated count is not a trip threshold.
    assert code_alignment.issue(lock, model(5, "Number of servers in the cluster")) == ""


def test_counter_without_mode_is_measured():
    from portal.pdf_engine import code_alignment

    src = ("def call(ok, st):\n    if st['n'] >= 4: return 'BLOCKED'\n    if not ok: st['n'] += 1\n"
           "    return 'OK' if ok else 'FAIL'\nst = {'n': 0}\nassert call(False, st) == 'FAIL'")
    assert "nFailMax = 10" in code_alignment.issue(src, GOOD_ANALYSIS)


def test_stateless_example_is_not_judged():
    from portal.pdf_engine import code_alignment

    src = "def share(p, up, cycle):\n    return (1 - p) * up / cycle\nassert share(0.5, 1, 4) == 0.125"
    assert code_alignment.issue(src, GOOD_ANALYSIS) == ""


def test_oversized_example_also_reports_misalignment():
    with pytest.raises(plan.CodeIssue) as err:
        validate(ORIGINAL, corrected_spec())
    assert "remove at least" in str(err.value) and "nFailMax = 10" in str(err.value)


def test_saved_misaligned_code_is_repaired():
    saved = dict(code=code(plan.recover_code(CASE["repairs"][1], AFTER)), analysis=GOOD_ANALYSIS,
                 disciplines=["software"])
    issue = plan.planned_code_issue(saved["code"]["source"], GOOD_ANALYSIS)
    assert "nFailMax = 10" in issue

    async def call(prompt, payload):
        return {"code": code(GOOD)}

    fixed = asyncio.run(plan.repair_saved_code(saved, {"input": CASE["topic"]}, call, issue))
    assert fixed["code"]["source"] == GOOD


def test_ambiguous_match_reaches_the_reviewer():
    from portal.pdf_engine import independent_review

    src = "threshold = 3\n" + GOOD.replace("assert breaker(True, st) == 'SUCCESS'\n", "")
    result = validate(src)
    notes = result["code"]["review"]
    assert any("threshold" in n and "nFailMax" in n for n in notes)
    shown = independent_review._effective_planned_objectives(result, result["analysis"])
    assert shown["codeReview"] == notes
    assert "codeReview" not in independent_review._effective_planned_objectives(validate(GOOD), GOOD_ANALYSIS)


# ------------------------------------------------------------------ externally forced transitions

def test_forced_half_open_transition_is_stated():
    from portal.pdf_engine import code_alignment, planner

    result = validate(GOOD)
    assert "external timer" in result["code"]["note"] and "HALF-OPEN" in result["code"]["note"]
    label = code_alignment.label(result["code"])
    assert len(label) <= 64 and "HALF-OPEN" in label and "timer" in label.lower()
    assert planner._clean_code_snippet(GOOD, label)[2] == label
    spec = dict(pageId=0, requirements=["Methodology"], draw=False, targetWords=300, sectionWords=[300])
    specs = [dict(spec, pageId=i, requirements=["Introduction" if i == 0 else "Methodology"]) for i in range(3)]
    planner._assign_academic_analysis(specs, result, "caseStudy", 2)
    assert any("external timer" in s.get("codeInstruction", "") for s in specs)


@pytest.mark.parametrize("case", IDS[1:])
def test_every_recovered_example_states_its_forced_transition(case):
    from portal.pdf_engine import code_alignment

    out = plan.recover_code(INPUTS[IDS.index(case)], AFTER)
    assert "HALF" in code_alignment.forced_note(out)


def test_other_forced_transitions_are_generalised():
    from portal.pdf_engine import code_alignment, planner

    src = ("def door(cmd, d):\n    if d['mode'] == 'maintenance': return 'held'\n"
           "    d['mode'] = 'open' if cmd == 'push' else 'shut'\n    return d['mode']\n"
           "d = {'mode': 'shut'}\nassert door('push', d) == 'open'\nd['mode'] = 'maintenance'\n"
           "assert door('push', d) == 'held'")
    note = code_alignment.forced_note(src)
    assert "maintenance" in note and "outside" in note
    label = code_alignment.label(dict(code(src), note=note))
    assert len(label) <= 64 and planner._clean_code_snippet(src, label)[2] == label


def test_self_driven_and_setup_only_examples_need_no_note():
    from portal.pdf_engine import code_alignment

    assert code_alignment.forced_note(plan.recover_code(LOCKOUT, None)) == ""
    assert code_alignment.label(code(LOCKOUT)) == "Python · Illustrative implementation"
    plain = "def get(cfg):\n    return cfg['color']\nc = {'color': 'red'}\nassert get(c) == 'red'\nc['color'] = 'blue'\nassert get(c) == 'blue'"
    assert code_alignment.forced_note(plain) == ""


# ------------------------------------------------------------------ repair paths through create

MALFORMED = {"code": "def breaker(ok, st):"}
SYNTAX = {"code": code(GOOD.replace("def breaker(ok, st):", "def breaker(ok, st)"))}
# Runs and passes its own assertions, but trips one event early.
WRONG = {"code": code(GOOD.replace(">= 10", ">= 9").replace("range(8)] == ['FAILURE'] * 8",
                                                             "range(7)] == ['FAILURE'] * 7"))}
RIGHT = {"code": code(GOOD)}
HARD = {"CODE-00": INPUTS[0], "CODE-02": INPUTS[2], "CODE-06": INPUTS[6]}


def test_wrong_reply_is_superficially_valid():
    assert plan.code_issue(WRONG["code"]["source"], GOOD_ANALYSIS, planning=True) == ""


@pytest.mark.parametrize("case", ["CODE-02", "CODE-06"])
def test_deterministic_path_costs_no_calls(case):
    """With an analysis that counts the same three events, the component recovery is the whole repair."""
    spec = copy.deepcopy(GOOD_SPEC)
    spec["inputs"]["nFailMax"]["value"] = 3
    spec["assumptions"] = "Burst of back-to-back failures during an outage, so every failure falls in the window."
    spec["inputs"]["failRate"]["value"] = 1
    spec["steps"][-1] = dict(symbol="okShare", label="Fraction of time closed", expression="tToOpen / totalCycle",
                             unit="1")
    spec["checks"] = []
    result, calls = drive(answer(HARD[case], spec), [])
    assert len(calls) == 1
    assert result["code"]["source"] == plan.recover_code(HARD[case], analysis_chain.solve(spec))


@pytest.mark.parametrize("case", HARD)
def test_corrected_reply_completes(case):
    result, calls = drive(answer(HARD[case]), [RIGHT])
    assert len(calls) == 2 and result["code"]["source"] == GOOD
    assert "nFailMax = 10" in calls[1][0]
    assert calls[1][1]["previousCode"]["source"] == HARD[case]
    assert result["analysis"]["steps"][-1]["value"] == pytest.approx(1 / 502)


@pytest.mark.parametrize("bad", [MALFORMED, SYNTAX, WRONG], ids=["malformed", "syntax", "wrong"])
@pytest.mark.parametrize("case", HARD)
def test_bad_reply_then_corrected_reply(case, bad):
    result, calls = drive(answer(HARD[case]), [bad, RIGHT])
    assert len(calls) == 3 and result["code"]["source"] == GOOD
    reason = lambda prompt: prompt.rsplit("Correct this", 1)[-1]
    assert reason(calls[2][0]) != reason(calls[1][0])
    if bad is WRONG:
        assert "trips after 9" in reason(calls[2][0])


@pytest.mark.parametrize("case", HARD)
def test_exhaustion_stays_within_budget(case):
    result, calls = drive(answer(HARD[case]), [WRONG, WRONG])
    assert isinstance(result, plan.RecoverableAcademicError) and len(calls) == 3
    result, calls = drive(answer(HARD[case]), [MALFORMED, MALFORMED])
    assert isinstance(result, plan.RecoverableAcademicError) and len(calls) == 3


def test_recorded_case_completes_with_the_aligned_fixture():
    result, calls = drive(CASE["answer"], [ALIGNED])
    assert len(calls) == 2 and calls[1][0].startswith("ACADEMIC ANALYSIS REPAIR")
    assert "(1 - failRate)" in calls[1][0] and "nFailMax = 10" in calls[1][0]
    assert result["code"]["source"] == GOOD
