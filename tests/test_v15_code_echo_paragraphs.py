"""A code listing copied into a section's paragraphs is not prose, and code subscripts are not citations."""

from portal.pdf_engine import planner

QUEUE = """from collections import deque
jobs = deque(["compile", "test"])
jobs.append("deploy")
first = jobs.popleft()
history = [0] * 3
assert first == "compile" and history[0] == 0"""


def _page(paragraphs, code=QUEUE):
    return {"pageId": 2, "sections": [{"heading": "Queue scheduling", "paragraphs": paragraphs, "code": code}]}


def test_paragraph_repeating_the_code_listing_is_removed():
    intro = "A double-ended queue keeps jobs in arrival order, so the oldest job always runs first [1]."
    page = planner._drop_code_echo(_page([intro, QUEUE]))
    assert page["sections"][0]["paragraphs"] == [intro]
    assert page["sections"][0]["code"] == QUEUE


def test_reflowed_code_listing_with_prose_is_removed():
    reflowed = "Listing: " + " ".join(QUEUE.split()) + " This shows the queue."
    page = planner._drop_code_echo(_page(["Jobs are processed in arrival order [1].", reflowed]))
    assert page["sections"][0]["paragraphs"] == ["Jobs are processed in arrival order [1]."]


def test_prose_quoting_a_single_statement_is_kept():
    prose = 'The call jobs.append("deploy") adds work to the right end of the queue [1].'
    page = planner._drop_code_echo(_page([prose]))
    assert page["sections"][0]["paragraphs"] == [prose]


def test_listing_with_underscores_cleaned_to_spaces_is_removed():
    spaced = " ".join(QUEUE.split()).replace("_", " ")
    page = planner._drop_code_echo(_page(["Jobs are processed in arrival order [1].", spaced]))
    assert page["sections"][0]["paragraphs"] == ["Jobs are processed in arrival order [1]."]
    assert "popleft" in page["sections"][0]["code"]


def test_single_line_code_does_not_remove_prose():
    prose = "Setting total = 0 before the loop keeps the accumulator defined [1]."
    page = planner._drop_code_echo(_page([prose], code="total = 0"))
    assert page["sections"][0]["paragraphs"] == [prose]


def test_code_subscripts_are_not_out_of_range_citations():
    sections = _page(["Jobs are processed in arrival order [1]."])["sections"]
    assert not planner._out_of_range_citation(sections, 2)


def test_prose_citations_outside_the_source_list_are_detected():
    assert planner._out_of_range_citation(_page(["Queues are common [0]."])["sections"], 2)
    assert planner._out_of_range_citation(_page(["Queues are common [3]."])["sections"], 2)
