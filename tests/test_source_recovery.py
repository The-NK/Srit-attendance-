import asyncio
from portal.pdf_engine import planner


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
