import asyncio
import re
from copy import deepcopy
from unittest.mock import AsyncMock
import pytest
from portal.pdf_engine import research, academic
from portal.pdf_engine.claim_recovery import verify_generated
from portal.pdf_engine.provenance import verify_claims, UnsupportedQuantity

DOI = "https://doi.org/10.1234/clinical"
SOURCES = [("Clinical validation of imaging systems", DOI)]
ORIGINAL = "The model reduced delays by 45% [1]."
REVISED = "Evaluating delays requires a comparison with usual care [1]."


def recover(plan, call, notes=""):
    asyncio.run(verify_generated(plan, notes, "", SOURCES, "", call))


def draft(text=ORIGINAL):
    return dict(
        body=[("Evaluation", "", [("p", text)])], refs=["Clinical study " + DOI]
    )


def test_claim_repair_keeps_unaffected_text_and_citations(monkeypatch):
    monkeypatch.setattr(
        academic,
        "publication",
        lambda url: {"abstract": "The study excluded 45% of scans."},
    )
    plan = draft(
        "Clinical review is essential. " + ORIGINAL + " The baseline was 12 ms."
    )
    call = AsyncMock(return_value={"replacements": [REVISED]})
    recover(plan, call, "Baseline 12 ms")
    assert (
        plan["body"][0][2][0][1]
        == "Clinical review is essential. " + REVISED + " The baseline was 12 ms."
    )
    assert call.await_args.args[1]["items"] == [dict(kind="sentence", text=ORIGINAL)]
    assert len(plan["quantitySources"]) == 1


def test_exact_cited_sentence_and_user_input(monkeypatch):
    monkeypatch.setattr(
        academic,
        "publication",
        lambda url: {"abstract": "The model reduced delays by 45%."},
    )
    call = AsyncMock()
    plan = draft()
    recover(plan, call)
    assert plan["quantitySources"][0]["source"] == DOI
    plan = draft()
    recover(plan, call, "Reported reduction 45 percent")
    assert plan["quantitySources"][0]["source"] == "draft notes"
    call.assert_not_awaited()


@pytest.mark.parametrize(
    "bad", ["The model reduced delays by 50% [1].", "The estimate is uncertain.", ""]
)
def test_fail_closed(monkeypatch, bad):
    monkeypatch.setattr(academic, "publication", lambda url: {"abstract": ""})
    plan = draft()
    before = deepcopy(plan)
    with pytest.raises(ValueError):
        recover(plan, AsyncMock(return_value={"replacements": [bad]}))
    assert plan == before
    with pytest.raises(UnsupportedQuantity):
        verify_claims(plan, "")


def test_abstract_and_table():
    plan = draft("Evidence is limited.")
    plan["abstract"] = [
        ("p", "The reduction was 45%."),
        (
            "table",
            [["Outcome", "Change (%)"], ["Delay", "45"], ["Cost", "12"]],
            None,
            "Changes",
        ),
    ]
    recover(
        plan,
        AsyncMock(
            return_value={
                "replacements": ["Delay should be evaluated against a baseline."]
            }
        ),
        "Cost 12%",
    )
    assert plan["abstract"][1][1][1:] == [["Cost", "12"]]


def test_table_with_only_unsupported_values_becomes_qualitative():
    plan = draft("Evidence is limited.")
    plan["abstract"] = [
        (
            "table",
            [["Outcome", "Change (%)"], ["Delay", "45"], ["Cost", "30"]],
            None,
            "Changes",
        ),
    ]
    recover(plan, AsyncMock())
    rows = plan["abstract"][0][1]
    assert rows[0] == ["Evaluation criterion", "Proposed assessment"]
    assert "Unverified" not in str(rows)
    assert not re.search(r"\d", str(rows))


def test_expanded_healthcare_search(monkeypatch):
    async def query(client, service, topic):
        if topic == "artificial intelligence healthcare":
            return [
                (
                    "Artificial intelligence in health care",
                    "10.1234/clinical",
                    "Clinical validation of imaging systems and independent review of diagnostic decisions. "
                    * 2,
                )
            ]
        return []

    monkeypatch.setattr(research, "_query", query)
    assert asyncio.run(research.scholarly_sources("AI in healthcare"))[0][1] == DOI


def test_later_overflow_still_gets_repair(client, monkeypatch):
    from portal import routes_assignments as routes
    from portal.pdf_engine.planner import build_offline_example
    from tests.test_pdf_contracts import _create_and_fill
    from tests.test_quality_gate import _make_render_input

    # Use a known printable plan and simulate three distinct measured failures.
    plan = build_offline_example(_make_render_input("mini", "modern", totalPages=17))
    pages = iter([9, 10, 14])
    attempts = []

    def render(*args):
        page = next(pages, None)
        if page is not None:
            raise ValueError(
                f"Content on page {page} is too long. Shorten it and regenerate."
            )
        raise ValueError("Reached final render after three repairs")

    async def repair(kind, plan, msg, **kwargs):
        attempts.append(kwargs["allow_ai"])
        return kwargs["allow_ai"]

    monkeypatch.setattr(routes, "build_plan_async", AsyncMock(return_value=plan))
    monkeypatch.setattr(routes, "_render_binaries_sync", render)
    monkeypatch.setattr(routes, "repair_length_async", repair)
    did = _create_and_fill(
        client,
        "mini",
        contentSource="ai",
        notes="Assume 50 m horizontal distance, 28.87 m rise and 1.50 m instrument height.",
    )
    res = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf",
        json={"action": "generate", "includeAll": True},
    )
    assert attempts == [True, True, True]
    assert res.json()["detail"] == "Reached final render after three repairs"
