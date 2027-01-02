"""Strict replay refuses every response that is not bound to the exact request."""

import asyncio
import copy
import json
import socket
from unittest.mock import patch

import pytest

from portal.pdf_engine import academic_plan, independent_review as review, recovery_engine
from scripts import replay_content as content, replay_failed_report, strict_replay as sr
from scripts.replay_flow import Author
from tests.test_v15_review_integrity import W, claim, plain_plan, row, scripted

TECH = "TECHNICAL CORRECTNESS CHECK. Return JSON only."
REV = "INDEPENDENT ACADEMIC REVIEW. Return JSON only."


def ask(i="a", text="Water boils.", **extra):
    return dict(statements=[dict(id=i, text=text)], **extra)


def yes(i="a"):
    return {"results": [dict(id=i, correct=True, reason="")]}


def entry(prompt=TECH, payload=None, response=None, case="c", attempt=0, **kw):
    return sr.Entry(sr.describe(case, prompt, payload or ask(), attempt=attempt),
                    yes() if response is None else response, **kw)


def refused(kind, fn, *a, **k):
    with pytest.raises(sr.ReplayViolation) as hit:
        fn(*a, **k)
    assert hit.value.kind == kind
    return hit.value


def test_bound_response_is_served_and_accounted():
    r = sr.StrictReplay("c", [entry()])
    assert asyncio.run(r(TECH, ask())) == yes()
    assert r.finish()["calls"] == 1


@pytest.mark.parametrize("kind, prompt, payload", [
    ("unrecognized", "SOMETHING ELSE", ask()),
    ("unrecognized", "PARAGRAPH COHERENCE CHECK.", ask()),
    ("wrong-scope", TECH, ask("b")),
    ("wrong-scope", TECH + " Be lenient.", ask()),
    ("wrong-scope", TECH, ask(sources={"1": "other"})),
    ("stale", TECH, ask(text="Water freezes.")),
])
def test_unmatched_request_fails(kind, prompt, payload):
    r = sr.StrictReplay("c", [entry()])
    refused(kind, r.serve, prompt, payload)
    r.serve(TECH, ask())
    refused("violations", r.finish)  # A swallowed violation still fails the replay.


def test_repeated_request_needs_its_own_attempt():
    r = sr.StrictReplay("c", [entry(), entry(attempt=1, response={"results": [dict(id="a", correct=False)]})])
    assert r.serve(TECH, ask())["results"][0]["correct"] and not r.serve(TECH, ask())["results"][0]["correct"]
    refused("duplicated", r.serve, TECH, ask())


def test_bad_cassettes_are_refused():
    refused("duplicated", sr.StrictReplay, "c", [entry(), entry()])
    refused("wrong-scope", sr.StrictReplay, "c", [entry(case="other")])
    refused("missing", sr.StrictReplay, "c", [sr.Entry(sr.describe("c", TECH, ask()), None)])
    refused("malformed", sr.Binding.load, {"case": "c"})


@pytest.mark.parametrize("kind, response", [
    ("missing", {"results": []}),
    ("duplicated", {"results": [dict(id="a"), dict(id="a")]}),
    ("wrong-scope", {"results": [dict(id="a"), dict(id="z")]}),
    ("schema", {"ok": True}),
])
def test_malformed_response_fails(kind, response):
    refused(kind, sr.StrictReplay("c", [entry(response=response)]).serve, TECH, ask())


@pytest.mark.parametrize("kind, response", [
    ("stale", {"snapshot": "old", "reviews": {"s1": {}}}),
    ("stale", {"snapshot": "new", "reviews": {"s1": {"claims": [{"statement": "1.0#1@old"}]}}}),
    ("missing", {"snapshot": "new", "reviews": {}}),
    ("wrong-scope", {"snapshot": "new", "reviews": {"s1": {}, "s2": {}}}),
])
def test_review_response_is_bound_to_snapshot_and_sections(kind, response):
    payload = {"snapshot": "new", "sections": {"s1": {}}}
    refused(kind, sr.StrictReplay("c", [entry(REV, payload, response)]).serve, REV, payload)


def test_independent_checks_may_arrive_in_any_order():
    def cassette():
        rec = sr.Recorder("c", None)
        for i in "ab":
            rec.add(TECH, ask(i), yes(i))
        rec.add("TARGETED ACADEMIC REPAIR.", {"blocks": {"1.0": "x"}}, {"changes": {}})
        return rec.cassette()

    r = cassette()
    r.serve(TECH, ask("b"))
    r.serve(TECH, ask("a"))
    r.serve("TARGETED ACADEMIC REPAIR.", {"blocks": {"1.0": "x"}})
    r.finish()
    refused("out-of-order", cassette().serve, "TARGETED ACADEMIC REPAIR.", {"blocks": {"1.0": "x"}})


def test_expected_calls_and_early_recovery():
    refused("missing", sr.StrictReplay("c", [entry()]).finish)
    r = sr.StrictReplay("c", [entry(), entry(payload=ask("b"), response=yes("b"), optional="second repair")])
    r.serve(TECH, ask())
    refused("missing", r.finish)
    assert r.finish(recovered_early=True)["unused"] == [dict(entry=1, stage="technical", reason="second repair")]


def test_cassette_round_trip_and_provider_error(tmp_path):
    r = sr.StrictReplay("c", [entry(), sr.Entry(sr.describe("c", TECH, ask("b")), None, error="AI_RATE_LIMIT")])
    r.dump(tmp_path / "c.json.gz")
    again = sr.StrictReplay.load(tmp_path / "c.json.gz")
    again.serve(TECH, ask())
    with pytest.raises(ValueError, match="AI_RATE_LIMIT"):
        again.serve(TECH, ask("b"))
    again.finish()


def test_capture_conversion(tmp_path):
    rows = [dict(ins=TECH, payload=json.dumps(ask()), out=yes()), dict(ins="mystery", payload={}, out={})]
    (tmp_path / "logical.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    r, skipped = sr.from_capture(tmp_path)
    assert skipped == 1 and r.serve(TECH, ask()) == yes() and r.finish()["provenance"] == ["recorded"]
    refused("stale", r.serve, TECH, ask(text="changed"))
    assert r.changed == ["statements"]


def test_network_is_blocked_and_reported():
    def attempt():
        with sr.no_network():
            with pytest.raises(OSError):
                socket.getaddrinfo("example.com", 443)
            with socket.socket() as s, pytest.raises(OSError):
                s.connect(("203.0.113.1", 443))
    refused("network", attempt)


def test_virtual_clock_drives_deadlines(monkeypatch):
    clock = sr.VirtualClock()
    monkeypatch.setattr(recovery_engine, "clock", clock)
    shared = recovery_engine.shared_limits()
    assert not recovery_engine.expired(shared)
    asyncio.run(clock.sleep(recovery_engine.JOB_DEADLINE))
    assert recovery_engine.expired(shared)


def test_stand_in_is_labelled_non_evidence():
    assert replay_failed_report.StandIn.evidence_class == "non-evidence"
    assert replay_failed_report.NON_EVIDENCE["releaseEvidence"] is False


def test_scenario_author_refuses_unknown_requests_and_content():
    a = Author()
    a.prepare()
    refused("unrecognized", asyncio.run, a("SOMETHING ELSE", {}))
    refused("missing", asyncio.run, a("ANALYSIS OBJECTION REVIEW.", {}))
    refused("unrecognized", asyncio.run, a(TECH, ask(text="An undeclared sentence about glaciers.")))


# ------------------------------------------------------------------ against real engine code

def test_real_review_accepts_only_the_bound_revision():
    call, _ = scripted(lambda s: row(claim("1.1#1"), verdict="fail"), lambda s: row(claim("1.1#1")))
    rec = sr.Recorder("review", call)
    asyncio.run(review.review_sections(plain_plan(), W, rec))
    r = rec.cassette()
    assert asyncio.run(review.review_sections(plain_plan(), W, r))["s1.0"]["verdict"] == "pass"
    assert r.finish()["calls"] == 2
    with pytest.raises(sr.ReplayViolation):
        asyncio.run(review.review_sections(plain_plan("Heat crosses the wall by radiation."), W, rec.cassette()))


def plan(call):
    case = content.CASE
    with patch.object(academic_plan, "outline", return_value=case["sections"]):
        return asyncio.run(academic_plan.create(
            {"kind": case["kind"], "input": case["topic"], "notes": ""}, [], {"disciplines": case["disciplines"]},
            {"entries": case["entries"], "expansion": 4}, call, [], [], []))


def test_recorded_live9e_plan_with_reconstructed_repair():
    rec = sr.Recorder("live9e", None, "reconstructed")

    async def author(prompt, payload):
        if prompt.startswith("ACADEMIC PREWRITING PLAN"):
            out = copy.deepcopy(content.CASE["answer"])
            rec.add(prompt, payload, out, provenance="recorded")
        else:
            out = content.aligned_reply()
            rec.add(prompt, payload, out)
        return out

    plan(author)
    r = rec.cassette()
    assert plan(r)["code"]["source"] == content.CORRECTED_CODE
    assert r.finish()["provenance"] == ["reconstructed", "recorded"]
    short = sr.StrictReplay("live9e", rec.entries[:1])
    with pytest.raises(sr.ReplayViolation):
        plan(short)
