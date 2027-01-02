"""Checks on the committed occurrence index built by scripts/index_failure_corpus.py."""

import collections
import copy
import json

import pytest

from scripts import index_failure_corpus as ic
from scripts import replay_open_occurrences as ro

ROWS = ic.load(ic.ACCEL / ic.INDEX_NAME)
SUMMARY = ic.load(ic.ACCEL / ic.SUMMARY_NAME)
CORPUS = ic.load(ic.CORPUS)
BY_ID = {r["occurrence_id"]: r for r in ROWS}


def family(name):
    return [r for r in ROWS if r["family"] == name]


def test_every_fixture_entry_is_indexed():
    assert len(CORPUS["failures"]) >= 326 and len(CORPUS["findings"]) >= 550
    failures, findings = family("fixture_failure"), family("fixture_finding")
    assert [r["locator"] for r in failures] == [f"failures[{i}]" for i in range(len(CORPUS["failures"]))]
    assert [r["locator"] for r in findings] == [f"findings[{i}]" for i in range(len(CORPUS["findings"]))]
    assert [r["dedup_group"] for r in failures] == [ic.failure_key(f) for f in CORPUS["failures"]]
    assert [r["dedup_group"] for r in findings] == [ic.finding_key(f["finding"]) for f in CORPUS["findings"]]
    rounds = [s for run in CORPUS["liveRounds"] for s in run["rounds"]]
    assert len(family("fixture_review_sequence")) == len(CORPUS["liveRounds"])
    assert len(family("fixture_review_round")) == len(rounds)
    assert len(family("fixture_round_finding")) == sum(len(s["findings"]) for s in rounds)
    assert len(family("fixture_plan")) == len(CORPUS["plans"])
    case = ic.load(ic.CODE_CASE)
    assert len(family("fixture_code_variant")) == 1 + len(case["repairs"])
    assert len(family("fixture_analysis")) == 1


def test_ids_are_unique_and_references_resolve():
    assert len(BY_ID) == len(ROWS)
    seen = {}
    for r in ROWS:
        assert list(r) == list(ic.COLUMNS)
        key = (r["layer"], r["dedup_group"])
        assert r["duplicate_of"] == seen.get(key, "")
        seen.setdefault(key, r["occurrence_id"])
        if r["fixture_ref"]:
            ref = BY_ID[r["fixture_ref"]]
            assert ref["layer"] == "fixture" and ref["dedup_group"] == r["dedup_group"]
        if r["same_attempt_as"]:
            assert BY_ID[r["same_attempt_as"]]["anchor"] == r["anchor"]


def test_summary_counts_match_the_index():
    agg = SUMMARY["aggregate_checks"]["test_replay_recovers_most_recorded_examples"]
    again = ic.summarize(ROWS, SUMMARY["captures"], agg, SUMMARY["anchor_results"]["applied"])
    assert again == SUMMARY
    for c in [SUMMARY["total"], *SUMMARY["by_kind"].values(), *SUMMARY["by_family"].values()]:
        assert c["replayable"] + c["missing_context"] == c["raw"]
        assert 0 < c["deduplicated"] <= c["raw"]
    assert sum(c["raw"] for c in SUMMARY["by_layer"].values()) == len(ROWS)


def test_raw_archive_occurrences_survive_deduplication():
    attempts = ic.load(ic.DOCS / "attempts.json")
    assert len(family("attempts")) == len(attempts)
    assert len(family("responses")) == len(ic.files(ic.DOCS, "*-response.json.gz"))
    assert len(family("failure_files")) == sum(len(ic.load(p)) for p in ic.files(ic.DOCS, "*failures*"))
    assert len(family("checkpoints")) == len(ic.files(ic.DOCS, "checkpoints/*.json.gz"))
    assert len(family("model_responses")) == sum(len(ic.jsonl(p)) for p in ic.files(ic.DOCS, "model-responses*"))
    scope = SUMMARY["builder_scope"]
    assert all(c["raw"] > c["deduplicated"] for c in scope["by_kind"].values())
    if {"live9c", "live9d"} <= set(SUMMARY["captures"]):
        assert scope["fixture_entries_traced"] == scope["fixture_entries"]


def test_successful_controls_are_preserved():
    attempts = ic.load(ic.DOCS / "attempts.json")
    expected = [f"[{i}]" for i, a in enumerate(attempts) if a["status"] == 200 and a["exported"]]
    assert expected and [r["locator"] for r in family("attempts") if r["kind"] == "control"] == expected
    assert sum(r["kind"] == "control" for r in family("responses")) == len(expected)
    clean = sum(not s["findings"] for run in CORPUS["liveRounds"] for s in run["rounds"])
    assert clean and sum(r["kind"] == "control" for r in family("fixture_review_round")) == clean


def test_no_failure_is_labelled_success():
    for r in ROWS:
        assert (r["outcome"] in ic.SUCCESS) == (r["kind"] == "control")
        if isinstance(r["status"], int) and r["status"] >= 400:
            assert r["kind"] == "failure"
        if r["outcome"] == "succeeded":
            assert r["scope"] in ("report_attempt", "report_resume")
    assert ic.run_outcome(503) == ("failure", "failed")
    assert ic.run_outcome(200, error="x") == ("failure", "failed")
    assert ic.run_outcome(200, ok=False) == ("failure", "failed")
    assert ic.run_outcome(None)[0] != "control"
    runs = {r["anchor"]: r for r in family("live_metrics")}
    assert runs["live9e"]["outcome"] == "failed" and runs["live9d"]["kind"] == "disputed"


def test_notable_runs_are_labelled():
    tags = collections.Counter(t for r in SUMMARY["notable_runs"] for t in r["tags"])
    assert tags["long_wait_721s"] and tags["smoke_214s"] == 1 and tags["later_unsuccessful"]
    for r in SUMMARY["notable_runs"]:
        assert all(r[k] for k in ("source", "revision", "scope", "outcome"))
        if "later_unsuccessful" in r["tags"]:
            assert r["kind"] in ("failure", "disputed")


def test_rows_carry_only_short_labels_and_evidence_columns():
    for r in ROWS:
        assert isinstance(r["replayable"], bool)
        assert r["replayable"] == (r["replay_boundary"] != "none")
        assert r["replayable"] or r["missing_context"]
        assert len(r["category"]) <= 48 and " " not in r["category"]
        assert all(r[c] in ic.ANCHOR_VALUES for c in ic.ANCHOR_COLUMNS)
        assert (r["component"] == "NOT_RUN") == (not r["component_check"])
    assert all(r["component"] != "NOT_RUN" for r in ROWS if r["layer"] == "fixture")


def test_component_checks_run_on_a_sample():
    from tests import test_v15_failure_replay as t
    for i in (0, len(CORPUS["failures"]) - 1):
        assert ic.verdict(ic.check_failure, t, CORPUS["failures"][i]) == family("fixture_failure")[i]["component"]
    for i in (0, len(CORPUS["findings"]) - 1):
        assert ic.verdict(ic.check_finding, t, CORPUS["findings"][i]) == family("fixture_finding")[i]["component"]


def test_anchor_results_fill_only_their_columns(tmp_path):
    rows = copy.deepcopy([r for r in ROWS if r["anchor"] == "live9c"])
    ic.apply_anchors(rows, {})
    before = copy.deepcopy(rows)
    target = next(r for r in rows if not r["primary"])
    ic.apply_anchors(rows, {"live9c": {"recorded_full_flow": "FAIL"},
                            target["occurrence_id"]: {"reconstructed_integration": "PASS"}})
    for old, new in zip(before, rows):
        assert new["recorded_full_flow"] == ("FAIL" if new["primary"] else "NOT_RUN")
        assert new["reconstructed_integration"] == ("PASS" if new is target else "NOT_RUN")
        assert {k: v for k, v in new.items() if k not in ic.ANCHOR_COLUMNS} == \
            {k: v for k, v in old.items() if k not in ic.ANCHOR_COLUMNS}
    ic.apply_anchors(rows, {"live9c": {"fresh_live": "BLOCKED", "apply_to": "all"}})
    assert {r["fresh_live"] for r in rows} == {"BLOCKED"}
    for bad in ({"nope": {}}, {"live9c": {"component": "PASS"}}, {"live9c": {"fresh_live": "great"}}):
        with pytest.raises(ValueError):
            ic.apply_anchors(rows, bad)
    ic.write(tmp_path, rows, ic.summarize(rows, [], "PASS", {}))
    mapping = tmp_path / "a.json"
    mapping.write_text(json.dumps({"live9c": {"recorded_full_flow": "PASS"}}))
    ic.main(["--apply-anchors", "--out", str(tmp_path), "--anchors", str(mapping)])
    assert "PASS" in ic.load(tmp_path / ic.SUMMARY_NAME)["evidence"]["recorded_full_flow"]


def test_capture_indexing_is_deterministic_and_drops_fingerprints(tmp_path):
    folder = tmp_path / "cap1"
    folder.mkdir()
    error = {"detail": "d", "error": {"code": "ACADEMIC_VERIFICATION_INCOMPLETE", "message": "Review stopped."}}
    (folder / "metrics.json").write_text(json.dumps(dict(name="cap1", kind="mini", commit="abcdef1", status=503,
                                                         seconds=3.5, error=error, verified=False)))
    (folder / "calls.jsonl").write_text(json.dumps(dict(key="FINGERPRINT", q=["QUOTAID"], stage="review", s=429,
                                                        kind="rate_limit", sec=0.2)) + "\n")
    check = dict(stage="technical-check", sec=1.0, payload=json.dumps({"statements": [
        {"id": "1.0", "text": "Water boils at ten degrees."}, {"id": "1.1", "text": "Ice is cold."}]}),
        out={"results": [{"id": "1.0", "correct": False, "reason": "Wrong boiling point."},
                         {"id": "1.1", "correct": True}]})
    (folder / "logical.jsonl").write_text("\n".join(json.dumps(x) for x in (check, check, dict(stage="planning", err="AI_RATE_LIMIT"))))

    def run():
        b = ic.Builder.__new__(ic.Builder)
        b.ix, b.ex, b.revs, b.times = ic.Index(), ic.Extractor(), {}, {}
        b.capture(folder)
        return b.ix.rows

    rows = run()
    assert rows == run()
    assert rows[0]["outcome"] == "failed"
    found = [r for r in rows if r["family"] == "capture_findings"]
    assert len(found) == 2 and found[1]["duplicate_of"] == found[0]["occurrence_id"]
    assert sum(r["kind"] == "control" for r in rows) == 2
    dump = json.dumps(rows)
    assert not any(s in dump for s in ("FINGERPRINT", "QUOTAID", "boiling", "Review stopped"))


# ------------------------------------------------------------------ per-occurrence replay

REPLAY = ic.load(ic.ACCEL / ic.REPLAY_NAME)


def reopened(rows):
    return [dict(r, component="NOT_RUN", component_check="") for r in copy.deepcopy(rows)]


def test_every_replayable_occurrence_has_a_result():
    assert not [r["occurrence_id"] for r in ROWS if ro.is_open(r)]
    assert SUMMARY["open_replay"]["still_open"] == 0
    assert REPLAY["outcomes"] == ro.OUTCOMES
    for oid, got in REPLAY["results"].items():
        r = BY_ID[oid]
        if "missing" in got:
            assert not r["replayable"] and set(got["missing"]) <= set(r["missing_context"])
        else:
            assert got["outcome"] in ro.OUTCOMES and " " not in got["check"]
            assert (r["component"], r["component_check"]) == (got["outcome"], "replay:" + got["check"])
    covered = {BY_ID[oid]["family"] for oid in REPLAY["results"]}
    assert {"invalid_responses", "run_audits", "pre_v15", "live_metrics", "checkpoints", "sparse_pages",
            "attempts", "responses"} <= covered
    if {"live9d", "live9e"} <= set(SUMMARY["captures"]):
        assert {"capture_logical", "capture_run", "capture_checks"} <= covered
        assert any(BY_ID[oid]["kind"] == "finding" for oid in REPLAY["results"])
    assert "FAIL" not in {got.get("outcome") for got in REPLAY["results"].values()}


def test_stage_replay_is_not_presented_as_full_flow():
    assert set(REPLAY["stages"]) == set(SUMMARY["captures"])
    for stage in REPLAY["stages"].values():
        assert stage["full_flow"] is False and 0 < stage["replayed"] <= stage["calls"]
        assert sum(stage["outcomes"].values()) == stage["replayed"]
        assert stage["chained"][0]["match"] == "strict"


def test_archived_replay_results_reproduce():
    rows = [BY_ID[oid] for oid in REPLAY["results"]]
    sample = [r for r in rows if r["family"] in ("invalid_responses", "run_audits", "pre_v15", "live_metrics")]
    sample += [next(r for r in rows if r["family"] == f) for f in ("checkpoints", "responses")]
    with ro.offline():
        again, _ = ro.replay(reopened(sample))
    assert {k: ro.encode(v) for k, v in again.items()} == \
        {r["occurrence_id"]: REPLAY["results"][r["occurrence_id"]] for r in sample}


def test_replay_results_fill_only_open_rows():
    fixed = next(r for r in ROWS if r["layer"] == "fixture")
    a, b = reopened([r for r in ROWS if r["component_check"].startswith("replay:")][:2])
    rows = [copy.deepcopy(fixed), a, b]
    ic.apply_replay(rows, {"results": {
        fixed["occurrence_id"]: {"outcome": "FAIL", "check": "x"},
        a["occurrence_id"]: {"outcome": "REJECTED", "check": "y"},
        b["occurrence_id"]: {"missing": ["saved-plan"]}}})
    assert rows[0] == fixed
    assert (a["component"], a["component_check"]) == ("REJECTED", "replay:y")
    assert not b["replayable"] and b["replay_boundary"] == "none" and "saved-plan" in b["missing_context"]
    ic.apply_replay(rows, {"results": {a["occurrence_id"]: {"outcome": "ACCEPTED", "check": "y"}}})
    assert a["component"] == "ACCEPTED"


def test_replay_boundaries_tell_good_from_bad():
    from portal.pdf_engine import checkpoints
    with ro.offline():
        assert ro.replay_invalid('{"a": 1}')["outcome"] == "RECOVERED"
        assert ro.replay_invalid('{"a": ')["check"].endswith("malformed")
        assert ro.replay_invalid('{"a": 1, "a": 2}')["check"].endswith("ambiguous")
        assert ro.replay_invalid("[1]")["outcome"] == "REJECTED"
        state = {"input": "other", "outputs": {"plan": [checkpoints.digest(checkpoints.pack({"a": 1})), checkpoints.pack({"a": 1})]}}
        assert ro.replay_checkpoint(state)["outcome"] == "PASS"
        state["outputs"]["plan"][0] = "0" * 64
        assert ro.replay_checkpoint(state)["outcome"] == "FAIL"
        assert ro.guarded(ro.replay_checkpoint, {}).what == ["checkpoint-outputs"]
        assert ro.guarded(ro.replay_provenance, {"reportPlan": {}}).what == \
            ["saved-evidenceContract", "saved-generatedFor", "saved-draft"]
        assert ro.replay_sparse({"state": "unjustified", "fill": 40})["outcome"] == "FAIL"


def test_recorded_calls_reach_their_consumer_and_nothing_is_invented(tmp_path):
    from portal.pdf_engine import academic_plan as ap, independent_review as review
    (tmp_path / "metrics.json").write_text(json.dumps(dict(name="cap1", kind="mini", status=503, topic="Water", error="stopped")))
    payload = {"statements": [{"id": "1.0", "text": "Water boils at ten degrees."},
                              {"id": "1.1", "text": "Ice is cold."}]}
    calls = [
        dict(stage="technical-check", ins=review.TECHNICAL_PROMPT, payload=json.dumps(payload),
             out={"results": [{"id": "1.0", "correct": False, "reason": "Water boils near 100 degrees."},
                              {"id": "1.1", "correct": True}]}),
        dict(stage="source-screen", ins=ap.CREDIBILITY_PROMPT,
             payload=json.dumps({"topic": "Water", "sources": [], "stale": 1}), out={"results": []}),
        dict(stage="other", ins="UNKNOWN PROMPT", payload="{}", out={}),
    ]
    (tmp_path / "logical.jsonl").write_text("\n".join(json.dumps(c) for c in calls))
    with ro.offline():
        cap = ro.Capture(tmp_path)
        whole, items = ro.replay_call(cap, cap.calls[0])
        assert whole["outcome"] == "PARTIAL"
        assert [v["outcome"] for v in items.values()] == ["REJECTED", "ACCEPTED"]
        assert ro.replay_call(cap, cap.calls[1])[0]["outcome"] == "DIVERGED"
        assert ro.replay_call(cap, cap.calls[2])[0].what == ["consumer-for-prompt"]
        assert ro.guarded(ro.replay_run, cap).what == ["planning-calls"]
        tape = ro.Tape({"q": 1}, {"a": 1})

        async def twice():
            await tape("p", {"q": 1})
            await tape("p", {"q": 2})
        assert tape.drive(twice()) == (None, "unrecorded") and tape.gap("c")["outcome"] == "UNRESOLVED"
