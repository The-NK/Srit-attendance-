"""Synthetic regression cases for measurement scope, recovery and interrupted exports."""

import asyncio
import copy
import io
from unittest.mock import AsyncMock

import pytest
from docx import Document

from portal.pdf_engine import academic, cache, checkpoints, evidence, provenance
from portal.pdf_engine.claim_recovery import verify_generated

URL = "https://doi.org/10.1234/offline"
PASSAGE = "The trial measured an average delay of 17 ms under constant load."
NOTES = "For the worked example assume an average delay of 17 ms."
PUBLISHED = "The study measured an average delay of 17 ms [1]."
UNSUPPORTED = "We measured an average delay of 17 ms."
SAFE = "An illustrative delay of 17 ms sets the starting point for the comparison."


def plan(text):
    return {"body": [("Analysis", "", [("p", text)])], "refs": [URL]}


@pytest.fixture
def ledger():
    entry = dict(citation=1, url=URL, metadataStatus="verified", passage=PASSAGE)
    token = evidence.active.set({"researchLedger": [entry]})
    try:
        yield entry
    finally:
        evidence.active.reset(token)


@pytest.mark.parametrize("text", [
    PUBLISHED + " " + SAFE,
    "The experiment measured an average delay of 0.017 s [1].",
    "The delay will be measured against a target of 17 ms.",
    "The assumed delay of 17 ms was not measured.",
    "The delay is measured in ms. The model predicts a delay of 17 ms.",
    "The proposed simulation would use an input delay of 17 ms.",
    "The model predicts 17 ms. No measurements were recorded.",
])
def test_do_not_conflate_predictions_protocols_and_findings(ledger, text):
    provenance.verify_claims(plan(text), NOTES)


@pytest.mark.parametrize("text", [
    PUBLISHED + " " + UNSUPPORTED,
    PUBLISHED + " Field tests measured an average delay of 17 ms.",
    PUBLISHED[:-1] + ", but we measured an average delay of 17 ms.",
    "We measured an average delay of 17 ms [1].",
    "Our experiment recorded a delay of 17 ms [1].",
    "No failures were observed over 17 ms.",
    "We simulated a delay of 17 ms [1].",
    "The study measured a delay of 17 ms. The introduction discusses prior trials [1].",
    "The study measured a delay of 17 ms [2].",
])
def test_neighbouring_or_identical_number_cannot_authorize_measurements(ledger, text):
    with pytest.raises(provenance.UnsupportedMeasurement):
        provenance.verify_claims(plan(text), NOTES)


def test_only_actual_supplied_evidence_counts(ledger):
    notes = "Method: timestamp both endpoints. Dataset: all ten packets. Results: delay of 17 ms."
    provenance.verify_claims(plan(UNSUPPORTED), notes)
    for bad in (NOTES, notes.replace("17", "18"), "Method dataset results. Assume 17 ms."):
        with pytest.raises(provenance.UnsupportedMeasurement):
            provenance.verify_claims(plan(UNSUPPORTED), bad, teaching=notes)


def test_explicit_verified_abstract_and_wrong_citation(monkeypatch):
    monkeypatch.setattr(academic, "publication", lambda url: dict(abstract=PASSAGE))
    data = plan(PUBLISHED)
    data["numericEvidence"] = [
        dict(basis="cited", value="17", unit="ms", url=URL, citation="[1]", passage=PASSAGE)
    ]
    provenance.verify_claims(data, "")
    assert data["quantitySources"][0]["source"] == URL
    data["body"] = plan(PUBLISHED.replace("[1]", "[2]"))["body"]
    with pytest.raises(ValueError):
        provenance.verify_claims(data, "")


@pytest.mark.parametrize("change", [
    {"periodMismatch": True}, {"metadataStatus": "retrieved"}, {"url": URL + "-different"},
    {"passage": "The trial measured an average delay of 17 seconds."},
    {"passage": "The trial measured an average power of 17 W."},
    {"passage": "The trial measured a pulse width of 17 ms."},
])
def test_same_number_is_insufficient(ledger, change):
    ledger.update(change)
    with pytest.raises(ValueError):
        provenance.verify_claims(plan(PUBLISHED), "")


@pytest.mark.parametrize("text", [
    PUBLISHED + " " + UNSUPPORTED,
    PUBLISHED[:-1] + ", but we measured an average delay of 17 ms.",
    PUBLISHED + " " + UNSUPPORTED + " This result proves that the system is superior.",
])
def test_preserve_supported_statement_and_remove_false_dependents(ledger, text):
    data = plan(text)
    call = AsyncMock()
    asyncio.run(verify_generated(data, NOTES, "", [], "", call))
    call.assert_not_awaited()
    assert data["body"][0][2][0][1] == PUBLISHED
    provenance.verify_claims(data, NOTES)


def test_row_local_units_and_attribution(ledger):
    rows = [["Method", "Delay (ms)"], ["Published [1]", "17"], ["We measured", "17"]]
    data = {"body": [("Analysis", "", [("table", rows, [0.6, 0.4], "Reported delay")])], "refs": [URL]}
    with pytest.raises(provenance.UnsupportedMeasurement):
        provenance.verify_claims(data, NOTES)
    asyncio.run(verify_generated(data, NOTES, "", [], "", AsyncMock()))
    assert data["body"][0][2][0][1] == rows[:2]


def test_repair_rejects_malformed_and_fabricated_replacements(ledger):
    data = plan(UNSUPPORTED)
    before = copy.deepcopy(data)
    call = AsyncMock(side_effect=[None, {"replacements": ["We observed improved delay."]}])
    with pytest.raises(provenance.UnsupportedMeasurement):
        asyncio.run(verify_generated(data, NOTES, "", [], "", call))
    assert data == before
    assert call.await_count == 2 and call.await_args_list[0] != call.await_args_list[1]


def test_single_sentence_rebuild_does_not_keep_fake_evidence(ledger):
    data = plan(UNSUPPORTED)
    data["numericEvidence"] = [{"basis": "measured", "value": "17", "unit": "ms"}]
    with pytest.raises(provenance.ModelMeasurement):
        provenance.verify_claims(data, NOTES)
    correct = "Estimating delay would require timestamps at both endpoints."
    call = AsyncMock(side_effect=[{"replacements": ["We obtained 12 ms."]}, {"replacements": [correct]}])
    asyncio.run(verify_generated(data, NOTES, "", [], "", call))
    assert data["numericEvidence"] == [] and data["quantitySources"] == []
    assert data["body"][0][2][0][1] == correct
    assert call.await_count == 2


@pytest.mark.parametrize("exc", [asyncio.CancelledError, asyncio.TimeoutError])
def test_cancel_or_timeout_leaves_original_intact(ledger, exc):
    original = plan(UNSUPPORTED)
    with pytest.raises(exc):
        asyncio.run(verify_generated(original, NOTES, "", [], "", AsyncMock(side_effect=exc)))
    assert original == plan(UNSUPPORTED)


def test_corruption_and_late_worker_leave_prior_research(tmp_path, monkeypatch):
    monkeypatch.setattr("portal.db.get_db_path", lambda: tmp_path / "db")
    with checkpoints.scope("test", "input"):
        old = checkpoints.current.get()
        old.put("research", "checked")
        bad = ["bad-type", []]
        old.data["validated_plan"] = [checkpoints.digest(bad), bad]
        old.save()
        with checkpoints.scope("test", "input"):
            current = checkpoints.current.get()
            assert current.get("validated_plan") is None
            current.put("independent-review-unresolved-v15", {"plan": "stale"})
            current.commit_repair({"title": "New plan"})
            old.put("validated_plan", {"title": "Superseded"})
        old.complete()
    with checkpoints.scope("test", "input"):
        saved = checkpoints.current.get()
        assert saved.get("research") == "checked"
        assert saved.get("independent-review-unresolved-v15") is None
        assert saved.get("validated_plan") == {"title": "New plan"}


def test_interrupted_save_rolls_back_memory_and_disk(tmp_path, monkeypatch):
    monkeypatch.setattr("portal.db.get_db_path", lambda: tmp_path / "db")
    with checkpoints.scope("test", "input"):
        job = checkpoints.current.get()
        job.put("draft", "first")
        before = job.path.read_bytes()

        def fail(*args):
            raise OSError("no space")

        monkeypatch.setattr(checkpoints.os, "replace", fail)
        with pytest.raises(OSError):
            job.put("draft", "second")
        assert job.get("draft") == "first" and job.path.read_bytes() == before
        assert not list(job.path.parent.glob("*.tmp"))


def test_failed_publication_preserves_prior_file(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "PDF_CACHE_DIR", tmp_path)
    monkeypatch.setattr(cache, "get_pdf_page_count", lambda _: 1)
    base = dict(owner_id="owner", draft_id="draft", revision_hash="version",
                template_revision=1, report_title="Report", snapshot={"input": {}})
    old = cache.store_rendered_variants(**base, binaries={"modern": b"%PDF-previous"})
    with pytest.raises(ValueError):
        cache.store_rendered_variants(**base, binaries={"modern": b"%PDF-new", "classic": b"bad"})
    assert [p.name for p in tmp_path.iterdir()] == [old["renderId"]]
    lookup = dict(owner_id="owner", draft_id="draft", style="modern", render_id=old["renderId"])
    path, _ = cache.load_verified_render(**lookup)
    assert path.read_bytes() == b"%PDF-previous"
    path.write_bytes(b"%PDF-changed")
    with pytest.raises(ValueError):
        cache.load_verified_render(**lookup)


@pytest.mark.parametrize("failure", ["truncated", "timeout"])
def test_endpoint_recovers_local_pdf_and_docx_once(client, monkeypatch, failure):
    from portal import report_docx, routes_assignments as routes
    from tests.test_pdf_contracts import _create_and_fill

    build_pdf, build_word = routes.render_pdf_bytes, report_docx.build
    styles, words = [], []

    def broken():
        if failure == "timeout":
            raise TimeoutError("interrupted local export")
        return b"%PDF-truncated"

    def pdf(d, *args, **kwargs):
        styles.append(d["style"])
        return broken() if len(styles) == 1 else build_pdf(d, *args, **kwargs)

    def word(*args, **kwargs):
        words.append(True)
        return broken() if len(words) == 1 else build_word(*args, **kwargs)

    monkeypatch.setattr(routes, "render_pdf_bytes", pdf)
    monkeypatch.setattr(report_docx, "build", word)
    did = _create_and_fill(client, "caseStudy")
    response = client.post(f"/api/tools/assignments/drafts/{did}/render-pdf",
                           json={"action": "generate", "includeAll": True})
    assert response.status_code == 200, response.text[:300]
    assert len(styles) == 4 and styles[0] == styles[1] and len(set(styles)) == 3
    exported = client.get(response.json()["variants"]["modern"]["docxUrl"])
    assert exported.status_code == 200
    assert len(words) == 2 and Document(io.BytesIO(exported.content)).tables
@pytest.mark.parametrize("code,status,category", [
    ("AI_RATE_LIMIT", 429, "PROVIDER_LIMIT"),
    ("AI_TIMEOUT", 504, "PROVIDER_TIMEOUT"),
    ("AI_INVALID_SCHEMA", 502, "PROVIDER_RESPONSE_INVALID"),
    ("AI_HIGH_DEMAND", 503, "PROVIDER_UNAVAILABLE"),
])
def test_provider_block_keeps_research_and_private_details(client, monkeypatch, code, status, category):
    from portal import routes_assignments as routes
    from portal.pdf_engine.academic_plan import RecoverableAcademicError
    from tests.test_pdf_contracts import _create_and_fill

    saved = []

    async def unavailable(*args, **kwargs):
        job = checkpoints.current.get()
        job.put("research", "checked")
        saved.append(job)
        error = ValueError("private provider response")
        error.provider_failure = True
        error.provider_code = code
        raise RecoverableAcademicError("private wrapper") from error

    monkeypatch.setattr(routes, "build_plan_async", unavailable)
    did = _create_and_fill(client, "caseStudy", contentSource="ai", topicInput="Signal processing")
    response = client.post(f"/api/tools/assignments/drafts/{did}/render-pdf", json={"action": "generate"})
    assert response.status_code == status and response.json()["error"]["code"] == category
    assert "private" not in response.text and "downloadUrl" not in response.text
    assert len(saved) == 1 and saved[0].path.is_file() and saved[0].get("research") == "checked"


def test_own_measurements_required_cannot_be_replaced_by_proposal(ledger):
    data = plan(SAFE + " " + UNSUPPORTED)
    before = copy.deepcopy(data)
    call = AsyncMock()
    with pytest.raises(provenance.UnsupportedMeasurement):
        asyncio.run(verify_generated(data, "Use only my own measurements. " + NOTES, "", [], "", call))
    assert data == before
    call.assert_not_awaited()


def test_timeout_then_scoped_retry_corrects_single_claim(ledger):
    data = plan(UNSUPPORTED)
    fixed = "Checking delay requires comparable timestamps at both endpoints."
    call = AsyncMock(side_effect=[asyncio.TimeoutError(), {"replacements": [fixed]}])
    asyncio.run(verify_generated(data, NOTES, "", [], "", call))
    assert data["body"][0][2][0][1] == fixed
    assert call.await_count == 2 and call.await_args_list[0] != call.await_args_list[1]


def test_malformed_numeric_repair_retries_only_until_valid():
    data = plan("Estimated energy consumption fell by 12%.")
    fixed = "Estimating energy consumption requires a documented baseline."
    call = AsyncMock(side_effect=[None, {"replacements": [fixed]}])
    asyncio.run(verify_generated(data, "", "", [], "", call))
    assert data["body"][0][2][0][1] == fixed and call.await_count == 2


def test_same_value_in_different_uncited_sentence_is_not_a_repair_target_for_the_source(ledger):
    data = plan(PUBLISHED + " All networks guarantee a delay of 17 ms.")
    fixed = "Network delay depends on the particular operating conditions."
    call = AsyncMock(return_value={"replacements": [fixed]})
    asyncio.run(verify_generated(data, "", "", [], "", call))
    assert data["body"][0][2][0][1] == PUBLISHED + " " + fixed
    assert len(call.await_args.args[1]["items"]) == 1
