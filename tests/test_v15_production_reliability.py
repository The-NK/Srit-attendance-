"""Fault-injection and recovery coverage for generator-caused assignment failures."""

import asyncio
import copy
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from portal import routes_assignments as routes
from portal.pdf_engine import cache, evidence, foundational_equations, planner, provenance, semantic_v9
from portal.pdf_engine.claim_recovery import verify_generated
from portal.pdf_engine.performance_recovery import recover_generated_performance, repair_performance
from portal.reliability import ReliabilityError
from tests.test_v15_generation_recovery import BAD, report


MIXED = "The query latency was 0.5 s for 100 records."
DEPENDENT = BAD + " Therefore this is faster."


def test_mixed_generated_performance_is_rewritten_without_inventing_evidence():
    plan = report(MIXED)
    before = copy.deepcopy(plan)
    with pytest.raises(semantic_v9.PerformanceEvidenceError):
        repair_performance(plan, "")
    assert plan == before
    assert recover_generated_performance(plan, "")
    assert MIXED not in plan["body"][0][2][0][1]
    assert "0.5 s" not in plan["body"][0][2][0][1]
    assert "100" not in plan["body"][0][2][0][1]
    semantic_v9.validate_semantics(plan)
    provenance.verify_claims(plan, "")


def test_dependent_generated_conclusion_is_withdrawn_with_the_result():
    plan = report(DEPENDENT)
    assert recover_generated_performance(plan, "")
    text = plan["body"][0][2][0][1]
    assert BAD not in text
    assert "Therefore this is faster" not in text
    semantic_v9.validate_semantics(plan)


def test_student_supplied_performance_values_are_not_rewritten():
    plan = report("The response time target is 0.5 s.")
    before = copy.deepcopy(plan)
    with pytest.raises(semantic_v9.PerformanceEvidenceError):
        recover_generated_performance(plan, "Target 0.5 s.")
    assert plan == before


def test_cited_generated_row_is_not_rewritten_without_local_support():
    plan = report("Latency was 0.5 s.")
    plan["body"][0][2][0] = ("table", [
        ["Platform", "Latency (s)"],
        ["Study", "0.5 [1]"],
    ], [0.5, 0.5], "Cited comparison")
    assert recover_generated_performance(plan, "")
    assert plan["body"][0][2][0][1][1][1] == "Test required"
    assert "0.5" not in plan["body"][0][2][0][1][1][1]
    semantic_v9.validate_semantics(plan)


def test_cited_equation_and_dependent_chart_are_withdrawn_together():
    plan = report("The study reports a query latency of 0.5 s [1]. Therefore this result is faster.")
    plan["body"][0][2].append(("fig", "bar", "Bar chart of query latency in s.", {
        "title": "Query latency (s)",
        "unit": "s",
        "basis": "illustrative",
        "dataExplanation": "Illustrative latency values used only for the withdrawn comparison.",
        "bars": [["A", 0.5], ["B", 0.8], ["C", 1.1]],
        "highlight": 0,
    }))
    plan["body"][0][2].append(("p", "The response time equation is t = 0.5 s."))
    assert recover_generated_performance(plan, "")
    text = " ".join(block[1] if block[0] == "p" else block[2] for block in plan["body"][0][2])
    assert "0.5 s" not in text
    assert "Therefore this result is faster" not in text
    assert plan["body"][0][2][1][1] == "flow"
    semantic_v9.validate_semantics(plan)
    provenance.verify_claims(plan, "")


def test_supported_cited_performance_claim_is_preserved():
    plan = report("The study reports a latency of 0.5 s [1].")
    token = evidence.active.set({"researchLedger": [{
        "citation": 1, "url": "https://doi.org/10.1234/latency", "metadataStatus": "verified",
        "passage": "The study reports a latency of 0.5 s.",
    }]})
    try:
        before = copy.deepcopy(plan)
        assert not semantic_v9.performance_claim_issues(plan)
        assert not recover_generated_performance(plan, "")
        assert plan == before
    finally:
        evidence.active.reset(token)


def test_verify_generated_recovers_mixed_and_dependent_claims():
    plan = report(MIXED + " " + DEPENDENT)
    asyncio.run(verify_generated(plan, "", "", [], "", AsyncMock()))
    text = plan["body"][0][2][0][1]
    assert "0.5 s" not in text
    assert "Therefore this is faster" not in text
    semantic_v9.validate_semantics(plan)
    before = copy.deepcopy(plan)
    asyncio.run(verify_generated(plan, "", "", [], "", AsyncMock()))
    assert plan == before


def test_oversized_optional_python_snippet_is_compacted_locally():
    source = ("# Explain the implementation without changing the program.\n" * 40) + (
        "values = [3, 2, 1]\nassert sorted(values) == [1, 2, 3]\nprint(sorted(values))"
    )
    assert len(source.splitlines()) > 18
    cleaned = planner._clean_code_snippet(source, "Python")
    assert cleaned is not None
    assert len(cleaned[1].splitlines()) <= 18
    assert "assert sorted(values) == [1, 2, 3]" in cleaned[1]


def test_foundational_review_retries_one_incomplete_reply():
    plan = {
        "abstract": [],
        "body": [("Method", "", [
            ("p", "Relaxation retains the shorter of the current distance and the distance through an adjacent vertex."),
            ("eq", "d(v) = min(d(v), d(u) + w(u, v))"),
        ])],
        "refs": [],
    }
    contract = {"topic": "Shortest paths", "disciplines": ["software"], "standardEquations": [], "sources": []}
    call = AsyncMock(side_effect=[
        {"equations": "incomplete"},
        {"equations": [{
            "id": "0", "approved": True, "name": "Edge relaxation",
            "explanation": "d is the current distance and w is the edge weight; Dijkstra requires nonnegative weights.",
        }]},
    ])
    asyncio.run(foundational_equations.verify(plan, contract, "", "", call))
    assert call.await_count == 2
    assert [b[1] for b in plan["body"][0][2] if b[0] == "eq"] == ["d(v) = min(d(v), d(u) + w(u, v))"]


def test_student_facing_academic_errors_do_not_ask_to_edit_generated_content():
    leaked = (
        "Missing paragraphs for Analysis. Regenerate this section. "
        "Invalid chart number. Check every value and unit. "
        "Unsupported performance quantity 0.5 s: supply independently verified evidence. "
        "Shorten the code example to at most 18 lines of fewer than 76 characters. "
        "Please regenerate."
    )
    safe = routes._student_safe_academic_detail(leaked)
    assert "Regenerate this section" not in safe
    assert "Check every value and unit" not in safe
    assert "supply independently verified evidence" not in safe
    assert "Shorten the code example" not in safe
    assert "Please regenerate" not in safe
    assert "saved work" in safe or "could not be verified" in safe


def test_corrupt_preview_png_is_rebuilt_from_the_verified_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "PDF_CACHE_DIR", tmp_path)
    monkeypatch.setattr(cache, "get_pdf_page_count", lambda _: 1)
    rebuilt = b"\x89PNG\r\n\x1a\n" + b"fresh-preview" + b"IEND\xaeB`\x82"
    monkeypatch.setattr(cache, "rasterize_pdf_page", lambda *args, **kwargs: rebuilt)
    stored = cache.store_rendered_variants(
        owner_id="owner", draft_id="draft", revision_hash="version",
        template_revision=1, report_title="Report", snapshot={"input": {}},
        binaries={"modern": b"%PDF-preview"},
    )
    png_path = tmp_path / stored["renderId"] / "modern_p001.png"
    png_path.write_bytes(b"truncated")
    data = cache.get_or_rasterize_page_png(
        render_id=stored["renderId"], owner_id="owner", draft_id="draft",
        style="modern", page_num_1based=1,
    )
    assert data == rebuilt
    assert png_path.read_bytes() == rebuilt


def test_word_export_failure_is_recoverable(client, monkeypatch):
    from portal import report_docx
    from tests.test_pdf_contracts import _create_and_fill

    did = _create_and_fill(client, "caseStudy")
    rendered = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf",
        json={"action": "generate", "includeAll": True},
    )
    assert rendered.status_code == 200, rendered.text[:300]
    monkeypatch.setattr(report_docx, "build", lambda *args, **kwargs: b"not-a-docx")
    exported = client.get(rendered.json()["variants"]["modern"]["docxUrl"])
    assert exported.status_code == 503
    assert "Retry the download" in exported.json()["detail"]
    assert "verified PDF is saved" in exported.json()["detail"]


def test_generate_job_hides_private_performance_detail():
    error = semantic_v9.PerformanceEvidenceError("Private figure", {(1, 0, 0, None): set()})
    d = dict(kind="mini", input="Sorting", pages=24, modeInput="topic", source="ai", style="modern")
    req = SimpleNamespace(style="modern", action="generate")

    async def run():
        with patch.object(routes, "_prepare_render_input", return_value=d), patch.object(
            routes, "build_plan_async", side_effect=error
        ), pytest.raises(ReliabilityError) as ctx:
            await routes._render_impl("owner", "draft", req, None, {"draft": {}, "pinnedTemplate": {}})
        return ctx.value

    failure = asyncio.run(run())
    message, details = routes._safe_job_error(failure)
    assert details["code"] == "PERFORMANCE_EVIDENCE_REQUIRED"
    assert "Private figure" not in message
    assert "form needs no changes" in message
    assert "Check the edited claim" not in message
