"""Fewer redundant review and repair calls, with every gate and outage signal intact."""

import asyncio
import copy
from unittest.mock import AsyncMock, patch

import pytest

from portal.pdf_engine import (
    academic_plan, entailment, independent_review as review, paragraph_repair as pr, planner, review_speed,
)
from scripts import bench_critical_path as bench
from tests.test_v15_density_retry import plan as density_plan
from tests.test_v15_grounded_repair import job
from tests.test_v15_meaning_recovery import GOOD, ON, engine
from tests.test_v15_paragraph_repair import COPIED, D, REWORDED, plan_for, sources

Incomplete = academic_plan.RecoverableAcademicError


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("SRIT_MAX_PROVIDER_CALLS", "SRIT_MAX_PROVIDER_TOKENS", "SRIT_REVIEW_CONCURRENCY",
                 "SRIT_REQUIRE_CAPABLE_MODELS", "SRIT_MODEL_TIERS"):
        monkeypatch.delenv(name, raising=False)


class Transport:
    def __init__(self, model):
        self.model, self.seen = model, []

    async def __call__(self, prompt, payload):
        self.seen.append((bench.stage(prompt), copy.deepcopy(payload)))
        await asyncio.sleep(0)
        return self.model(prompt, payload)

    def of(self, name):
        return [p for n, p in self.seen if n == name]

    def reviewed(self):
        return [sid for p in self.of("review") for sid in p["sections"]]


@pytest.fixture
def report(monkeypatch):
    monkeypatch.setattr(review, "deterministic", lambda *a, **k: [])
    monkeypatch.setattr(review, "validate_content", lambda p, d: p)
    plan, d = bench.fixture(13)
    keys = [k for k in review._prose(plan) if not k.startswith(("0.", "5."))]
    return plan, d, keys


def enforce(plan, d, call, **kw):
    return asyncio.run(review.enforce(plan, d, call, grounded=True, **kw))


def batch(call, n=4, saved=None):
    data = {f"{i}.1": f"Statement {i} about a mechanism." for i in range(n)}
    return asyncio.run(review._batched_verdicts("P", data, call, lambda k: "t:" + k, saved, batch=(8, 9000)))


# ------------------------------------------------------------------ outages

@pytest.mark.parametrize("code", ["AI_RATE_LIMIT", "AI_UNAVAILABLE", "AI_BUDGET_EXCEEDED", ""])
def test_outage_stops_a_batch_and_marks_the_same_exception_type(code):
    call = AsyncMock(side_effect=bench.outage(code))
    with pytest.raises(Incomplete, match="technical correctness check is incomplete") as caught:
        batch(call)
    assert call.await_count == 1
    assert caught.value.provider_failure is True and caught.value.provider_code == code


@pytest.mark.parametrize("error", [ValueError("garbled"), bench.outage("AI_INVALID_SCHEMA")])
def test_unusable_answer_is_retried_and_stays_an_academic_failure(error):
    call = AsyncMock(side_effect=error)
    with pytest.raises(Incomplete) as caught:
        batch(call)
    assert call.await_count == 2 and not getattr(caught.value, "provider_failure", False)


def test_verdicts_before_an_outage_survive_it():
    replies = [{"results": [dict(id="0.1", correct=True)]}, bench.outage()]
    with job() as saved:
        with pytest.raises(Incomplete):
            batch(AsyncMock(side_effect=replies), 2, saved)
        assert saved.get("t:0.1")["correct"] is True and saved.get("t:1.1") is None


def test_outage_outranks_an_earlier_academic_failure():
    async def fail(exc):
        await asyncio.sleep(0)
        raise exc
    with pytest.raises(ValueError, match="quota"):
        asyncio.run(review_speed.together([lambda: fail(ValueError("content")), lambda: fail(bench.outage())], 2))


@pytest.mark.parametrize("limit", ["1", "3"])
@pytest.mark.parametrize("where", ["rewrite", "fidelity", "repair", "review", "technical", "substance"])
def test_quota_during_repair_spends_no_correction_attempt(report, monkeypatch, limit, where):
    monkeypatch.setenv("SRIT_REVIEW_CONCURRENCY", limit)
    plan, d, keys = report
    mode = "empty" if where == "repair" else "fix"
    model = bench.Model(plan, keys[:2], mode=mode,
                        down=lambda name, m: name == where and (m.repaired or where in ("rewrite", "repair")))
    transport = Transport(model)
    with job() as saved:
        with pytest.raises(ValueError) as caught:
            enforce(plan, d, transport)
        assert review_speed.outage(caught.value) and caught.value.provider_code == "AI_RATE_LIMIT"
        assert len(transport.of("repair")) <= 1 and len(transport.of("rewrite")) <= 3
        draft = saved.get(review.PENDING_REVIEW)
        if draft:
            assert draft["interrupted"] and not any(h.get("withdrawnStatements") for h in draft["history"])
        model.down, model.mode = None, "fix"
        again = Transport(model)
        _, result = enforce(review.review_input(plan, saved), d, again)
        assert result["status"] == "passed"
        if where in ("rewrite", "fidelity", "repair"):
            assert again.of("rewrite")
        else:
            assert draft["interrupted"] and draft["failedRuns"] == 0
        assert not any(h.get("withdrawnStatements") for h in result["history"])


@pytest.mark.parametrize("cut, withdrawn", [(True, False), (False, True)])
def test_only_a_failed_run_sends_the_next_one_to_withdrawal(report, cut, withdrawn):
    plan, d, keys = report
    with job() as saved:
        saved.put(review.PENDING_REVIEW, dict(plan=plan, findings=[], history=[dict(attempt=0, findings=[])],
                                              failedRuns=0, interrupted=cut))
        model = bench.Model(plan, keys[:1], mode="empty")
        model.fresh = lambda k, turn: model.prose[k]
        try:
            _, result = enforce(plan, d, Transport(model))
            history = result["history"]
        except Incomplete:
            history = saved.get(review.PENDING_REVIEW)["history"]
    assert bool(history[0].get("withdrawnStatements")) is withdrawn


def test_a_real_failed_run_still_counts_after_an_outage(report):
    plan, d, keys = report
    with job() as saved:
        saved.put(review.PENDING_REVIEW, dict(plan=plan, findings=[], history=[dict(attempt=0, findings=[])],
                                              failedRuns=0))
        model = bench.Model(plan, keys[:1], down=lambda name, m: name == "rewrite")
        with pytest.raises(ValueError):
            enforce(plan, d, Transport(model))
        assert saved.get(review.PENDING_REVIEW)["failedRuns"] == 1


def test_quota_on_the_final_attempt_does_not_withdraw_text(report, monkeypatch):
    plan, d, keys = report
    monkeypatch.setattr(review, "_leaves_gap", lambda *a: True)  # The final attempt must ask for a repair.
    model = bench.Model(plan, keys[:1], mode="empty", down=lambda name, m: name == "repair")
    with job(), pytest.raises(ValueError, match="quota"):
        enforce(plan, d, Transport(model), max_repairs=1)


def test_invalid_final_repair_still_falls_back_to_withdrawal(report, monkeypatch):
    plan, d, keys = report
    monkeypatch.setattr(review, "_leaves_gap", lambda *a: True)
    model = bench.Model(plan, keys[:1], mode="empty")

    def respond(prompt, payload):
        if bench.stage(prompt) == "repair":
            raise ValueError("garbled")
        return model(prompt, payload)
    with job():
        _, result = enforce(plan, d, Transport(respond), max_repairs=1)
    assert result["history"][0]["withdrawnStatements"]


def test_chunked_repair_does_not_hide_an_outage():
    payload = dict(blocks={f"{i}.1": "t" for i in range(8)}, findings=[], mustRemove={}, affectedSections={})

    async def call(prompt, body):
        if "4.1" in body["blocks"]:
            raise bench.outage()
        return {"changes": {k: "fixed" for k in body["blocks"]}}
    with pytest.raises(ValueError, match="quota"):
        asyncio.run(review._chunked_repair(call, payload))


def test_quota_while_fitting_keeps_the_corrected_draft(report):
    plan, d, keys = report
    model = bench.Model(plan, keys[:1])

    async def sparse(candidate):
        raise review.SparseLayout("Page 9: sparse body", {9: (0.5, 0.6)})

    def respond(prompt, payload):
        if prompt.startswith(review.BALANCE_PROMPT[:30]):
            raise bench.outage()
        return model(prompt, payload)
    with job() as saved:
        with pytest.raises(ValueError, match="quota"):
            enforce(plan, d, Transport(respond), rerender=sparse)
        draft = saved.get(review.PENDING_REVIEW)
        assert draft["layoutPending"] and draft["interrupted"]
        assert review._prose(draft["plan"])[keys[0]] != review._prose(plan)[keys[0]]


@pytest.mark.parametrize("message", ["Content on page 2 is too long. Shorten it and regenerate.",
                                     "Page 2: sparse or imbalanced body"])
def test_length_repair_reports_an_outage_but_tolerates_bad_output(message):
    with patch.object(planner, "provider_call", AsyncMock(side_effect=bench.outage())):
        with pytest.raises(ValueError, match="quota"):
            asyncio.run(planner.repair_length_async("caseStudy", density_plan(), message))
    with patch.object(planner, "provider_call", AsyncMock(side_effect=ValueError("garbled"))):
        assert asyncio.run(planner.repair_length_async("caseStudy", density_plan(), message)) is False


def test_density_repair_skips_its_corrective_round_during_an_outage():
    for error, expected in ((bench.outage(), 1), (ValueError("garbled"), 2)):
        call = AsyncMock(side_effect=error)
        with patch.object(planner, "provider_call", call):
            assert not asyncio.run(planner.repair_density_async("caseStudy", density_plan(), [2], 9))
        assert call.await_count == expected


def test_arithmetic_repair_reports_an_outage():
    plan = {"title": "Slopes", "body": [("Method", "", [("p", "Computed rise: 0.500 × 1000 × tan(12°) = 106.284 m [1].")])]}
    with patch.object(planner, "provider_call", AsyncMock(side_effect=bench.outage())):
        with pytest.raises(ValueError, match="quota"):
            asyncio.run(planner.repair_arithmetic_async("caseStudy", plan))


# ------------------------------------------------------------------ duplicates and reuse

def test_duplicate_review_costs_nothing_and_a_changed_draft_is_reviewed(report):
    plan, d, keys = report
    with job():
        first = Transport(bench.Model(plan, ()))
        _, one = enforce(plan, d, first)
        second = Transport(bench.Model(plan, ()))
        _, two = enforce(plan, d, second)
        assert first.seen and not second.seen and one["sections"] == two["sections"]
        changed = copy.deepcopy(plan)
        changed["body"][0][2][1][1] += " " + bench.sentence(4000)
        third = Transport(bench.Model(changed, ()))
        enforce(changed, d, third)
        assert [s["id"] for p in third.of("technical") for s in p["statements"]] == [keys[0]]
        assert third.of("review")


def test_concurrent_identical_substance_reviews_share_one_call():
    calls = []

    async def call(prompt, payload):
        calls.append(payload)
        await asyncio.sleep(0.01)
        return {"defects": []}

    async def run():
        with review_speed.scope(call):
            await asyncio.gather(*(pr.substance_findings(plan_for(GOOD, **ON), D, call, set(), None) for _ in range(3)))
    asyncio.run(run())
    assert len(calls) == 1


def test_both_independent_absolute_passes_survive_inside_a_review_run():
    text = "A write-back cache never loses data on power failure, although dirty lines may be lost."
    owner = {"1.1": next(iter(review.sections(plan_for(GOOD), "caseStudy").values()))}
    call = AsyncMock(return_value={"results": [dict(id="1.1#0", correct=True)]})

    async def run():
        with entailment.scope(ON), review_speed.scope(call) as limited:
            await review.absolute_claim_findings(plan_for(GOOD), D, limited, {"1.1": text}, owner, None)
    asyncio.run(run())
    assert call.await_count == review.ABSOLUTE_PASSES == 2


def test_substance_review_reuses_a_complete_answer_for_the_same_report():
    defect = dict(block="1.1", kind="empty", evidence="", reason="The paragraph says nothing specific.")
    call = AsyncMock(return_value={"defects": [defect]})
    plan = plan_for(GOOD, **ON)
    with job():
        asyncio.run(pr.substance_findings(plan, D, call, set(), None))
        assert [f["block"] for f in asyncio.run(pr.substance_findings(plan, D, call, set(), None, {"1.1"}))] == ["1.1"]
        assert not asyncio.run(pr.substance_findings(plan, D, call, set(), None, {"2.1"}))
        assert call.await_count == 1
        asyncio.run(pr.substance_findings(plan_for(REWORDED, **ON), D, call, set(), None, {"1.1"}))
        assert call.await_count == 2


def test_capped_substance_review_is_not_reused_for_a_subset():
    rows = [dict(block="2.1", kind="empty", evidence="", reason=f"Empty {i}.") for i in range(8)]
    call = AsyncMock(return_value={"defects": rows})
    plan = plan_for(GOOD, **ON)
    with job():
        asyncio.run(pr.substance_findings(plan, D, call, set(), None))
        asyncio.run(pr.substance_findings(plan, D, call, set(), None, {"1.1"}))
    assert call.await_count == 2


def test_substance_review_skips_blocks_that_cannot_carry_a_defect():
    call = AsyncMock(return_value={"defects": []})
    plan = plan_for(GOOD, **ON)
    plan["body"][0][2].append(["table", [["A", "B"], ["c", "d"]]])
    assert asyncio.run(pr.substance_findings(plan, D, call, {"1.1"}, None, {"1.1", "1.2"})) == []
    assert call.await_count == 0
    asyncio.run(pr.substance_findings(plan, D, call, {"1.1"}, None, {"1.2", "2.1"}))
    assert call.await_count == 1


def interrupted(plan, d, keys, saved):
    model = bench.Model(plan, keys[:1], down=lambda name, m: name == "review" and m.repaired)
    with pytest.raises(ValueError):
        enforce(plan, d, Transport(model))
    model.down = None
    return model, review.review_input(plan, saved)


def test_resume_reviews_only_changed_sections_and_their_dependencies(report):
    plan, d, keys = report
    with job() as saved:
        model, draft = interrupted(plan, d, keys, saved)
        again = Transport(model)
        _, result = enforce(draft, d, again)
    assert set(again.reviewed()) == {"s0.0", "s1.0", "s5.0"}
    assert result["reviewedSections"] == result["totalSections"] == len(review.sections(plan, "mini"))


@pytest.mark.parametrize("tamper", ["notes", "criteria", "failing", "summary", "missing"])
def test_resume_reviews_everything_when_carried_reviews_do_not_hold(report, monkeypatch, tamper):
    plan, d, keys = report
    with job() as saved:
        model, draft = interrupted(plan, d, keys, saved)
        record = saved.get(review.CARRIED_REVIEWS)
        sid = sorted(record["reviews"])[0]
        if tamper == "notes":
            d = dict(d, notes="New notes.")
        elif tamper == "criteria":
            monkeypatch.setattr(review, "REVIEW_PROMPT", review.REVIEW_PROMPT + "\nStricter.")
        elif tamper == "failing":
            record["reviews"][sid]["verdict"] = "fail"
        elif tamper == "summary":
            record["recheck"].remove("s5.0")
            record["reviews"]["s5.0"] = record["reviews"][sid]
        else:
            del record["reviews"][sid]
        saved.put(review.CARRIED_REVIEWS, record)
        again = Transport(model)
        enforce(draft, d, again)
    assert set(again.reviewed()) == set(review.sections(plan, "mini"))


# ------------------------------------------------------------------ batching

def test_repair_chunks_share_their_judgments(report):
    plan, d, keys = report
    flagged = keys[:13]
    transport = Transport(bench.Model(plan, flagged, slow=flagged[::6]))
    with job():
        _, result = enforce(plan, d, transport)
    assert result["status"] == "passed"
    rewrites = [len(p["paragraphs"]) for p in transport.of("rewrite")]
    assert sum(rewrites[:3]) == 13 and max(rewrites) <= 6 and rewrites[3:] == [3]
    assert [len(p["claims"]) for p in transport.of("entailment")[1:]] == [13, 3]
    assert sum(len(p["statements"]) for p in transport.of("fidelity")) == 16
    assert max(len(p["statements"]) for p in transport.of("fidelity")) <= 6


def test_one_bad_chunk_does_not_discard_the_others(report):
    plan, d, keys = report
    model = bench.Model(plan, keys[:12])

    def respond(prompt, payload):
        if bench.stage(prompt) == "rewrite" and keys[0] in payload["paragraphs"]:
            raise ValueError("garbled")
        return model(prompt, payload)
    contract, src, _ = review.source_evidence(plan, d)
    inv = review.sections(plan, "mini")
    owner = {k: s for s in inv.values() for k in s["blocks"]}
    targets = {k: [review._finding(owner[k], k, "technical error", "major", "Wrong.", model.bad[k])] for k in keys[:12]}
    with entailment.scope(contract):
        out = asyncio.run(pr.rewrite(plan, d, Transport(respond), targets, src, None, set(), [], inv))
    assert set(out) == set(keys[6:12])


# ------------------------------------------------------------------ unchanged candidates

def rewrite(call, text=COPIED, category="missing analysis"):
    plan = plan_for(text, **ON)
    inv = review.sections(plan, "caseStudy")
    finding = review._finding(inv["s1.0"], "1.1", category, "major", "The mechanism is missing.", text)
    with entailment.scope(ON):
        return asyncio.run(pr.rewrite(plan, D, call, {"1.1": [finding]}, sources(), None, set(), [], inv))


def counting(inner):
    seen = []

    async def call(prompt, payload):
        seen.append(prompt)
        return await inner(prompt, payload)
    return call, seen


def test_unchanged_paragraph_is_not_sent_for_judgment():
    call, seen = counting(engine(lambda row: row["paragraph"]))
    assert rewrite(call, GOOD) == {}
    assert pr.MEANING_REWRITE_PROMPT in seen and pr.FIDELITY_PROMPT not in seen


def test_changed_paragraph_is_judged_and_installed():
    call, seen = counting(engine(lambda row: GOOD))
    assert rewrite(call) == {"1.1": GOOD}
    assert seen.count(pr.FIDELITY_PROMPT) == 1


def test_repeated_rejected_candidate_is_judged_once_and_never_installed():
    bad = REWORDED + " Sheltered ground therefore guarantees a full harvest every year."
    inner = engine(lambda row: bad)

    async def conflicting(prompt, payload):
        if prompt == pr.FIDELITY_PROMPT:  # An inconsistent answer is not cached between runs.
            return {"results": [dict(id="1.1", correct=True), dict(id="1.1", correct=False, reason="It distorts.")]}
        return await inner(prompt, payload)
    call, seen = counting(conflicting)
    assert rewrite(call) == {}
    assert seen.count(pr.MEANING_REWRITE_PROMPT) == 3 and seen.count(pr.FIDELITY_PROMPT) == 1


def test_a_draft_that_returns_to_failed_text_is_not_reviewed_again(report, monkeypatch):
    plan, d, keys = report
    key = keys[0]
    model = bench.Model(plan, [key], mode="unchanged")
    original, other = review._prose(plan)[key], model.fresh(key, 1)

    async def cycle(working, *a, **k):  # original -> other -> original -> other
        return {key: other if review._prose(working)[key] == original else original}
    monkeypatch.setattr(pr, "rewrite", cycle)
    transport = Transport(model)
    with job() as saved:
        with pytest.raises(Incomplete, match="did not pass"):
            enforce(plan, d, transport, max_repairs=3)
        history = saved.get(review.PENDING_REVIEW)["history"]
    assert "already failed review" in history[1]["repairError"]
    assert len(transport.of("review")) == 2  # The first review and the one changed draft.


def test_repeated_rejected_addition_is_judged_once(monkeypatch):
    judged = []

    async def judge(texts, *a, **k):
        judged.extend(texts)
    monkeypatch.setattr(entailment, "judge", judge)
    call = AsyncMock(return_value={"additions": {"1.1": "too short"}})
    with entailment.scope(ON):
        plan = plan_for(GOOD, **ON)
        out = asyncio.run(review.balance_pages(plan, D, call, {1: 30}, sources(), None))
    assert review.content_digest(out) == review.content_digest(plan) and call.await_count == 2 and judged == ["too short"]


def test_benchmark_clock_counts_shared_rounds():
    clock = bench.Clock(lambda p, pl: {})

    async def work():
        await asyncio.gather(clock.call("a", {}), clock.call("b", {}))
        await clock.call("c", {})
    asyncio.run(clock.run(work()))
    assert clock.row()["calls"] == 3 and clock.row()["rounds"] == 2
