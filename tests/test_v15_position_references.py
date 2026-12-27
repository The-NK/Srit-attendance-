"""Directional references point to where the server actually placed code, figures and tables."""

from portal.pdf_engine.display_consistency import correct_position_references

CODE = ("code", "queue = []\nqueue.append('crate')", "Python")
FIGURE = ("fig", "flow", "Figure 1. Crate intake flow.", {})
TABLE = ("table", [["Shift", "Crates"], ["Early", "40"]], [], "Intake")


def _text(groups, g, i):
    return groups[g][i][1]


def test_code_placed_before_the_paragraph_is_referred_to_as_above():
    groups = [[], [CODE, ("p", "The Python implementation provided below appends each crate to the queue.")]]
    correct_position_references(groups)
    assert _text(groups, 1, 1) == "The Python implementation provided above appends each crate to the queue."


def test_figure_placed_after_the_paragraph_is_referred_to_as_below():
    groups = [[("p", "The diagram above traces each crate from dock to shelf.")], [FIGURE]]
    correct_position_references(groups)
    assert _text(groups, 0, 0) == "The diagram below traces each crate from dock to shelf."


def test_correct_references_are_unchanged():
    groups = [[("p", "The table below lists crates per shift."), TABLE, ("p", "The code below stores crates."), CODE]]
    correct_position_references(groups)
    assert _text(groups, 0, 0) == "The table below lists crates per shift."
    assert _text(groups, 0, 2) == "The code below stores crates."


def test_reference_is_kept_when_a_matching_block_exists_in_the_stated_direction():
    groups = [[FIGURE, ("p", "The figure below compares both shifts.")], [FIGURE]]
    correct_position_references(groups)
    assert _text(groups, 0, 1) == "The figure below compares both shifts."


def test_numbered_references_and_unrelated_words_are_unchanged():
    groups = [[CODE, ("p", "Table 2 below lists crates, and the temperature stayed below freezing.")]]
    correct_position_references(groups)
    assert _text(groups, 0, 1) == "Table 2 below lists crates, and the temperature stayed below freezing."


def test_comparisons_that_use_below_or_above_are_unchanged():
    sentence = "The program falls below its target, and table salt use stayed above the limit."
    groups = [[CODE, TABLE, ("p", sentence)]]
    correct_position_references(groups)
    assert _text(groups, 0, 2) == sentence


def test_sentence_initial_direction_keeps_its_capital():
    groups = [[CODE], [("p", "Listing Below shows the crate queue.")]]
    correct_position_references(groups)
    assert _text(groups, 1, 0) == "Listing Above shows the crate queue."
