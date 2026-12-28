"""A saved research record formatted before the reference width limit is rebuilt rather than reused."""

from portal.pdf_engine import research_ledger
from portal.pdf_engine.quality_gate import REFERENCE_WIDTH

URL = "https://archive.org/details/example-catalogue-record"


def test_reference_wider_than_the_printable_width_is_reported():
    long_citation = "Translator,Name [translated by ]. " + "A very long catalogue title, " * 9 + "(1902). Internet Archive."
    record = {"sources": [("Short (2020). A Title.", "https://doi.org/10.1/x"), (long_citation, URL)]}
    issue = research_ledger.saved_research_issue(record)
    assert issue.startswith("A saved reference has")
    assert f"the printable width is {REFERENCE_WIDTH}" in issue


def test_references_within_the_width_are_kept():
    record = {"sources": [("Short (2020). A Title.", "https://doi.org/10.1/x"), ("Untitled record.", "")]}
    assert research_ledger.saved_research_issue(record) == ""


def test_fresh_bibliography_entries_always_fit():
    entry = {"authors": ["A. Author"], "year": 2001, "title": "Long title words " * 30, "url": URL}
    record = {"sources": [(research_ledger.bibliography(entry), URL)]}
    assert research_ledger.saved_research_issue(record) == ""
