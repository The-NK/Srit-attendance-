"""Two different chapters of a report never share one title."""

from portal.pdf_engine.planner import repeated_chapter_title, repeats_other_chapter

CHAPTERS = ["Introduction", "Literature Review", "Pump Selection Method", "Operation and Analysis"]


def test_model_title_that_repeats_a_later_chapter_is_detected():
    titles = list(CHAPTERS)
    titles[2] = "operation  and analysis"
    assert repeats_other_chapter(titles, 2)


def test_distinct_model_title_is_kept():
    assert not repeats_other_chapter(CHAPTERS, 2)


def test_saved_body_with_two_chapters_of_the_same_title_is_reported():
    body = [
        ("Introduction", "Chapter 1", []),
        ("Literature Review", "Chapter 2", []),
        ("Operation and Analysis", "Chapter 3", []),
        ("Operation and Analysis", "Chapter 4", []),
        ("Conclusion", "", []),
    ]
    assert repeated_chapter_title(body) == "Operation and Analysis"


def test_continuation_pages_may_repeat_their_own_chapter_title():
    body = [
        ("Introduction", "Chapter 1", []),
        ("Pump Selection Method", "Chapter 3", []),
        ("Pump Selection Method", "Chapter 3 / continued", []),
        ("Operation and Analysis", "Chapter 4", []),
    ]
    assert repeated_chapter_title(body) == ""


def test_unnumbered_sections_and_malformed_bodies_are_ignored():
    assert repeated_chapter_title([("1. Introduction", "", []), ("1. Introduction", "", [])]) == ""
    assert repeated_chapter_title(None) == ""
    assert repeated_chapter_title([("only one field",)]) == ""
