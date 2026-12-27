"""Prose shows multiplication with the same × sign as the equations."""

from portal.pdf_engine.planner import clean


def test_spaced_asterisk_between_operands_becomes_times():
    text = clean("The load is estimated as W = n * m * g, where n counts the crates.")
    assert "W = n × m × g" in text
    assert "*" not in text


def test_tight_asterisk_before_a_function_becomes_times():
    text = clean("The cost grows as C = N*ln(N) for the merge passes.")
    assert "N × ln(N)" in text


def test_asterisks_that_are_not_products_are_unchanged():
    for sentence in (
        "The A* search expands the node with the lowest estimate.",
        "In C, the declaration int *p creates a pointer.",
    ):
        text = clean(sentence)
        assert "*" in text
        assert "×" not in text
