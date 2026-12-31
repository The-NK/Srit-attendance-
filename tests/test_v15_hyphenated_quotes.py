"""Quotations match scanned passages whose words are broken across lines with hyphens."""

from portal.pdf_engine import academic_plan
from portal.pdf_engine.independent_review import _quote_matches

PASSAGE = (
    "Owing to the disorganisation of the money markets cau- sed by inflation, no exact quotations "
    "existed, and the price of credit varied within very wide limits. The extreme infla- tion rates "
    "had com- pletely ceased by the beginning of the following year."
)


def test_joined_quotation_matches_line_broken_passage():
    assert _quote_matches(
        "Owing to the disorganisation of the money markets caused by inflation, no exact quotations existed",
        PASSAGE,
    )


def test_verbatim_line_broken_quotation_still_matches():
    assert _quote_matches("The extreme infla- tion rates had com- pletely ceased", PASSAGE)


def test_hyphenated_compound_matches_either_spelling():
    passage = "The scheme was a well- known remedy for short-term volatility in reserves."
    assert _quote_matches("a well-known remedy for short- term volatility", passage)


def test_spaced_subscripts_in_an_extracted_abstract_match():
    passage = "Three regimes were evaluated: EPK [reference evapotranspiration (ET o , corrected Penman)], ECC (ET 0 × a crop coefficient)."
    assert _quote_matches("EPK [reference evapotranspiration (ETo, corrected Penman)], ECC (ET0 × a crop coefficient)", passage)


def test_changed_wording_is_still_rejected():
    assert not _quote_matches("the price of credit varied within narrow limits", PASSAGE)


def test_planning_quote_check_uses_the_same_normalization():
    assert academic_plan.quotation_text("money markets cau- sed by") == academic_plan.quotation_text(
        "Money markets caused by"
    )
