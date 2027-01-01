"""Failure-matrix coverage for generated page and review recovery."""

import asyncio
import copy
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from portal import routes_assignments as routes
from portal.pdf_engine import checkpoints, independent_review, layout_recovery
from tests.test_pdf_contracts import BASE_SYNTHETIC, _create_and_fill


SENTENCE = (
    "Relaxation keeps the shorter route when an adjacent vertex offers a lower total distance."
)
LATER = (
    SENTENCE + " The same comparison is then applied to every remaining unsettled vertex in order."
)
FIRST = (
    SENTENCE + " Each settled vertex keeps the distance recorded when it left the unsettled set."
)


def mini_plan(later=LATER, earlier=FIRST):
    return {
        "title": "Shortest paths",
        "bodyStart": 9,
        "abstract": [("p", "This abstract states the project aim without repeating later analysis.")],
        "body": [
            ("Method", "Chapter 3", [("p", earlier)]),
            ("Method", "Chapter 3 continued", [("p", later)]),
        ],
        "refs": [],
    }


def test_later_duplicate_sentence_is_removed_and_first_copy_stays():
    plan = mini_plan()
    message = f'Duplicated sentence on pages 9 and 10: "{SENTENCE[:70]}…".'
    assert layout_recovery.drop_later_duplicate(plan, "mini", 24, 9, 10, SENTENCE[:70])
    assert SENTENCE in plan["body"][0][2][0][1]
    assert SENTENCE not in plan["body"][1][2][0][1]
    assert "remaining unsettled vertex" in plan["body"][1][2][0][1]
    outcome = layout_recovery.repair_layout(mini_plan(), "mini", [("modern", message)], 24)
    assert outcome["changed"]


def test_duplicate_drop_refuses_to_empty_or_pad_a_paragraph():
    plan = mini_plan(later=SENTENCE)
    before = copy.deepcopy(plan)
    assert not layout_recovery.drop_later_duplicate(plan, "mini", 24, 9, 10, SENTENCE)
    assert plan == before


def test_later_citation_not_present_in_the_first_copy_is_kept():
    plan = mini_plan(later=SENTENCE[:-1] + " [2]. The later page still explains the remaining unsettled vertices.")
    assert not layout_recovery.drop_later_duplicate(plan, "mini", 24, 9, 10, SENTENCE[:70])


def test_exact_duplicate_table_is_removed_from_the_later_page_only():
    rows = [["Step", "Distance"], ["A", "0"], ["B", "4"]]
    plan = mini_plan()
    plan["body"][0][2].append(("table", rows, [0.5, 0.5], "Settled distances"))
    plan["body"][1][2].append(("table", copy.deepcopy(rows), [0.5, 0.5], "Settled distances"))
    assert layout_recovery.drop_later_duplicate_table(plan, "mini", 24, 10, "Settled distances")
    assert [block[0] for block in plan["body"][1][2]] == ["p"]
    assert plan["body"][0][2][-1][0] == "table"


def test_different_table_rows_are_not_rewritten():
    plan = mini_plan()
    plan["body"][0][2].append(("table", [["A", "1"], ["B", "2"], ["C", "3"]], [0.5, 0.5], "Results"))
    plan["body"][1][2].append(("table", [["A", "9"], ["B", "8"], ["C", "7"]], [0.5, 0.5], "Results"))
    before = copy.deepcopy(plan)
    assert not layout_recovery.drop_later_duplicate_table(plan, "mini", 24, 10, "Results")
    assert plan == before


@pytest.mark.parametrize("kind,pages,page", [
    ("mini", 12, 8),
    ("mini", 24, 9),
    ("caseStudy", 9, 2),
    ("seminar", 9, 2),
])
def test_page_mapping_covers_each_report_type(kind, pages, page):
    plan = {
        "bodyStart": 8 if pages == 12 else 9,
        "abstract": [("p", "Abstract text.")],
        "body": [("Intro", "", [("p", "Body text stays on the mapped page.")])],
    }
    assert layout_recovery.locate_blocks(plan, kind, page, pages)[0][1].startswith("Body")


@pytest.mark.parametrize("message,label", [
    ('Duplicated sentence on pages 9 and 10: "abc…".', "duplicated_sentence"),
    ('Duplicate table title "Results" on pages 9 and 10.', "duplicate_table"),
    ("Page 9: sparse body — content fill is 70.0% (minimum 76%, bands 50.0%, internal gap 20 pt).", "sparse"),
    ("Page count mismatch: expected 24, got 23.", "page_count"),
    ("Contents entry 'Conclusion' not found on page 23.", "contents"),
    ('Page 4: text outside the printable area: "edge".', "geometry"),
    ("Page 4: overlapping text near (40, 80).", "geometry"),
    ('Page 9: planned paragraph is missing or altered: "Lost sentence".', "clipped"),
])
def test_layout_failures_are_classified(message, label):
    assert layout_recovery.classify_layout(message) == label


def test_page_count_recovery_does_not_insert_filler_pages():
    plan = mini_plan()
    before = len(plan["body"])
    outcome = layout_recovery.repair_layout(
        plan, "mini", ["Page count mismatch: expected 24, got 25."], 24,
    )
    assert len(plan["body"]) == before
    assert 10 in outcome["overflow_pages"]


def test_mixed_sparse_and_duplicate_is_not_treated_as_sparse_only():
    failures = [
        ("modern", 'Duplicated sentence on pages 9 and 10: "abc…".'),
        ("classic", "Page 11: sparse body — content fill is 70.0%."),
    ]
    assert not layout_recovery.only_sparse(failures)


@pytest.mark.parametrize("finding,label", [
    ({"category": "citation placement", "message": "Move the citation."}, "citation"),
    ({"category": "unsupported calculation", "message": "The arithmetic is wrong."}, "mathematical"),
    ({"category": "technical error", "message": "The algorithm step is inverted."}, "technical"),
    ({"category": "figure caption", "message": "The diagram label is missing."}, "diagram"),
    ({"category": "heading mismatch", "message": "The heading does not match."}, "presentation"),
    ({"category": "unsupported claim", "message": "The field result is not in the sources."}, "factual"),
])
def test_review_findings_are_classified(finding, label):
    assert independent_review.classify_finding(finding) == label


def test_local_review_repair_drops_a_repeated_sentence_only():
    plan = {
        "abstract": [],
        "body": [
            ("Method", "", [("p", FIRST)]),
            ("Discussion", "", [("p", LATER)]),
        ],
    }
    finding = dict(
        block="2.0", category="repetition", severity="major",
        message="This sentence repeats earlier analysis.",
        evidence=SENTENCE,
    )
    assert independent_review.repair_local_defects(plan, [finding], set(), "caseStudy")
    assert SENTENCE in plan["body"][0][2][0][1]
    assert SENTENCE not in plan["body"][1][2][0][1]


def test_protected_calculation_is_not_locally_rewritten():
    plan = {"abstract": [], "body": [("Method", "", [("p", LATER)])]}
    finding = dict(
        block="1.0", category="repetition", severity="major",
        message="This sentence repeats earlier analysis.", evidence=SENTENCE,
    )
    before = copy.deepcopy(plan)
    assert not independent_review.repair_local_defects(plan, [finding], {"1.0"}, "caseStudy")
    assert plan == before


def test_student_facing_layout_errors_do_not_ask_for_manual_page_edits():
    leaked = (
        'Duplicated sentence on pages 9 and 10: "Relaxation keeps…". '
        "Contents entry 'Conclusion' not found on page 23. "
        'Page 4: text outside the printable area: "edge". '
        'Page 8: overlapping text "alpha" / "beta".'
    )
    safe = routes._student_safe_academic_detail(leaked)
    assert "Duplicated sentence" not in safe
    assert "Contents entry" not in safe
    assert "printable area" not in safe
    assert "overlapping text" not in safe


def test_combined_duplicate_and_contents_failures_repair_the_later_copy():
    plan = mini_plan()
    outcome = layout_recovery.repair_layout(plan, "mini", [
        ("modern", f'Duplicated sentence on pages 9 and 10: "{SENTENCE[:70]}…".'),
        ("classic", "Contents entry 'Method' not found on page 10."),
    ], 24)
    assert outcome["changed"]
    assert SENTENCE not in plan["body"][1][2][0][1]
    assert 10 in outcome["overflow_pages"]


def test_background_job_reuses_an_identical_running_request(client):
    did = _create_and_fill(client, "caseStudy", totalPages=9)
    first = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf/start",
        json={"action": "generate", "style": "modern", "includeAll": True},
    )
    assert first.status_code == 202, first.text
    second = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf/start",
        json={"action": "generate", "style": "modern", "includeAll": True},
    )
    assert second.status_code == 202, second.text
    assert second.json()["jobId"] == first.json()["jobId"]
    assert second.json().get("reused") is True


def test_generate_path_repairs_a_duplicated_sentence_without_resubmitting():
    seen = []

    def render_once(d, current, styles, template):
        later = current["body"][1][2][0][1]
        seen.append(later)
        if SENTENCE in later:
            raise routes._QualityAuditError([
                ("modern", f'Duplicated sentence on pages 9 and 10: "{SENTENCE[:70]}…".'),
            ])
        return {"modern": b"%PDF-ok"}, {"pages": 24}, {"modern": {"ok": True, "errors": []}}, True

    d = dict(kind="mini", input="Shortest paths", pages=24, modeInput="topic", source="ai", style="modern")
    req = SimpleNamespace(style="modern", action="generate")

    async def run():
        with patch.object(routes, "_prepare_render_input", return_value=d), patch.object(
            routes, "build_plan_async", return_value=mini_plan(),
        ), patch.object(routes, "_render_binaries_sync", side_effect=render_once), patch.object(
            routes, "get_ai_provider_status", return_value={"configured": False},
        ):
            try:
                await routes._render_impl("owner", "draft", req, None, {"draft": {}, "pinnedTemplate": {}})
            except Exception:
                pass

    asyncio.run(run())
    assert len(seen) >= 2
    assert SENTENCE in seen[0]
    assert SENTENCE not in seen[1]


@pytest.mark.parametrize("kind,pages", [("mini", 17), ("caseStudy", 9), ("seminar", 9)])
def test_empty_optional_fields_are_accepted_for_every_report_type(client, kind, pages):
    did = client.post("/api/tools/assignments/drafts", json={"reportType": kind}).json()["id"]
    payload = {
        **BASE_SYNTHETIC,
        "totalPages": pages,
        "date": "",
        "notes": "",
        "topicInput": "Trigonometry",
    }
    saved = client.put(f"/api/tools/assignments/drafts/{did}", json=payload)
    assert saved.status_code == 200, saved.text


def test_unusual_topic_text_is_stored_without_rewriting_the_form(client):
    did = client.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"}).json()["id"]
    topic = "Cryogenic valve chatter during LNG boil-off"
    payload = {**BASE_SYNTHETIC, "contentSource": "ai", "topicInput": topic, "totalPages": 9, "notes": ""}
    saved = client.put(f"/api/tools/assignments/drafts/{did}", json=payload)
    assert saved.status_code == 200, saved.text
    draft = client.get(f"/api/tools/assignments/drafts/{did}").json()
    assert draft["draft"]["topicInput"] == topic


def test_hosting_stays_on_one_worker_without_new_storage():
    root = Path(__file__).resolve().parents[1]
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    render = (root / "render.yaml").read_text(encoding="utf-8")
    assert "--workers 1" in dockerfile
    assert "plan: free" in render
    assert "redis" not in render.casefold()
    from portal.report_runtime import _limit_value
    assert _limit_value == 1


def test_concurrent_checkpoint_writes_keep_valid_json(tmp_path, monkeypatch):
    monkeypatch.setattr("portal.db.get_db_path", lambda: tmp_path / "db")
    with checkpoints.scope("layout", "input"):
        job = checkpoints.current.get()
        job.put("research", "kept")

        def writer(index):
            job.put(f"note-{index}", index)

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert job.get("research") == "kept"
        saved = checkpoints.json.loads(job.path.read_text())
        assert saved["input"] == job.key
        assert "research" in saved["outputs"]


def test_malformed_checkpoint_does_not_replace_saved_research(tmp_path, monkeypatch):
    monkeypatch.setattr("portal.db.get_db_path", lambda: tmp_path / "db")
    with checkpoints.scope("layout", "input"):
        job = checkpoints.current.get()
        job.put("research", "kept")
        job.path.write_text("{not-json", encoding="utf-8")
    with checkpoints.scope("layout", "input"):
        restored = checkpoints.current.get()
        assert restored.get("research") is None
        restored.put("research", "rebuilt")
        assert restored.get("research") == "rebuilt"


def test_band_coverage_deficit_asks_for_more_than_vertical_span():
    from portal.pdf_engine import independent_review as review
    from tests.test_v15_grounded_repair import rail_plan

    plan = rail_plan()
    words = review._page_words(plan)[1]
    span_only = review.sparse_word_needs(plan, "caseStudy", {2: (0.849, 0.849)})
    covered = review.sparse_word_needs(plan, "caseStudy", {2: (0.849, 0.849)}, {2: 0.393})
    assert span_only[1] == max(15, int(words * (0.90 / 0.849 - 1)))
    assert covered[1] > span_only[1]
    assert covered[1] >= 24


def test_review_keeps_balancing_until_band_coverage_passes():
    from portal.pdf_engine import independent_review as review
    from tests.test_v15_grounded_repair import D, GOOD, answer, job, rail_plan

    sentences = [
        "The stations also organised schooling beside the completed track.",
        "Those schools kept labouring families near the same construction camps.",
        "The camps therefore linked transport work with ordinary settlement.",
        "That settlement stayed tied to the stations that organised the work.",
    ]
    requested = []

    async def call(prompt, payload):
        if prompt == review.REPAIR_PROMPT:
            return {"changes": {"1.1": GOOD}}
        if prompt == review.BALANCE_PROMPT or "SOURCE-GROUNDED PAGE BALANCE" in prompt:
            requested.append(payload["blocks"]["1.1"]["addWords"])
            return {"additions": {"1.1": sentences[min(len(requested) - 1, len(sentences) - 1)]}}
        return answer(payload)

    async def rerender(candidate):
        text = candidate["body"][0][2][1][1]
        added = sum(sentence in text for sentence in sentences)
        if added < 4:
            raise review.SparseLayout(
                "Quality check failed (modern): Page 2: sparse or imbalanced body "
                "(span 84.9%, bands 44.3%, internal gap 29 pt).",
                {2: (0.849, 0.849)},
                {2: 0.393 + added * 0.02},
            )
        return candidate

    with job():
        fitted, result = asyncio.run(review.enforce(
            rail_plan(), D, call, rerender=rerender, grounded=True,
        ))
    text = fitted["body"][0][2][1][1]
    assert result["status"] == "passed"
    assert all(sentence in text for sentence in sentences)
    assert max(requested) >= 24


def test_quality_audit_error_keeps_the_lowest_band_coverage():
    err = routes._QualityAuditError(
        [("modern", "Page 17: sparse or imbalanced body (span 84.9%, bands 44.3%, internal gap 29 pt).")],
        {17: [0.849]},
        {17: 0.431},
    )
    assert err.coverage[17] == 0.431
    assert "bands 44.3%" in str(err)


def test_direct_preview_and_export_remain_owner_isolated(client, second_client):
    did = _create_and_fill(client, "caseStudy", totalPages=9)
    rendered = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf",
        json={"action": "generate", "includeAll": True},
    )
    assert rendered.status_code == 200, rendered.text[:300]
    modern = rendered.json()["variants"]["modern"]
    assert client.get(modern["downloadUrl"]).status_code == 200
    assert second_client.get(modern["downloadUrl"]).status_code == 404
    preview = modern.get("previewUrl") or modern.get("pageUrl")
    if preview:
        assert second_client.get(preview).status_code == 404
    docx = modern.get("docxUrl")
    if docx:
        assert client.get(docx).status_code == 200
        assert second_client.get(docx).status_code == 404
