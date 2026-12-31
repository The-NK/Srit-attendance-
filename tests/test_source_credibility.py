import asyncio

import pytest

from portal.pdf_engine import academic_plan, research_ledger

ENTRIES = [
    dict(citation=1, title="Open channel hydraulics", authors=["A. Writer"], year=2015, type="book",
         url="https://doi.org/10.1000/book", passage="Manning's equation relates discharge to slope and roughness.",
         evidenceScope="abstract only"),
    dict(citation=2, title="A complete deterministic replacement for fluid mechanics", authors=["B. Author"], year=2026,
         type="other", url="https://doi.org/10.1000/deposit",
         passage="This theory derives all flow from three axioms and matches every observation with 100% accuracy.",
         evidenceScope="abstract only"),
    dict(citation=3, title="Field roughness measurements in canals", authors=["C. Team"], year=2020, type="article",
         url="https://doi.org/10.1000/article", passage="Roughness coefficients were estimated for lined canals.",
         evidenceScope="abstract only"),
]


def scripted(*answers):
    calls = []

    async def call(prompt, payload):
        calls.append((prompt, payload))
        return answers[min(len(calls), len(answers)) - 1]

    return call, calls


def test_sources_that_are_not_credible_are_returned_with_reasons():
    call, calls = scripted({"results": [
        {"citation": 1, "credible": True},
        {"citation": 2, "credible": False, "reason": "Replaces established fluid mechanics with a personal theory."},
        {"citation": 3, "credible": True},
    ]})
    screen = asyncio.run(academic_plan.credibility_check(ENTRIES, "Open channel flow", call))
    assert screen["rejected"] == [2]
    assert screen["reasons"] == {"2": "Replaces established fluid mechanics with a personal theory."}
    assert calls[0][0].startswith("SOURCE CREDIBILITY CHECK")
    assert [s["citation"] for s in calls[0][1]["sources"]] == [1, 2, 3]


def test_all_credible_sources_give_a_truthy_result_without_rejections():
    call, _ = scripted({"results": [{"citation": n, "credible": True} for n in (1, 2, 3)]})
    screen = asyncio.run(academic_plan.credibility_check(ENTRIES, "Open channel flow", call))
    assert screen and screen["rejected"] == []


def test_incomplete_answer_is_retried_once_then_recoverable():
    call, calls = scripted({"results": [{"citation": 1, "credible": True}]})
    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(academic_plan.credibility_check(ENTRIES, "Open channel flow", call))
    assert len(calls) == 2 and "every source citation" in calls[1][0]


def test_removed_source_records_the_credibility_reason_and_renumbers_citations():
    research = dict(
        entries=[dict(e) for e in ENTRIES],
        sources=[(e["title"], e["url"]) for e in ENTRIES],
        reading="", excluded=[], limitations=[],
    )
    plan = dict(
        sections=[dict(id="1.0", sources=[1, 2, 3])],
        sourceUse=[dict(citation=n, relevant=True, use="", quote="") for n in (1, 2, 3)],
        rejectedSources=[2],
        rejectionReasons={"2": "Not credible scholarship: replaces established fluid mechanics."},
    )
    research, plan = research_ledger.remove_rejected(research, plan, "caseStudy")
    assert [e["title"] for e in research["entries"]] == ["Open channel hydraulics", "Field roughness measurements in canals"]
    assert plan["sections"][0]["sources"] == [1, 2]
    assert research["excluded"][-1]["issues"] == ["Not credible scholarship: replaces established fluid mechanics."]
    assert "rejectionReasons" not in plan
