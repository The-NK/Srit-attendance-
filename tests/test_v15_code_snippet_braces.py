"""Code blocks may close nested literals with consecutive braces; template slots and LaTeX remain artefacts."""

import pytest

from portal.pdf_engine import planner
from portal.pdf_engine.quality_gate import code_markup_artifact

ADJACENCY = """def reachable(graph, start):
    seen, stack = set(), [start]
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            stack.extend(graph[node])
    return seen
links = {"home": {"about": 1, "blog": 2}, "about": {}, "blog": {"home": 1}}
assert reachable(links, "about") == {"about"}"""


@pytest.mark.parametrize("source", [
    ADJACENCY,
    "config = {'db': {'port': 5432}}\nassert config['db']['port'] == 5432",
    "label = f'{{value}} is literal'\nassert label.startswith('{')",
    "matrix = [[{'w': 1}], [{}]]\nassert matrix[1] == [{}]",
])
def test_nested_literals_are_not_placeholders(source):
    cleaned = planner._clean_code_snippet(source, "Python")
    assert cleaned is not None
    assert cleaned[1].count("}") == source.count("}")


@pytest.mark.parametrize("source", [
    "x = {{PLACEHOLDER}}",
    "url = '{{ base_url }}/items'",
    "name = '[insert name]'",
])
def test_template_slots_remain_placeholders(source):
    with pytest.raises(ValueError, match="Placeholder"):
        planner._clean_code_snippet(source, "Python")


ORDINARY_CODE = [
    ADJACENCY,
    "matrix = [[{'w': 1}], [{}]]\nassert matrix[1] == [{}]",
    "sum_sq = sum(v * v for v in [1, 2])\nprod_total = 2 * 3\nassert sum_sq == 5",
    "key = f'{row}_{col}'\nassert key",
    "label = f'{{value}} is literal'\nassert label",
]


def _plan_with_code(source):
    return {"title": "Graph search", "abstract": [], "body": [("Method", "", [("code", source, "Listing 1")])]}


@pytest.mark.parametrize("source", ORDINARY_CODE)
def test_ordinary_code_passes_every_code_markup_check(source):
    assert code_markup_artifact(source) is None
    planner.validate_plan_v4_guards(_plan_with_code(source), "assignment")


@pytest.mark.parametrize("source", [
    "total = 0  # \\sum_{i=1}^{n} x_i",
    "ratio = 1  # \\frac{a}{b}",
    "x = {{PLACEHOLDER}}",
    "cost = $$c$$",
])
def test_latex_and_template_slots_in_code_are_rejected(source):
    assert code_markup_artifact(source)
    with pytest.raises(ValueError, match="code block"):
        planner.validate_plan_v4_guards(_plan_with_code(source), "assignment")
