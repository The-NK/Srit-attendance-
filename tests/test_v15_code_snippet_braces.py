"""Code snippets may close nested literals with consecutive braces; template slots remain placeholders."""

import pytest

from portal.pdf_engine import planner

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
