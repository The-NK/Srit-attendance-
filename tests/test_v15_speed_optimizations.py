"""Faster review scheduling keeps every verdict, check and fail-closed path."""

import asyncio
import copy

import pytest

from portal.pdf_engine import (
    academic_plan, entailment, independent_review as review, paragraph_repair as pr,
    research, review_speed,
)
from tests.test_v15_grounded_repair import job
from tests.test_v15_meaning_recovery import GOOD, ON, engine, judge, src
from tests.test_v15_paragraph_repair import D, REWORDED, plan_for, sources

WRONG = ("Along the outer estuary, seedlings on sheltered tidal mudflats survive monsoon storms less often "
         "than those exposed to open waves [1].")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("SRIT_MAX_PROVIDER_CALLS", "SRIT_MAX_PROVIDER_TOKENS", "SRIT_REVIEW_CONCURRENCY",
                 "SRIT_REQUIRE_CAPABLE_MODELS", "SRIT_MODEL_TIERS"):
        monkeypatch.delenv(name, raising=False)


def items(n):
    return {f"{i}.1": f"Statement {i} describes one distinct mechanism of the system." for i in range(n)}


def key(data):
    return lambda k: "test:" + data[k]


def ok(payload, **extra):
    return {"results": [dict(id=s["id"], correct=True, **extra) for s in payload["statements"]]}


def recorder(reply=ok):
    sent = []

    async def call(prompt, payload):
        sent.append([s["id"] for s in payload["statements"]])
        return reply(payload, len(sent)) if reply is not ok else ok(payload)
    return call, sent


def batch(data, call, saved=None, saved_key=None):
    return asyncio.run(review._batched_verdicts("P", data, call, saved_key or key(data), saved, batch=(8, 9000)))


# ------------------------------------------------------------------ batching

def test_identical_statements_are_judged_once_and_every_id_gets_the_verdict():
    data = {"1.1": "same", "2.1": "other", "3.1": "same"}
    call, sent = recorder(lambda p, n: {"results": [
        dict(id=s["id"], correct=s["text"] != "same", reason="wrong") for s in p["statements"]]})
    out = batch(data, call)
    assert sent == [["1.1", "2.1"]]
    assert set(out) == set(data) and out["3.1"] == out["1.1"] and out["3.1"]["correct"] is False
    assert out["3.1"] is not out["1.1"]


def test_identical_text_with_a_different_cache_identity_is_judged_separately():
    call, sent = recorder()
    with job() as saved:
        batch({"1.1": "same", "2.1": "same"}, call, saved, saved_key=lambda k: k)
    assert sent == [["1.1", "2.1"]]


def test_retry_asks_only_for_unresolved_ids_and_keeps_first_verdicts():
    def reply(p, n):
        if n == 1:
            return {"results": [dict(id="0.1", correct=False, reason="first"), dict(id="9.9", correct=True)]}
        return {"results": [dict(id=i, correct=True) for i in ("0.1", "1.1", "2.1")]}
    call, sent = recorder(reply)
    out = batch(items(3), call)
    assert sent == [["0.1", "1.1", "2.1"], ["1.1", "2.1"]]
    assert out["0.1"]["correct"] is False


def test_conflicting_verdicts_for_one_id_are_unresolved():
    call, sent = recorder(lambda p, n: {"results": [dict(id="0.1", correct=False), dict(id="0.1", correct=True)]})
    with pytest.raises(academic_plan.RecoverableAcademicError):
        batch(items(1), call)
    assert len(sent) == 2


def test_unresolved_remainder_is_split_into_smaller_requests():
    def reply(p, n):
        rows = ok(p)["results"]
        return {"results": rows[:2] if n == 1 else [] if n == 2 else rows}
    call, sent = recorder(reply)
    assert len(batch(items(6), call)) == 6
    assert sent[2:] == [["2.1", "3.1"], ["4.1", "5.1"]]


def test_partial_progress_survives_failure_and_resume_asks_only_the_rest():
    call, sent = recorder(lambda p, n: {"results": ok(p)["results"][:2] if n == 1 else []})
    with job() as saved:
        with pytest.raises(academic_plan.RecoverableAcademicError):
            batch(items(5), call, saved)
        assert len(sent) == 4
        again, resent = recorder()
        assert len(batch(items(5), again, saved)) == 5
    assert resent == [["2.1", "3.1", "4.1"]]


def test_provider_outage_gets_no_extra_split_requests():
    def reply(p, n):
        if n == 1:
            return {"results": ok(p)["results"][:1]}
        error = ValueError("quota")
        error.provider_failure = True
        raise error
    call, sent = recorder(reply)
    with pytest.raises(academic_plan.RecoverableAcademicError):
        batch(items(4), call)
    assert len(sent) == 2


def test_malformed_saved_verdict_is_judged_again():
    data = items(1)
    call, sent = recorder()
    with job() as saved:
        saved.put(key(data)("0.1"), {"reason": ""})
        assert batch(data, call, saved)["0.1"]["correct"] is True
    assert sent == [["0.1"]]


def test_one_checkpoint_write_per_batch_and_rollback_on_failure(monkeypatch):
    with job() as saved:
        writes = []
        original = saved.save
        monkeypatch.setattr(saved, "save", lambda: writes.append(1) or original())
        batch(items(6), recorder()[0], saved)
        assert len(writes) == 1

        def broken():
            raise OSError("disk")
        monkeypatch.setattr(saved, "save", broken)
        with pytest.raises(OSError):
            review_speed.save_many(saved, {"x": 1})
        assert saved.get("x") is None


# ------------------------------------------------------------------ reuse

def test_verdicts_are_reused_within_one_review_without_a_job():
    call, sent = recorder()

    async def run():
        with review_speed.scope(call):
            for _ in range(2):
                await review._batched_verdicts("P", items(2), call, key(items(2)), None)
    asyncio.run(run())
    assert len(sent) == 1


def test_reuse_key_binds_content_source_criterion_and_policy(monkeypatch):
    base = dict(content="c", source="s", criterion="k")
    first = review_speed.key("p", **base)
    assert first == review_speed.key("p", **base)
    for field in base:
        assert review_speed.key("p", **dict(base, **{field: "changed"})) != first
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")
    assert review_speed.key("p", **base) != first


def test_technical_verdicts_follow_topic_and_model_policy(monkeypatch):
    call, sent = recorder()
    plan = plan_for(GOOD, coherent=False)
    with job():
        asyncio.run(review.technical_findings(plan, D, call))
        asyncio.run(review.technical_findings(plan, D, call))
        assert len(sent) == 1
        asyncio.run(review.technical_findings(plan, dict(D, input="Another topic"), call))
        assert len(sent) == 2
        monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")
        asyncio.run(review.technical_findings(plan, D, call))
        assert len(sent) == 3


def test_saved_section_review_is_bound_to_student_notes():
    calls = []
    inner = engine(lambda row: row["paragraph"])

    async def call(prompt, payload):
        calls.append(prompt)
        return await inner(prompt, payload)
    with job():
        asyncio.run(review.review_sections(plan_for(GOOD), D, call))
        asyncio.run(review.review_sections(plan_for(GOOD), D, call))
        assert len(calls) == 1
        asyncio.run(review.review_sections(plan_for(GOOD), dict(D, notes="New notes."), call))
        assert len(calls) == 2


def test_entailment_verdict_is_not_reused_for_a_changed_passage_or_policy(monkeypatch):
    calls = []
    first = src("Raising interest rates reduced household borrowing across the surveyed provinces.")
    changed = src("Raising interest rates had no effect on household borrowing across the surveyed provinces.")
    claim = "Families in the studied regions took on fewer loans after credit became dearer [1]."

    def run(s):
        with entailment.scope(ON):
            asyncio.run(entailment.judge([claim], s, judge(calls=calls)))
    with job() as saved:
        run(first)
        run(first)
        assert len(calls) == 1
        run(changed)
        assert len(calls) == 2
        monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")
        run(changed)
        assert len(calls) == 3
        saved.put(entailment.BOUND, {})
        run(changed)
        assert len(calls) == 4


def test_concurrent_entailment_callers_share_one_request():
    calls = []
    inner = judge(calls=calls)

    async def call(prompt, payload):
        await asyncio.sleep(0.01)
        return await inner(prompt, payload)

    async def run():
        with entailment.scope(ON):
            await asyncio.gather(*(entailment.judge([REWORDED], sources(), call) for _ in range(3)))
            return entailment.verdict(REWORDED, sources()["1"])
    assert asyncio.run(run())["ok"]
    assert len(calls) == 1


def test_waiter_judges_for_itself_when_the_shared_request_fails():
    calls = []
    inner = judge()

    async def call(prompt, payload):
        calls.append(1)
        await asyncio.sleep(0.01)
        if len(calls) == 1:
            error = ValueError("down")
            error.provider_failure = True
            raise error
        return await inner(prompt, payload)

    async def run():
        with entailment.scope(ON):
            return await asyncio.gather(*(entailment.judge([REWORDED], sources(), call) for _ in range(2)),
                                        return_exceptions=True)
    first, second = asyncio.run(run())
    assert isinstance(first, ValueError) and second is None and len(calls) == 2


def test_conflicting_entailment_rows_fail_closed():
    async def call(prompt, payload):
        return {"results": [dict(id="c0", supported=v, evidence=[1]) for v in (False, True)]}
    with entailment.scope(ON), pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(entailment.judge([REWORDED], sources(), call))


def test_fidelity_verdict_is_reused_only_for_identical_inputs():
    call, sent = recorder(lambda p, n: {"results": [
        dict(id=s["id"], correct=False, reason="It distorts the source.") for s in p["statements"]]})
    requests = {"1.1": {"section": "Establishment", "problems": ["Copied."]}}

    def run(reqs=requests, s=None):
        return asyncio.run(pr._unfaithful(call, {"1.1": REWORDED}, reqs, s or sources(), "t"))
    with job():
        assert run() == run() == {"1.1": "It distorts the source."}
        assert len(sent) == 1
        run({"1.1": {"section": "Establishment", "problems": ["Vague."]}})
        assert len(sent) == 2
        changed = copy.deepcopy(sources())
        changed["1"]["passage"] += " Another sentence."
        run(s=changed)
        assert len(sent) == 3


def test_missing_fidelity_verdict_is_not_reused():
    call, sent = recorder(lambda p, n: {"results": []})
    requests = {"1.1": {"section": "Establishment", "problems": ["Copied."]}}
    with job():
        for _ in range(2):
            asyncio.run(pr._unfaithful(call, {"1.1": REWORDED}, requests, sources(), "t"))
    assert len(sent) == 2


# ------------------------------------------------------------------ concurrency

class Gauge:
    def __init__(self, inner):
        self.inner, self.now, self.peak, self.prompts = inner, 0, 0, []

    async def __call__(self, prompt, payload):
        self.prompts.append(prompt)
        self.now += 1
        self.peak = max(self.peak, self.now)
        try:
            await asyncio.sleep(0.005)
            return await self.inner(prompt, payload)
        finally:
            self.now -= 1


def test_concurrency_is_bounded_and_serial_under_a_budget(monkeypatch):
    assert review_speed.concurrency() == review_speed.DEFAULT_CONCURRENCY
    monkeypatch.setenv("SRIT_REVIEW_CONCURRENCY", "99")
    assert review_speed.concurrency() == review_speed.MAX_CONCURRENCY
    monkeypatch.setenv("SRIT_REVIEW_CONCURRENCY", "x")
    assert review_speed.concurrency() == review_speed.DEFAULT_CONCURRENCY
    monkeypatch.setenv("SRIT_MAX_PROVIDER_CALLS", "50")
    assert review_speed.concurrency() == 1


def test_together_keeps_order_stops_dispatch_and_never_cancels():
    started, finished = [], []

    async def work(i):
        started.append(i)
        await asyncio.sleep(0.01 if i else 0)
        if i == 0:
            raise ValueError("first")
        finished.append(i)
        return i
    with pytest.raises(ValueError, match="first"):
        asyncio.run(review_speed.together([lambda i=i: work(i) for i in range(5)], 2))
    assert started == [0, 1] and finished == [1]
    assert asyncio.run(review_speed.together([lambda i=i: work(i) for i in (3, 1, 2)], 2)) == [3, 1, 2]


def test_overlapped_review_matches_serial_review(monkeypatch):
    outcomes = []
    for limit in ("1", "3"):
        monkeypatch.setenv("SRIT_REVIEW_CONCURRENCY", limit)
        gauge = Gauge(engine(lambda row: GOOD, bad=["less often"]))
        with job():
            plan, result = asyncio.run(review.enforce(plan_for(WRONG, **ON), D, gauge, grounded=True))
        outcomes.append((plan["body"], result["status"], result["reviewedSections"], result["findings"],
                         sorted(gauge.prompts), gauge.peak))
    assert outcomes[0][:5] == outcomes[1][:5]
    assert outcomes[0][5] == 1 and 1 < outcomes[1][5] <= 3


@pytest.mark.parametrize("broken", [entailment.PROMPT, review.TECHNICAL_PROMPT, pr.COHERENCE_PROMPT,
                                    pr.SUBSTANCE_PROMPT, review.REVIEW_PROMPT])
def test_any_incomplete_overlapped_check_blocks_acceptance(broken):
    inner = engine(lambda row: GOOD)

    async def call(prompt, payload):
        return {} if prompt.startswith(broken) else await inner(prompt, payload)
    with job(), pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(review.enforce(plan_for(GOOD, **ON), D, call, grounded=True))


def test_both_absolute_passes_still_run_when_overlapped():
    text = "A write-back cache never loses data on power failure, although dirty lines may be lost."
    owner = {"1.1": next(iter(review.sections(plan_for(GOOD), "caseStudy").values()))}
    call, sent = recorder(lambda p, n: {"results": [dict(id="1.1#0", correct=n == 1, reason="Contradiction.")]})

    async def run():
        with entailment.scope(ON):
            return await review.absolute_claim_findings(plan_for(GOOD), D, call, {"1.1": text}, owner, None)
    assert len(asyncio.run(run())) == 1 and len(sent) == review.ABSOLUTE_PASSES


def test_chunked_repair_overlaps_and_keeps_chunk_ownership():
    keys = [f"{i}.1" for i in range(12)]
    payload = dict(blocks=dict.fromkeys(keys, "t"), findings=[], mustRemove={}, affectedSections={})

    async def inner(prompt, body):
        if "4.1" in body["blocks"]:
            raise ValueError("bad chunk")
        return {"changes": dict({k: "fixed" for k in body["blocks"]}, **{"4.1": "foreign"})}
    gauge = Gauge(inner)
    out = asyncio.run(review._chunked_repair(gauge, payload))["changes"]
    assert list(out) == keys[:4] + keys[8:] and gauge.peak > 1


def test_short_abstracts_are_fetched_once_each_with_bounded_overlap(monkeypatch):
    seen = []

    async def inner(doi, topic):
        seen.append(doi)
        return ""
    gauge = Gauge(inner)
    monkeypatch.setattr(research, "hydrate_passage", gauge)
    pending = [(f"T{i}", f"10.1234/{i % 4}", f"u{i % 4}") for i in range(6)]
    assert asyncio.run(research._recover_short_abstracts("t", ["t"], pending, [])) == []
    assert sorted(seen) == [f"10.1234/{i}" for i in range(4)] and 1 < gauge.peak <= 3
