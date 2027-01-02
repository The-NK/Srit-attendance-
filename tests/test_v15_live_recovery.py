"""Defects observed in the live 9-page run at 4029cd0: stuck verdicts, repeated table repairs,
lost reviews after cleanup, impossible sensitivity cases and slow unproven models."""

import asyncio
import time

import httpx
import pytest

from portal import ai_provider as ai, gemini_router as gr, model_tiers
from portal.pdf_engine import analysis_chain, independent_review as review, paragraph_repair as pr
from portal.pdf_engine import review_integrity as ri
from scripts import bench_critical_path as bench
from tests.test_v15_critical_path import Transport, clean_env, enforce, report  # noqa: F401
from tests.test_v15_grounded_repair import job
from tests.test_v15_openrouter_free import err as or_err, up  # noqa: F401
from tests.test_v15_quota_routing import CAPABLE, GATEWAYS, KEYS, generated
from tests.test_v15_reliability_closure import draft, finding
from tests.test_v15_review_integrity import W, claim, plain_plan, row, scripted

MINOR = dict(block="1.2", severity="minor", category="mismatch", evidence="Roofs shed rain",
             message="The wording is broader than the source.")


def run(call):
    return asyncio.run(review.review_sections(plain_plan(), W, call))["s1.0"]


@pytest.mark.parametrize("findings", [[MINOR], []])
def test_contradictory_verdict_can_be_settled(findings):
    call, calls = scripted(lambda s: row(claim("1.1#1"), findings=findings, verdict="fail"), lambda s: row())
    out = run(call)
    assert out["verdict"] == "pass" and len(calls) == 2 and len(out["findings"]) == len(findings)
    asked = calls[1][1]["sections"]["s1.0"]["retry"]["conflictingVerdict"]
    assert asked["verdict"] == "fail" and len(asked["findings"]) == len(findings)
    assert "conflictingVerdict" in calls[1][0]


def test_insisting_on_failure_makes_the_defect_blocking():
    call, calls = scripted(lambda s: row(claim("1.1#1"), findings=[MINOR], verdict="fail"))
    out = run(call)
    assert out["verdict"] == "fail" and out["findings"][0]["severity"] == "major" and len(calls) == 2


def test_new_major_finding_on_retry_blocks():
    major = dict(MINOR, severity="major", message="The statement is wrong.")
    call, _ = scripted(lambda s: row(claim("1.1#1"), verdict="fail"), lambda s: row(findings=[major]))
    assert run(call)["verdict"] == "fail"


@pytest.mark.parametrize("again", [row(verdict="fail"), dict(row(), assessment=""), dict(row(), verdict=None)])
def test_unsettled_failure_stays_incomplete(again):
    call, calls = scripted(lambda s: row(claim("1.1#1"), verdict="fail"), lambda s: again)
    with pytest.raises(review.RecoverableAcademicError, match=ri.CONFLICT):
        run(call)
    assert len(calls) == 2


ROWS = [["Challenge", "Solution"], ["Pressure loss", "Widen the outlet cone"],
        ["Limited space", "Use a shorter body"], ["Reverse flow", "Avoid unstable shapes"]]
TABLE = dict(title="Mitigations", rows=ROWS)


def bad(proof="Pressure loss | Widen the outlet cone", category="unsupported claim", block="1.1"):
    return finding("The cited source passage does not establish this published claim.", block, category, proof=proof)


def test_rejected_table_row_is_withdrawn():
    trimmed, gone = review.withdraw_rows(TABLE, [bad()])
    assert trimmed["rows"] == [ROWS[0], *ROWS[2:]] and gone == ["Pressure loss | Widen the outlet cone"]


@pytest.mark.parametrize("rows", [
    [bad("Challenge | Solution")], [bad("Something else entirely")], [bad(category="missing analysis")],
    [bad(), bad("Limited space | Use a shorter body")],
])
def test_table_rows_stay_when_withdrawal_is_unsafe(rows):
    assert review.withdraw_rows(TABLE, rows) == (None, [])


def test_final_cleanup_withdraws_a_rejected_row():
    plan = draft()
    plan["body"][0][2].append(("table", [list(r) for r in ROWS], [0.5, 0.5], "Mitigations"))
    changed, gone = review.clear_removable_defects(plan, [bad()], {}, set())
    assert changed and gone and len(plan["body"][0][2][1][1]) == 3


def test_resume_after_failed_cleanup_keeps_settled_reviews(report, monkeypatch):  # noqa: F811
    plan, d, keys = report
    del plan["body"][0][2][3]
    first, second = keys[0], keys[1]
    prose = review._prose(plan)
    gone = finding("Unsupported.", first, "technical error", proof=prose[first])
    kept = finding("The section omits a mechanism.", second, "missing analysis", proof=prose[second])

    async def substance(candidate, d_, call, protected, analysis, only=None):
        return [gone, kept] if only is None else []

    def clear(candidate, rows, sources, protected):
        if any(f["message"] == "Unsupported." for f in rows):
            del candidate["body"][0][2][1]
            return True, [prose[first]]
        return False, []
    monkeypatch.setattr(pr, "substance_findings", substance)
    monkeypatch.setattr(review, "clear_removable_defects", clear)
    model = bench.Model(plan, ())
    with job() as saved:
        with pytest.raises(ValueError):
            enforce(plan, d, Transport(model), max_repairs=0)
        record = saved.get(review.CARRIED_REVIEWS)
        assert "s1.0" in record["recheck"] and record["reviews"]
        again = Transport(model)
        with pytest.raises(ValueError):
            enforce(review.review_input(plan, saved), d, again, max_repairs=0)
        assert record["key"] == saved.get(review.CARRIED_REVIEWS)["key"]
    # The unchanged draft reuses its cached verdicts; no settled section is reviewed again.
    assert set(again.reviewed()) <= set(record["recheck"])


def test_follower_of_a_deleted_value_is_removed():
    a = "Designers choose the inlet geometry to limit permanent losses in long industrial pipelines."
    b = "Earlier work reported a discharge coefficient of 0.99 for the optimised cone."
    c = "Maintaining a coefficient near this value keeps the output proportional to theory."
    e = "Machining tolerances in the throat influence reliability during continuous operation."
    assert pr.mend(" ".join([a, b, c, e]), " ".join([a, c, e])) == (" ".join([a, e]), [c])


def meter(cd):
    return {"type": "chain", "assumptions": "Steady flow.", "inputs": {
        "q": {"value": 10, "unit": "kg/s", "meaning": "ideal mass flow rate"},
        "cd": {"value": cd, "unit": "1", "meaning": "Discharge coefficient"}},
        "steps": [{"symbol": "m", "label": "Actual mass flow rate", "expression": "q * cd", "unit": "kg/s"},
                  {"symbol": "t", "label": "Mass flow of two meters", "expression": "2 * m", "unit": "kg/s"}],
        "sensitivity": {"output": "t", "inputs": ["q", "cd"]}}


def test_sensitivity_stays_inside_physical_bounds():
    assert analysis_chain.with_sensitivity(meter(0.985))["sensitivity"]["inputs"] == ["q"]
    assert "cd" in analysis_chain.with_sensitivity(meter(0.8))["sensitivity"]["inputs"]
    # Specifications signed earlier still recompute to the same text.
    assert len(analysis_chain.solve(meter(0.985))["sensitivity"]) == 2


def test_slow_unproven_model_yields_to_the_next(monkeypatch):
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")
    monkeypatch.setattr(gr, "ATTEMPT_CAP", 0.05)
    monkeypatch.setattr(gr, "MIN_CAP", 0.01)
    router, calls = gr.Router(), []

    async def post(base, model, key, body):
        calls.append(model)
        if model in CAPABLE[:3]:
            await asyncio.sleep(5)
        return generated()

    async def go():
        gr.deadline.set(time.monotonic() + 60)
        with model_tiers.scope("INDEPENDENT ACADEMIC REVIEW"):
            return await router.run(KEYS[:1], GATEWAYS, {}, post, lambda m, b: b)
    assert asyncio.run(go())[2] == CAPABLE[3] and calls == CAPABLE[:4]
    assert all(router.timeouts[m] for m in CAPABLE[:3])


def test_gemini_gets_back_time_the_fallback_did_not_use(up, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gemini")
    monkeypatch.setattr(ai, "_SPARE_MIN", 0.01)
    up.replies["*"] = or_err(429)
    seen = []

    async def fake(client, body, total_budget=48.0):
        seen.append(total_budget)
        if len(seen) == 1:
            await asyncio.sleep(total_budget)
            raise asyncio.TimeoutError()
        return httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": {
            "parts": [{"text": '{"from":"gemini"}'}]}}]}), "studio", "gemini-helium", "synthetic-gemini"
    monkeypatch.setattr(ai, "_call_gemini_resilient", fake)

    async def go():
        with model_tiers.scope("INDEPENDENT ACADEMIC REVIEW"):
            return await ai._call_llm_json("INDEPENDENT ACADEMIC REVIEW", "{}", timeout=6.0)
    assert asyncio.run(go()) == {"from": "gemini"} and len(seen) == 2
