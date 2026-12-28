"""Reviewer quotations may mark a cut with an ellipsis at either end but must stay exact."""

import pytest

from portal.pdf_engine.independent_review import _quote_matches

PASSAGE = (
    "Stomatal closure during drought lowers carbon uptake in C3 crops. "
    "Leaf temperature then rises because transpiration cools the canopy less effectively."
)


@pytest.mark.parametrize("quote", [
    "Stomatal closure during drought lowers carbon uptake in C3 crops. Leaf temperature then rises...",
    "... transpiration cools the canopy less effectively.",
    "…lowers carbon uptake in C3 crops…",
    "Stomatal closure during drought ... transpiration cools the canopy",
])
def test_exact_excerpts_with_marked_cuts_match(quote):
    assert _quote_matches(quote, PASSAGE)


@pytest.mark.parametrize("quote", [
    "Stomatal closure during drought raises carbon uptake in C3 crops...",
    "...canopy...",
    "... Leaf temperature falls because transpiration cools the canopy",
    "Stomatal closure ... leaf temperature falls",
])
def test_altered_or_trivial_excerpts_do_not_match(quote):
    assert not _quote_matches(quote, PASSAGE)
