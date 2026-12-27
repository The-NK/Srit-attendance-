"""Subsection numbers in headings are not measurements; quantities later in a heading still need evidence."""

import pytest

from portal.pdf_engine.provenance import UnsupportedQuantity, verify_claims


def _plan(heading):
    return {
        "title": "Archive cataloguing practice",
        "abstract": [],
        "body": [("Review", "", [
            ("h", heading),
            ("p", "Catalogue records describe each item consistently so that readers can locate it."),
        ])],
    }


@pytest.mark.parametrize("heading", [
    "2.4 Second Source Review of Methods",
    "3.2 Minutes of the Planning Committee",
    "1.10. Seconds and Primary Records",
    "4 Hours of Access",
])
def test_section_numbers_before_unit_words_are_not_quantities(heading):
    verify_claims(_plan(heading), "")


def test_quantities_after_the_section_number_still_need_evidence():
    with pytest.raises(UnsupportedQuantity, match="30 s"):
        verify_claims(_plan("3.1 Sampling Every 30 s"), "")
