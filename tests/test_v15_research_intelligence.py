"""Topic-only research recovery for thin, inaccessible or conflicting evidence."""

import asyncio
from unittest.mock import AsyncMock

from portal.pdf_engine import claim_recovery, evidence, independent_review, planner, research
from portal.pdf_engine import research_expansion as rx


TOPIC = "Wind turbine maintenance"


def _passage(subject):
    return (
        f"{subject} inspections identify blade erosion before a replacement is required. "
        f"The retrieved passage explains how {subject} is scheduled and which measurements the method records."
    )


def test_topic_alone_builds_a_contract_without_notes_or_references():
    contract = evidence.build_contract({"input": "Series and parallel resistor networks", "kind": "seminar"})
    assert contract["input"] == "topic only"
    assert contract["sources"] == []
    assert contract["disciplines"]
    rules = evidence.prompt_contract(contract)["rules"]
    assert "A valid topic is enough to begin" in rules
    assert "proposed evaluation method" in rules


def test_short_abstract_is_recovered_from_a_verified_passage(monkeypatch):
    async def query(client, service, topic):
        return [(
            "Wind turbine maintenance scheduling",
            "10.1234/thin",
            "Short note.",
        )]

    async def hydrate(doi, topic=""):
        assert doi == "10.1234/thin"
        return _passage("Wind turbine maintenance")

    monkeypatch.setattr(research, "_query", query)
    monkeypatch.setattr(research, "hydrate_passage", hydrate)
    found = asyncio.run(research.scholarly_sources(TOPIC))
    assert found and found[0][1] == "https://doi.org/10.1234/thin"
    assert "blade erosion" in found[0][2]


def test_unverified_short_abstract_is_not_used_as_evidence(monkeypatch):
    async def query(client, service, topic):
        return [("Wind turbine maintenance scheduling", "10.1234/thin", "Short note.")]

    async def hydrate(doi, topic=""):
        return ""

    monkeypatch.setattr(research, "_query", query)
    monkeypatch.setattr(research, "hydrate_passage", hydrate)
    assert asyncio.run(research.scholarly_sources(TOPIC)) == []


def test_peripheral_keyword_match_stays_out_after_recovery(monkeypatch):
    async def query(client, service, topic):
        return [("Marine bakery logistics", "10.1234/side", "Short note.")]

    async def hydrate(doi, topic=""):
        return _passage("Wind turbine maintenance")

    monkeypatch.setattr(research, "_query", query)
    monkeypatch.setattr(research, "hydrate_passage", hydrate)
    assert asyncio.run(research.scholarly_sources(TOPIC)) == []


def test_openalex_is_queried_when_the_first_indexes_are_empty(monkeypatch):
    seen = []

    async def query(client, service, topic):
        seen.append(service)
        if service != "openalex":
            return []
        return [(
            "Wind turbine maintenance inspections",
            "10.1234/alex",
            _passage("Wind turbine maintenance") + " " + _passage("Wind turbine maintenance"),
        )]

    monkeypatch.setattr(research, "_query", query)
    found = asyncio.run(research.scholarly_sources(TOPIC))
    assert "openalex" in seen
    assert found[0][1] == "https://doi.org/10.1234/alex"


def test_subject_queries_follow_the_discipline():
    literary = research.subject_queries("Irony in Jane Austen's Emma", ["interpretive"])
    technical = research.subject_queries("Ohm's law and resistor networks", ["quantitative"])
    assert any("primary source" in query for query in literary)
    assert any("literary criticism" in query for query in literary)
    assert any("standard method" in query for query in technical)
    assert all("austen" in query.casefold() or "emma" in query.casefold() or "irony" in query.casefold() for query in literary)


def test_discovery_recovers_after_broader_search_is_empty(monkeypatch):
    calls = []

    async def scholarly(topic, retry=False, recover=False):
        calls.append((retry, recover))
        if recover:
            return [
                (f"Wind turbine maintenance {i}", f"https://doi.org/10.1234/r{i}", _passage("Wind turbine maintenance"))
                for i in range(3)
            ]
        return []

    async def broader(topic):
        return []

    async def grounded(*args, **kwargs):
        return []

    monkeypatch.setattr(planner, "scholarly_sources", scholarly)
    monkeypatch.setattr(research, "broader_scholarly_sources", broader)
    monkeypatch.setattr(planner, "provider_call", grounded)
    monkeypatch.setattr(planner, "_cached_call", grounded)
    refs, notes, _ = asyncio.run(planner.discover_sources(TOPIC, kind="mini"))
    assert len(refs) == 3
    assert (False, True) in calls
    assert "blade erosion" in notes


def test_failed_source_citation_cannot_survive_repair():
    sources = {"1": {"metadataStatus": "mismatch", "passage": "A verified sentence about maintenance."}}
    issue = independent_review.repair_keeps_failed_source(
        "Scheduled inspection reduces blade damage [1].", sources,
    )
    assert "failed verification" in issue
    sources = {"1": {"metadataStatus": "verified", "passage": ""}}
    assert independent_review.repair_keeps_failed_source("Inspection matters [1].", sources)
    sources = {"1": {"metadataStatus": "verified", "passage": "Scheduled inspection reduces blade damage."}}
    assert independent_review.repair_keeps_failed_source("Inspection matters.", sources) == ""


def test_repair_and_claim_prompts_separate_proposed_work_from_results():
    repair = " ".join(independent_review.REPAIR_PROMPT.split())
    assert "repair the claim and that citation together" in repair
    assert "Never imply that a proposed experiment was performed" in repair
    assert "Do not ask the student to supply data" in repair
    assert "proposed" in evidence.DISCIPLINES["experimental"]["requirements"]["results"]


def test_unavailable_measurement_is_rewritten_without_asking_for_student_data(monkeypatch):
    from portal.pdf_engine import academic

    monkeypatch.setattr(academic, "publication", lambda url: {"abstract": ""})
    plan = dict(
        body=[("Evaluation", "", [("p", "The trial reduced delays by 45% [1].")])],
        refs=["Clinical study https://doi.org/10.1234/clinical"],
    )
    call = AsyncMock(return_value={
        "replacements": ["Delay should be evaluated against a documented baseline [1]."],
    })
    asyncio.run(claim_recovery.verify_generated(
        plan, "", "", [("Clinical study", "https://doi.org/10.1234/clinical")], "", call,
    ))
    prompt = call.await_args.args[0]
    assert "Do not ask for student data" in prompt
    assert "45%" not in plan["body"][0][2][0][1]
    assert "proposed" not in plan["body"][0][2][0][1] or "evaluated" in plan["body"][0][2][0][1]


def test_expansion_hydrates_a_thin_abstract_before_screening():
    candidate = dict(
        doi="10.1234/thin", url="https://doi.org/10.1234/thin", title="Wind turbine maintenance",
        abstract="Short.", thin=True, year=2018, cited=1, type="article", venue="Energy",
        pdf="", pmcid="", open=False,
    )
    passage = (_passage("Wind turbine maintenance") + " ") * 4

    async def verify(client, index, citation, url, record, topic, disciplines):
        return {"passage": passage, "metadataStatus": "verified"}

    async def go():
        import httpx
        async with httpx.AsyncClient() as client:
            return await rx._hydrate_thin(client, [candidate], TOPIC)

    from unittest.mock import patch
    with patch.object(rx.ledger, "verify_source", verify):
        kept = asyncio.run(go())
    assert kept and "blade erosion" in kept[0]["abstract"]
    assert kept[0]["thin"] is False
