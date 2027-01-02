"""Preflight PAIR: reviewed content is published as a validated PDF and Word pair."""

import io
import zipfile

import pytest
from docx import Document

from portal import report_docx
from portal.pdf_engine import cache, paired_export
from tests.test_v15_preflight_lifecycle import flow  # noqa: F401


def breaker(failure, calls):
    def broken(*args):
        calls.append(args[-1])
        if failure == "crash":
            raise RuntimeError("private-detail")
        return b"not-a-docx"
    return broken


def test_pair_is_stored_together_and_served_without_rebuilding(flow, monkeypatch):
    data = flow.generate(includeAll=True).json()
    folder = flow.cache / data["renderId"]
    calls = []
    monkeypatch.setattr(report_docx, "build", breaker("crash", calls))
    for style, variant in data["variants"].items():
        body = flow.client.get(variant["docxUrl"]).content
        assert body == (folder / f"{style}.docx").read_bytes()
        assert Document(io.BytesIO(body)).paragraphs
    assert not calls


@pytest.mark.parametrize("failure", ["crash", "corrupt"])
def test_word_failure_publishes_nothing_and_keeps_the_previous_pair(flow, monkeypatch, failure):
    first = flow.generate().json()
    variant = first["variants"]["modern"]
    before = [flow.client.get(variant[k]).content for k in ("downloadUrl", "docxUrl")]
    calls = []
    with monkeypatch.context() as m:
        m.setattr(report_docx, "build", breaker(failure, calls))
        failed = flow.generate(action="rerender")
    assert failed.status_code == 503 and "WORD_EXPORT_FAILED" in failed.text
    assert "private-detail" not in failed.text
    assert len(calls) == (1 if failure == "crash" else 2)
    assert flow.published() == [first["renderId"]]
    assert [flow.client.get(variant[k]).content for k in ("downloadUrl", "docxUrl")] == before
    assert flow.generate(action="rerender").status_code == 200


def test_word_failure_on_first_generation_leaves_no_render(flow, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(report_docx, "build", breaker("crash", []))
        assert flow.generate().status_code == 503
    assert not flow.published()
    assert flow.generate().status_code == 200


def test_one_truncated_build_is_retried_before_publication(flow, monkeypatch):
    real, calls = report_docx.build, []

    def flaky(*args):
        calls.append(1)
        return b"truncated" if len(calls) == 1 else real(*args)
    monkeypatch.setattr(report_docx, "build", flaky)
    assert flow.generate().status_code == 200 and len(calls) == 4


def test_damaged_stored_document_is_rebuilt_from_the_same_content(flow):
    data = flow.generate().json()
    (flow.cache / data["renderId"] / "modern.docx").write_bytes(b"PK damaged")
    body = flow.client.get(data["variants"]["modern"]["docxUrl"]).content
    assert "word/document.xml" in zipfile.ZipFile(io.BytesIO(body)).namelist()


def test_incomplete_pair_is_refused_by_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "PDF_CACHE_DIR", tmp_path / "c")
    monkeypatch.setattr(cache, "get_pdf_page_count", lambda _: 9)
    with pytest.raises(ValueError):
        cache.store_rendered_variants(owner_id="o", draft_id="d", revision_hash="r", template_revision=1,
                                      report_title="t", binaries={"modern": b"%PDF-1", "classic": b"%PDF-1"},
                                      documents={"modern": b"PK"})
    assert not list((tmp_path / "c").iterdir())
    assert cache.stored_document(tmp_path, {"docxSha256": []}, "modern") is None


def test_preparation_does_not_mutate_the_plan(monkeypatch):
    plan = {"title": "t", "items": (1, 2)}
    seen = []
    monkeypatch.setattr(paired_export, "checked_word", lambda s, style: seen.append(s["plan"]) or s["plan"].clear())
    paired_export.prepare({"input": {}, "plan": plan, "template": {}}, ["modern", "classic"])
    assert plan == {"title": "t", "items": (1, 2)} and seen[0] is not seen[1]
