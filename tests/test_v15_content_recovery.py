"""General recovery of repetition, figure references, SDG naming and stage failures."""

import copy

from portal.pdf_engine import content_recovery, independent_review
from portal.pdf_engine.code_evidence import demonstration_issue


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
