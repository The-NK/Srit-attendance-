"""A chapter that starts mid-page keeps its heading even when its first subsection follows directly."""

import pytest

from portal.pdf_engine.quality_gate import opens_first_subsection, validate_and_polish_plan

PROSE = (
    "Survey crews recorded each benchmark twice so that closing errors could be checked before "
    "the level network was adjusted."
)
FINDING = (
    "Repeated readings exposed instrument drift early, which allowed the crew to repeat a short "
    "traverse instead of resurveying the whole route."
)


def _plan(*blocks):
    return {"title": "Levelling survey practice", "abstract": [], "body": [("3. Field Procedure", "", list(blocks))]}


@pytest.mark.parametrize("parent, child", [
    ("4. Results & Benefits", "4.1 Results"),
    ("12. Evaluation", "12.1 Accuracy"),
])
def test_numbered_chapter_may_open_with_its_first_subsection(parent, child):
    assert opens_first_subsection(parent, child)
    plan = validate_and_polish_plan("caseStudy", _plan(("p", PROSE), ("h", parent), ("h", child), ("p", FINDING)))
    headings = [b[1] for b in plan["body"][0][2] if b[0] == "h"]
    assert headings == [parent, child]


@pytest.mark.parametrize("parent, child", [
    ("4. Results & Benefits", "4.2 Benefits"),
    ("4. Results & Benefits", "5.1 Challenges"),
    ("Results", "Benefits"),
    ("4.1 Results", "4.1.1 Accuracy"),
])
def test_other_consecutive_headings_remain_orphaned(parent, child):
    assert not opens_first_subsection(parent, child)
    with pytest.raises(ValueError, match="orphaned heading"):
        validate_and_polish_plan("caseStudy", _plan(("p", PROSE), ("h", parent), ("h", child), ("p", FINDING)))


def test_trailing_heading_is_still_rejected():
    with pytest.raises(ValueError, match="orphaned heading"):
        validate_and_polish_plan("caseStudy", _plan(("p", PROSE), ("h", "4. Results & Benefits"), ("h", "4.1 Results")))
