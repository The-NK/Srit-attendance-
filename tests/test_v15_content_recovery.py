"""General recovery of repetition, figure references, SDG naming and stage failures."""

import copy

from portal.pdf_engine import content_recovery, independent_review
from portal.pdf_engine.code_evidence import demonstration_issue
from portal.pdf_engine.subject_review import restore_example, validate_example


FIRST = (
    "An AI agent is characterized as a self-directed software entity that senses, reasons, "
    "and executes actions to accomplish targeted adaptive tasks [1]."
)
AGAIN = (
    "AI agents are defined as autonomous software entities that perceive, reason, and execute "
    "actions to finish adaptively directed tasks [1]."
)
OTHER = (
    "Modern agentic systems process broad objectives by breaking them into targeted subtasks "
    "and coordinating role assignments across automated workflows [1]."
)


def _plan(*blocks):
    return {
        "title": "Agent study",
        "academicPlan": {"version": 15},
        "evidenceContract": {"academicVersion": 15},
        "body": [("Introduction", "", list(blocks))],
    }


def test_later_definition_of_the_same_subject_is_removed():
    plan = _plan(("h", "1.1 Overview"), ("p", FIRST + " " + OTHER + " " + AGAIN))
    assert content_recovery.drop_repeated_definitions(plan)
    text = plan["body"][0][2][1][1]
    assert FIRST in text
    assert AGAIN not in text
    assert OTHER in text


def test_distinct_definitions_are_kept():
    plan = _plan(
        ("h", "1.1 Overview"),
        ("p", FIRST + " " + OTHER),
        ("h", "1.2 Concepts"),
        ("p", "A tool registry is defined as the table that maps a task name to the function that performs it."),
    )
    before = copy.deepcopy(plan)
    assert not content_recovery.drop_repeated_definitions(plan)
    assert plan == before


def test_unreferenced_figures_are_named_in_prose():
    plan = _plan(
        ("h", "1.1 Overview"),
        ("p", FIRST + " " + OTHER),
        ("fig", "flow", "Workflow of perception and action.", ["Perceive", "Act"]),
    )
    assert content_recovery.missing_figure_references(plan) == [1]
    assert content_recovery.ensure_figure_references(plan)
    assert content_recovery.missing_figure_references(plan) == []
    assert "Figure 1" in plan["body"][0][2][1][1]


def test_mini_render_input_keeps_the_selected_sdg():
    from tests.test_quality_gate import _make_render_input

    prepared = _make_render_input("mini", sdgs=["9"])
    assert prepared["sdgs"] == "9"
    assert prepared["notes"] == ""


def test_seminar_still_requires_selected_sdgs():
    from tests.test_quality_gate import _make_render_input

    try:
        _make_render_input("seminar", sdgs=[])
    except ValueError as exc:
        assert "SDG" in str(exc)
    else:
        raise AssertionError("Seminar generation accepted an empty SDG selection.")


def test_sdg_section_must_name_the_selected_goal():
    plan = _plan(
        ("h", "1.5 Sustainable development goals addressed"),
        ("p", "Fault-tolerant multi-agent software needs isolated execution and automated recovery."),
    )
    issue = content_recovery.sdg_alignment_issue(plan, {"sdgs": "9"})
    assert "SDG 9" in issue
    plan["body"][0][2][1] = (
        "p",
        "The project connects to SDG 9 by treating dependable agent infrastructure as an innovation concern.",
    )
    assert content_recovery.sdg_alignment_issue(plan, {"sdgs": "9"}) == ""


def test_generated_sdg_section_names_the_selected_goal():
    plan = _plan(
        ("h", "1.5 Sustainable development goals addressed"),
        ("p", "Fault-tolerant multi-agent software needs isolated execution and automated recovery."),
    )
    assert content_recovery.ensure_sdg_alignment(plan, {"sdgs": ["9"], "input": "AI Agents"})
    text = plan["body"][0][2][1][1]
    assert "SDG 9, Industry, Innovation and Infrastructure," in text
    assert "AI Agents" in text
    assert content_recovery.sdg_alignment_issue(plan, {"sdgs": ["9"]}) == ""


def test_unverified_sensitivity_claim_and_heading_are_removed():
    plan = _plan(
        ("h", "4.3 Performance Metrics and Sensitivity"),
        ("p", (
            "Quantitative evaluations measure execution latency and task completion. "
            "Qualitative assessments evaluate tool use and reasoning coherence. "
            "Sensitivity analysis demonstrates that minor prompt changes shift task success. "
            "These measures help developers judge whether an agent stays within its stated limits."
        )),
    )
    plan["body"][0] = ("Operation and Analysis", "Chapter 4", plan["body"][0][2])
    assert content_recovery.drop_unverified_sensitivity(plan)
    heading = plan["body"][0][2][0][1]
    text = plan["body"][0][2][1][1]
    assert "Sensitivity" not in heading and "Performance Metrics" in heading
    assert "Sensitivity analysis demonstrates" not in text
    assert "execution latency" in text


def test_empty_paragraph_is_withdrawn_when_the_section_keeps_other_prose():
    empty = "Artificial intelligence agents represent one of the many advancements that have occurred in this domain."
    kept = (
        "Chain-of-thought reasoning asks the agent to write intermediate steps before it chooses an action. "
        "The written steps make a failed plan easier to inspect and revise."
    )
    plan = _plan(("h", "2.4 Reasoning methods"), ("p", kept), ("p", empty))
    finding = dict(
        block="1.2", category="incoherent paragraph", severity="major",
        message="This sentence is completely empty and adds no substantive information. Remove it.",
        evidence=empty,
    )
    assert independent_review._removable(finding)
    assert independent_review._removable(dict(
        finding,
        message="This paragraph consists of generic philosophical commentary about technology without providing substantive technical information.",
    ))
    assert not independent_review._removable(dict(finding, message="No aim is stated."))
    changed, gone = independent_review.clear_removable_defects(plan, [finding], {}, set())
    assert changed and empty in gone
    texts = [block[1] for block in plan["body"][0][2] if block[0] == "p"]
    assert texts == [kept]

    repeated = (
        "Large language models function as reasoners of agent-based systems. "
        "The architecture and uses of the agent are analyzed in the same passage."
    )
    rest = (
        "This functional role decides how the agent turns an observation into the next action. "
        "The same loop then records the result before the following planning step."
    )
    plan = _plan(("h", "3.4 Feedback loops"), ("p", repeated + " " + rest))
    finding = dict(
        block="1.1", category="repetition", severity="major",
        message="This largely restates an earlier section. Remove or rewrite.",
        evidence=repeated,
    )
    changed, gone = independent_review.clear_removable_defects(plan, [finding], {}, set())
    assert changed and repeated.split(". ")[0] in " ".join(gone)
    assert plan["body"][0][2][1][1] == rest

    dangling = (
        "Rigid verification checks establish necessary constraints that prevent unauthorized "
        "parameter execution across these sensitive application domains."
    )
    plan = _plan(("h", "3.5 Constraints"), ("p", dangling))
    finding = dict(
        block="1.1", category="incoherent paragraph", severity="major",
        message="dangling: 'these sensitive application domains' refers to something not introduced in the preceding text.",
        evidence=dangling,
    )
    changed, _gone = independent_review.clear_removable_defects(plan, [finding], {}, set())
    repaired = plan["body"][0][2][1][1]
    assert changed and "these sensitive application domains" not in repaired
    assert "unauthorized parameter execution" in repaired
    assert "constraints" in repaired.casefold()
    assert len(repaired.split()) >= 12


def test_withdrawing_a_repeated_worked_example_restores_the_verified_units():
    formula = {
        "expression": "A * T / R",
        "variables": {
            "A": {"value": 10, "unit": "1"},
            "T": {"value": 8, "unit": "1"},
            "R": {"value": 2, "unit": "1"},
        },
        "output": "P",
        "unit": "1",
        "assumption": "Calculates an illustrative performance score from capacity, difficulty and coordination.",
    }
    kept = (
        "This mini project employs an illustrative resource allocation model. "
        "Utilizing the provided illustrative inputs A = 10, T = 8, and R = 2, "
        "the calculated performance score is P = 10 * 8 / 2 = 40."
    )
    repeated = (
        "Illustrative assumptions only. Inputs A = 10 (dimensionless), T = 8 (dimensionless), "
        "R = 2 (dimensionless). P = A * T / R = 40."
    )
    plan = {
        "title": "Agent study",
        "workedFormula": formula,
        "body": [("Analysis", "", [("h", "4.2 Worked analysis"), ("p", kept), ("p", repeated)])],
    }
    finding = dict(
        block="1.2", category="repetition", severity="major",
        message="This paragraph repeats the performance formula and calculation without adding new information.",
        evidence=repeated,
    )
    changed, gone = independent_review.clear_removable_defects(plan, [finding], {}, set())
    assert changed and repeated in " ".join(gone)
    restored = plan["body"][0][2][1][1]
    assert "10 (dimensionless)" in restored
    assert "8 (dimensionless)" in restored
    assert "2 (dimensionless)" in restored
    assert "40" in restored
    assert validate_example(plan)
    stripped = copy.deepcopy(plan)
    stripped["body"][0][2][1] = ("p", kept)
    assert restore_example(stripped)
    assert "10 (dimensionless)" in stripped["body"][0][2][1][1]
    assert validate_example(stripped)


def test_a_rejected_sole_paragraph_is_replaced_from_a_source_statement():
    rejected = (
        "These frameworks facilitate distributed problem solving through defined role execution [2]. "
        "Such protocols regulate agent autonomy during autonomous operation."
    )
    statement = (
        "An SAS faces constraints in its planning module, tool calling, and memory management."
    )
    plan = _plan(("h", "3.5 Operational Constraints"), ("p", rejected))
    finding = dict(
        block="1.1", category="repetition", severity="major",
        message="This paragraph repeats the argument already articulated in an earlier section.",
        evidence=rejected,
    )
    sources = {"2": dict(
        title="Agent limitations", metadataStatus="verified", evidenceScope="passage",
        passage=statement + " Collaboration instability remains a separate limitation.",
    )}
    changed, gone = independent_review.clear_removable_defects(plan, [finding], sources, set())
    repaired = plan["body"][0][2][1][1]
    assert changed and rejected.split(". ")[0] in " ".join(gone)
    assert "constraints" in repaired.casefold()
    assert "[2]" in repaired
    assert "distributed problem solving" not in repaired
    assert len(repaired.split()) >= 12


def test_local_figure_repair_leaves_an_unrelated_empty_paragraph_open():
    empty = "Artificial intelligence agents represent one of the many advancements that have occurred in this domain."
    kept = (
        "Chain-of-thought reasoning asks the agent to write intermediate steps before it chooses an action. "
        "The written steps make a failed plan easier to inspect and revise."
    )
    plan = _plan(
        ("h", "2.4 Reasoning methods"),
        ("p", kept),
        ("p", empty),
        ("fig", "flow", "Reasoning steps used before an action.", ["Observe", "Reason", "Act"]),
    )
    data = {"kind": "mini", "input": "AI Agents", "notes": ""}
    found = independent_review.deterministic(plan, data, {}, None)
    assert any(item["category"] == "figure reference" for item in found)
    assert independent_review.repair_local_defects(plan, found, set(), "mini")
    assert "Figure 1" in content_recovery.paragraph_text(plan)
    leftover = independent_review._remaining_after_local_repair(
        plan,
        found + [dict(
            block="1.2", category="incoherent paragraph", severity="major",
            message="This sentence is completely empty. Remove it.", evidence=empty,
        )],
        data, {}, None,
    )
    assert any(item["category"] == "incoherent paragraph" for item in leftover)
    assert not any(item["category"] == "figure reference" for item in leftover)


def test_academic_review_flags_missing_figure_and_sdg_names():
    plan = _plan(
        ("h", "1.5 Sustainable development goals addressed"),
        ("p", "Fault-tolerant multi-agent software needs isolated execution and automated recovery."),
        ("fig", "flow", "Workflow of perception and action.", ["Perceive", "Act"]),
    )
    found = independent_review.deterministic(plan, {"kind": "mini", "input": "AI Agents", "sdgs": "9"}, {}, None)
    categories = {item["category"] for item in found}
    assert "figure reference" in categories
    assert any(item["category"] == "SDG alignment" and "SDG 9" in item["message"] for item in found)


def test_code_listing_copied_into_another_section_is_removed():
    source = (
        "def agent_step(state, action_space):\n"
        "    if not action_space:\n"
        "        return None\n"
        "    best = max(action_space, key=lambda a: a['reward'])\n"
        "    return best['action']\n"
        "actions = [{'action': 'idle', 'reward': 1}, {'action': 'explore', 'reward': 10}]\n"
        "assert agent_step(0, actions) == 'explore'\n"
        "assert agent_step(0, []) is None\n"
        "print('All assertions passed')\n"
    )
    echo = " ".join(source.split()).replace("_", " ")
    plan = {
        "title": "Agent study",
        "academicPlan": {"version": 15},
        "evidenceContract": {"academicVersion": 15},
        "body": [
            ("Introduction", "", [("h", "1.3 Components"), ("p", FIRST), ("code", source)]),
            ("Analysis", "", [
                ("h", "4.2 Worked example"),
                ("p", "The listing selects the action with the highest reward and returns no action when the list is empty."),
                ("p", echo),
            ]),
        ],
    }
    assert content_recovery.drop_code_echoes(plan)
    kept = [block[1] for block in plan["body"][1][2] if block[0] == "p"]
    assert echo not in kept
    assert any("highest reward" in text for text in kept)
    assert plan["body"][0][2][2][0] == "code"
    from portal.pdf_engine.code_evidence import check_code
    checked = check_code(source)
    assert checked["status"] == "executed"
    assert checked["output"] == ["All assertions passed"]


def test_sole_code_echo_is_replaced_with_the_executed_result():
    source = (
        "def agent_step(state, action_space):\n"
        "    if not action_space:\n"
        "        return None\n"
        "    best = max(action_space, key=lambda a: a['reward'])\n"
        "    return best['action']\n"
        "assert agent_step(0, [{'action': 'explore', 'reward': 10}]) == 'explore'\n"
        "print('All assertions passed')\n"
    )
    echo = " ".join(source.split()).replace("_", " ")
    plan = {
        "title": "Agent study",
        "academicPlan": {"version": 15},
        "evidenceContract": {"academicVersion": 15},
        "body": [
            ("Introduction", "", [("h", "1.3 Components"), ("p", FIRST), ("code", source)]),
            ("Analysis", "", [("h", "4.2 Worked example"), ("p", echo)]),
        ],
    }
    assert content_recovery.drop_code_echoes(plan)
    replacement = plan["body"][1][2][1][1]
    assert echo not in replacement
    assert "All assertions passed" in replacement
    assert "def agent" not in replacement


def test_stored_builtin_can_be_called_after_lookup():
    source = (
        "ops = {'n': len}\n"
        "assert ops['n']([1, 2, 3]) == 3\n"
    )
    assert demonstration_issue(source) == ""


def test_method_sentence_with_the_word_result_is_still_scope():
    text = (
        "The dispatcher begins its operation by selecting the next task and returning the chosen result."
    )
    section = dict(
        id="s7.0", page=15, section="4.1 Operation of the Model",
        chapter="Operation and Analysis", blocks={"7.1": text},
    )
    answer = {"reviews": {"s7.0": {
        "verdict": "pass",
        "assessment": "The section describes the report's own procedure.",
        "claims": [dict(block="7.1", claim=text, basis="computed")],
        "findings": [],
    }}}
    accepted, errors = independent_review._validate_reviews(
        answer, {"s7.0": section}, {}, {"notes": ""}, None, False,
    )
    assert not errors
    assert accepted["s7.0"]["claims"][0]["basis"] == "scope"
