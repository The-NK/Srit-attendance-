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


def test_official_statistics_rank_ahead_of_a_preprint():
    entries = [
        {"url": "https://doi.org/10.5281/zenodo.7654321", "title": "Preprint series"},
        {"url": "https://doi.org/10.1000/published", "title": "Journal article"},
        {"url": "https://statistics.gov.in/coffee", "title": "Official series"},
    ]
    ranked = research_ledger.rank_official_statistics(entries)
    assert [row["title"] for row in ranked] == ["Official series", "Journal article", "Preprint series"]
    stale = {"entries": [{"url": "https://zenodo.org/records/7654321"}], "sources": []}
    assert "preprint" in research_ledger.saved_research_issue(stale)


def test_initial_only_author_rebuilds_saved_research():
    assert research_ledger.registry_author({"given": "Dr. Meera", "family": "S"}) == "Meera S"
    assert research_ledger.registry_author({"given": "Anita", "family": "Iyer"}) == "Iyer"
    stale = {"entries": [{"authors": ["S"], "url": "https://doi.org/10.1000/canal"}], "sources": []}
    assert "initial" in research_ledger.saved_research_issue(stale)
    kept = {"entries": [{"authors": ["Meera S"], "url": "https://doi.org/10.1000/canal"}], "sources": []}
    assert research_ledger.saved_research_issue(kept) == ""


def test_registry_refresh_replaces_an_initial_only_author():
    import asyncio
    from portal.pdf_engine import evidence

    plan = {
        "refs": ["S (2014). Canal seepage on clay soils. https://doi.org/10.1234/canal"],
        "evidenceContract": evidence.seal({
            "researchLedger": [{
                "citation": 1,
                "title": "Canal seepage on clay soils",
                "authors": ["S"],
                "year": 2014,
                "doi": "10.1234/canal",
                "url": "https://doi.org/10.1234/canal",
            }],
        }),
    }

    async def lookup(doi):
        assert doi == "10.1234/canal"
        return {"authors": ["Meera S"]}

    refreshed = asyncio.run(research_ledger.refresh_incomplete_authors(plan, lookup=lookup))
    assert refreshed["refs"][0].startswith("Meera S (2014).")
    assert "https://doi.org/10.1234/canal" in refreshed["refs"][0]
    sealed = evidence.trusted(refreshed["evidenceContract"])
    assert sealed["researchLedger"][0]["authors"] == ["Meera S"]


def test_a_saved_reference_recovers_its_ledger_url_and_passage():
    from portal.pdf_engine import evidence, independent_review

    plan = {
        "refs": ["Meera S (2014). Canal seepage on clay soils."],
        "body": [["References", "", [
            ["ref", "[1]", "Meera S (2014). Canal seepage on clay soils.", ""],
        ]]],
        "evidenceContract": evidence.seal({
            "researchLedger": [{
                "citation": 1,
                "title": "Canal seepage on clay soils",
                "authors": ["Meera S"],
                "year": 2014,
                "url": "https://doi.org/10.1234/canal",
                "passage": "Lined canal reaches lost less water than unlined reaches.",
                "metadataStatus": "verified",
                "evidenceScope": "abstract only",
            }],
        }),
    }
    restored = research_ledger.restore_reference_links(plan)
    assert restored["refs"][0].endswith("https://doi.org/10.1234/canal")
    assert restored["body"][0][2][0][3] == "https://doi.org/10.1234/canal"
    _, sources, _ = independent_review.source_evidence(
        restored, {"kind": "caseStudy", "input": "Canal seepage", "notes": ""},
    )
    assert sources["1"]["passage"].startswith("Lined canal")


def test_fresh_bibliography_entries_always_fit():
    entry = {"authors": ["A. Author"], "year": 2001, "title": "Long title words " * 30, "url": URL}
    record = {"sources": [(research_ledger.bibliography(entry), URL)]}
    assert research_ledger.saved_research_issue(record) == ""
