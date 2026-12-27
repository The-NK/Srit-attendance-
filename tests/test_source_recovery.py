import asyncio
import pytest
from portal.pdf_engine import planner, research


@pytest.fixture(autouse=True)
def isolate_indexes(monkeypatch):
    async def unavailable(*args):
        raise asyncio.TimeoutError
    monkeypatch.setattr(research, "_query", unavailable)

    async def no_broader_sources(topic):
        return []

    monkeypatch.setattr(research, "broader_scholarly_sources", no_broader_sources)



def test_environmental_sources_without_manual_references(monkeypatch):
    async def empty(*args):
        return []

    monkeypatch.setattr(planner, "provider_call", empty)
    refs, notes, _ = asyncio.run(planner.discover_sources("EFFECTS OF NUCLEAR WASTE IN ENVIRONMENT"))
    assert len({url for _, url in refs if url.startswith("https://www.epa.gov/")}) == 3
    assert "radium" in notes


def test_partial_search_combines_distinct_results(monkeypatch):
    queries = []

    async def partial(_, query, search):
        queries.append(query)
        return [{"annotations": [
            {"type": "url_citation", "title": f"Research paper {i}", "url": f"https://example.org/{i}"}
            for i in (1, len(queries) + 1)
        ]}]

    monkeypatch.setattr(planner, "provider_call", partial)
    refs, _, _ = asyncio.run(planner.discover_sources("Wind turbine maintenance"))
    assert len(set(queries)) == 2
    assert len(set(refs)) == 3


@pytest.mark.parametrize("kind", ["mini", "seminar", "caseStudy"])
def test_index_recovery(monkeypatch, kind):
    async def empty(*args):
        return []

    async def query(client, service, topic):
        assert topic == "wind turbine maintenance"
        if service == "crossref":
            raise asyncio.TimeoutError
        note = "Wind turbine maintenance inspections can identify blade erosion before damage requires replacement."
        note += " The paper discusses inspection scheduling."
        return [
            ("Wind turbine maintenance " + str(i), f"10.1234/test{i}", note)
            for i in [1, 1, 2, 3]
        ] + [
            ("Wine production", "10.1234/wine", note),
            ("Wind turbine maintenance fake", "bad", note),
            ("Retracted wind turbine study", "10.1234/bad", note),
            ("Wind turbine maintenance no abstract", "10.1234/none", ""),
        ]

    monkeypatch.setattr(planner, "provider_call", empty)
    monkeypatch.setattr(research, "_query", query)
    refs, notes, _ = asyncio.run(planner.discover_sources("Wind turbine maintenance", kind=kind))
    # All report types collect additional relevant sources without making them mandatory.
    assert len(set(refs)) == 3
    assert all(url.startswith("https://doi.org/10.1234/test") for _, url in refs)
    assert "blade erosion" in notes


def test_broader_lookup_after_catalog_timeout(monkeypatch):
    async def empty(*args):
        return []

    async def query(client, service, topic):
        if service != "crossref-broad":
            raise asyncio.TimeoutError
        return [(f"Oral history archives {i}", f"10.1234/archive{i}",
                 "Oral history archives preserve interviews and consent records. " * 3)
                for i in range(3)]

    monkeypatch.setattr(planner, "provider_call", empty)
    monkeypatch.setattr(research, "_query", query)
    refs, _, _ = asyncio.run(planner.discover_sources("Oral history archives"))
    assert len(refs) == 3


@pytest.mark.parametrize("tail", ["Use the control sample [1].", "Depth was 1000 m.", "See Figure A."])
def test_fit_keeps_evidence_and_visual_links(tail):
    blocks = [("p", "The evaluation compares the main pathways for environmental contamination. " + tail)]
    assert not planner._trim_overflow_blocks_sentence_safe(blocks)
    assert blocks[0][1].endswith(tail)
