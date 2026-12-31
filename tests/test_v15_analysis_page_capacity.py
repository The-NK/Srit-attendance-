"""The page that carries the verified analysis keeps room for its other sections."""

import asyncio

import pytest

from portal.pdf_engine import analysis_chain, planner, report
from portal.pdf_engine.planner import build_offline_example
from portal.pdf_engine.quality_gate import audit_pdf_bytes
from tests.test_quality_gate import _make_render_input
from tests.test_v15_protected_layout import analysis_plan
from tests.test_v15_quantitative_requirements import WALL_COMPARED

TASKS = [
    "Operation of the model",
    "Concrete worked example",
    "Performance and efficiency or sensitivity",
    "Advantages and limitations",
]
SENTENCE = (
    "The governing relation links the controlled parameter to the response through the material "
    "property, so a change in one input shifts the operating point in a predictable direction. "
)


def page_spec(tasks, words=165):
    return dict(
        pageId=3, requirements=list(tasks), draw=True, diagramType="compare",
        diagramSubject=tasks[-2], includeTable=False, includeEquation=False,
        targetWords=words, sectionWords=[words // len(tasks)] * len(tasks),
    )


def assign(spec, analysis):
    planner._assign_academic_analysis([spec], dict(analysis=analysis), "mini", 0)
    return spec


def test_dense_analysis_page_drops_its_diagram_and_keeps_meaningful_prose(monkeypatch):
    analysis = analysis_chain.solve(WALL_COMPARED)
    spec = assign(page_spec(TASKS), analysis)
    assert spec["draw"] is False and spec["diagramSubject"] == ""
    monkeypatch.setattr(planner, "ANALYSIS_SECTION_WORDS", 0)
    crowded = assign(page_spec(TASKS), analysis)
    assert crowded["draw"] is True
    assert spec["targetWords"] >= 1.5 * crowded["targetWords"]


def test_short_analysis_keeps_the_page_diagram():
    _, analysis = analysis_plan()
    spec = assign(page_spec(TASKS[1:3], words=205), analysis)
    assert spec["draw"] is True
    assert spec["diagramSubject"] == TASKS[1]


def prose(words):
    text = (SENTENCE * (words // 20 + 2)).split()[:words]
    return " ".join(text).rstrip(",") + "."


def analysis_page(style, section_words):
    analysis = analysis_chain.solve(WALL_COMPARED)
    spec = assign(page_spec(TASKS), analysis)
    d = _make_render_input("mini", style, totalPages=12)
    plan = build_offline_example(d)
    plan["academicPlan"] = dict(analysis=analysis)
    blocks = []
    for j, (task, words) in enumerate(zip(spec["requirements"], section_words or spec["sectionWords"])):
        blocks += [("h", f"4.{j + 1} {task}"), ("p", prose(words))]
        if j == spec["analysisSection"]:
            blocks += [("p", text) for text in analysis["paragraphs"]]
            blocks.append(("table", analysis["table"]["rows"], None, analysis["table"]["title"]))
    plan["body"][3] = ("Operation and Analysis", "Chapter 4", blocks)
    return d, plan, analysis


@pytest.mark.parametrize("style", ["modern", "classic", "original"])
def test_budgeted_analysis_page_renders_without_overflow(style):
    d, plan, _ = analysis_page(style, None)
    assert report.render(d, plan)[:4] == b"%PDF"


@pytest.mark.parametrize("style", ["modern", "classic", "original"])
def test_overlong_analysis_page_recovers_in_one_offline_repair(style):
    d, plan, analysis = analysis_page(style, [170] * len(TASKS))
    with pytest.raises(report.PageOverflow) as overflow:
        report.render(d, plan)
    assert asyncio.run(planner.repair_length_async(
        "mini", plan, str(overflow.value), allow_sentence_fallback=True, allow_ai=False,
        prose_ratio=overflow.value.prose_ratio,
    ))
    pdf = report.render(d, plan)
    assert audit_pdf_bytes(pdf, expected_pages=12, kind="mini")["ok"]
    texts = [b[1] for b in plan["body"][3][2] if b[0] == "p"]
    assert all(text in texts for text in analysis["paragraphs"])
    assert [b[0] for b in plan["body"][3][2]].count("table") == 1


def test_sentence_fallback_removes_the_requested_amount_and_keeps_evidence():
    first = "The first claim stands on its own as a complete sentence."
    load = "The applied load on the member is 12 kN at midspan."
    blocks = [
        ("p", first + " A second idea follows it. A third idea follows it. A fourth idea follows it."),
        ("p", load + " Its effect is moderate. A further remark closes the point."),
    ]
    one = list(blocks)
    assert planner._trim_overflow_blocks_sentence_safe(one)
    assert sum(len(b[1].split()) for b in one) == sum(len(b[1].split()) for b in blocks) - 5
    many = list(blocks)
    assert planner._trim_overflow_blocks_sentence_safe(many, words=100)
    assert [b[1] for b in many] == [first, load]


def test_case_study_calculation_stays_with_its_methodology():
    _, analysis = analysis_plan()
    specs = []
    for i, (tasks, draw) in enumerate([(["Introduction"], False), (["Background"], True), (["Scope"], False),
                                        (["Methodology", "Results & Benefits"], True), (["Conclusion"], False)]):
        specs.append(dict(page_spec(tasks + tasks, 280), pageId=i, requirements=tasks, draw=draw,
                          diagramType="flow" if draw else "", diagramSubject=tasks[0] if draw else ""))
    planner._assign_academic_analysis(specs, dict(analysis=analysis), "caseStudy", 3)
    assert [s["pageId"] for s in specs if "analysisSection" in s] == [3]
    assert specs[3]["analysisSection"] == 0 and not specs[3]["draw"]
    assert specs[2]["draw"] and specs[2]["diagramType"] == "flow" and specs[2]["diagramSubject"] == "Scope"
