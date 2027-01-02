"""Planning is told that sources were screened only when expansion screened them."""

import asyncio
import copy

import httpx
import pytest

from portal.pdf_engine import academic_plan, research_expansion as rx, research_ledger
from tests.test_v15_academic import SECTIONS, planning_answer
from tests.test_v15_research_expansion import D, entry, expand, handler, model, record

SCREENED = "These sources were screened for relevance."


def plan(research, monkeypatch, discipline="interpretive"):
    monkeypatch.setattr(academic_plan, "outline", lambda *a, **k: SECTIONS)
    seen = []

    async def call(prompt, payload):
        seen.append(copy.deepcopy(payload))
        return planning_answer()

    try:
        result = asyncio.run(academic_plan.create(D, [], {"disciplines": [discipline]}, research, call, [], [], []))
    except academic_plan.RecoverableAcademicError:
        result = None
    return result, seen[0]["guidance"]


async def no_plan(prompt, payload):
    return None


async def no_screen(prompt, payload):
    return {"results": []} if prompt == rx.SCREEN_PROMPT else await model(prompt, payload)


async def reject_all(prompt, payload):
    if prompt == rx.SCREEN_PROMPT:
        return {"results": [dict(id=c["id"], fit="peripheral", credible=True, aspect="", reason="Unrelated.")
                            for c in payload["candidates"]]}
    return await model(prompt, payload)


def fixed_record():
    rows = [dict(entry(k, n), doi="", url=f"https://example.org/{k}") for n, k in enumerate("abcde", 1)]
    return dict(record(), entries=rows, sources=[(research_ledger.bibliography(e), e["url"]) for e in rows])


def run_fixed():
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await rx.expand(D, fixed_record(), ["interpretive"], model, client)
    return asyncio.run(go())


@pytest.mark.parametrize("status, make", [
    ("unscreened", lambda: expand(no_plan)),
    ("unscreened", lambda: expand(no_screen)),
    ("unavailable", lambda: expand(transport=lambda r: httpx.Response(503))),
    ("insufficient", lambda: expand(reject_all)),
    ("fixed", run_fixed),
])
def test_fallback_ledger_is_not_presented_as_screened(status, make, monkeypatch):
    out = make()
    assert out["evidenceBudget"]["status"] == status
    # The marker still enables the later validity, coherence and entailment checks.
    assert out["expansion"] == rx.VERSION
    result, guidance = plan(out, monkeypatch)
    text = " ".join(guidance)
    assert SCREENED not in text and "Assign each source to" not in text
    assert "were not screened for relevance" in text and "relevant" in text
    assert academic_plan.DEPTH_GUIDANCE in guidance
    assert result is not None


def test_fallback_keeps_analysis_and_code_guidance(monkeypatch):
    out = expand(no_plan)
    assert academic_plan.SENSITIVITY_GUIDANCE in plan(out, monkeypatch, "quantitative")[1]
    assert academic_plan.CODE_GUIDANCE in plan(out, monkeypatch, "software")[1]


def test_screened_ledger_keeps_its_guidance(monkeypatch):
    out = expand()
    assert out["evidenceBudget"]["status"] in ("met", "partial")
    for research in (out, dict(out, evidenceBudget=dict(out["evidenceBudget"], status="partial")),
                     {k: v for k, v in out.items() if k != "evidenceBudget"}):
        text = " ".join(plan(research, monkeypatch)[1])
        assert SCREENED + " Assign each source to at least one body section" in text
        assert "not screened" not in text


def test_unexpanded_ledger_gets_neither(monkeypatch):
    assert "screened" not in " ".join(plan(record(), monkeypatch)[1])
