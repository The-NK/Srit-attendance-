"""Every reference line, citation plus URL, fits the printable width enforced by the quality gate."""

import asyncio

import httpx

from portal.pdf_engine import quality_gate, research_ledger

PASSAGE = (
    "The Salt March brought together participants who opposed the tax on salt. "
    "The participants described their journey and explained why they joined the campaign of civil disobedience."
)
LONG_TITLE = (
    "The Salt March in India: Followed by the Letters of the Volunteers, the Diary of the Camp at Dandi "
    "and the Narrative of the Return Journey Through the Villages of Gujarat"
)


def archive(creator, identifier="saltmarchvolunteersletters00desa_djvu_collection"):
    def handler(request):
        if request.url.path.endswith("advancedsearch.php"):
            return httpx.Response(200, json={"response": {"docs": [{
                "identifier": identifier, "title": LONG_TITLE, "year": 1930, "creator": creator,
            }]}})
        if request.url.path.startswith("/metadata/"):
            return httpx.Response(200, json={"files": [{"name": "sample_djvu.txt"}]})
        return httpx.Response(200, text=PASSAGE)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await research_ledger.archival_sources(
                client, "The Salt March and civil disobedience in India in 1930"
            )

    return asyncio.run(run())


def reference(citation, url):
    line = f"{citation}  {url}"
    quality_gate.check_complete_phrase(quality_gate.check_clean(line, kind="caseStudy"), "reference")
    return line


def test_archival_reference_with_url_fits_the_width():
    found = archive("Desai,Mahadev Haribhai [translated by ]")
    assert found, "the archival source should be kept with a shortened title"
    record = found[0]
    line = reference(record["citationText"], record["url"])
    assert len(line) <= quality_gate.REFERENCE_WIDTH
    assert record["citationText"].startswith("Desai, Mahadev Haribhai. The Salt March in India (1930).")
    assert "[translated by" not in line


def entry(title, url="https://doi.org/10.1016/j.example.2021.104512"):
    return dict(authors=["A. Rao", "B. Iyer"], title=title, year=2021, url=url)


def test_doi_reference_keeps_main_title_within_width():
    title = "Groundwater recharge in hard-rock aquifers: " + "observations from " * 12 + "monsoon catchments"
    citation = research_ledger.bibliography(entry(title))
    line = reference(citation, entry(title)["url"])
    assert len(line) <= quality_gate.REFERENCE_WIDTH
    assert citation == "A. Rao, B. Iyer (2021). Groundwater recharge in hard-rock aquifers."


def test_long_title_without_subtitle_is_marked_as_shortened():
    title = "Groundwater recharge measured across " + "seasonal monsoon catchment transects and " * 7 + "aquifers"
    citation = research_ledger.bibliography(entry(title))
    line = reference(citation, entry(title)["url"])
    assert len(line) <= quality_gate.REFERENCE_WIDTH
    assert citation.startswith("A. Rao, B. Iyer (2021). Groundwater recharge measured across")
    assert citation.endswith("….")


def test_short_reference_is_unchanged():
    assert research_ledger.bibliography(entry("Recharge in hard-rock aquifers")) == (
        "A. Rao, B. Iyer (2021). Recharge in hard-rock aquifers."
    )
