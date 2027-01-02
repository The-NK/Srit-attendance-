"""Defects observed in the live 9-page run at 4029cd0: stuck verdicts, repeated table repairs,
lost reviews after cleanup, impossible sensitivity cases and slow unproven models."""

import asyncio
import time

import httpx
import pytest

from portal import ai_provider as ai, gemini_router as gr, model_tiers
from portal.pdf_engine import analysis_chain, independent_review as review, paragraph_repair as pr
from portal.pdf_engine import review_integrity as ri, research_expansion as rx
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


# ------------------------------------------------ defects in the completed run at 2644ddb

def _found(keys):
    from tests import test_v15_research_expansion as research
    return [rx._make(f"10.1234/{k}", research.TITLES[k], research.abstract(research.SUBJECTS[k]),
                     allow_thin=True, thin=True) for k in keys]


@pytest.mark.parametrize("first", [[], ["a"]])
def test_recovered_sources_are_listed_once(first, monkeypatch):
    from tests import test_v15_research_expansion as research
    screened = []

    async def gather(client, queries, topic, cited=()):
        return _found(first)

    async def lookup(client, query):
        return _found("abce")

    async def call(prompt, payload):
        if prompt == rx.SCREEN_PROMPT:
            screened.append([c["title"] for c in payload["candidates"]])
        return await research.model(prompt, payload)
    monkeypatch.setattr(rx, "gather_candidates", gather)
    monkeypatch.setattr(rx, "_thin_openalex", lookup)
    monkeypatch.setattr(rx, "_thin_crossref", lookup)
    out = research.expand(call)
    urls = [e["url"] for e in out["entries"]]
    assert len(urls) == len(set(urls)) >= 4
    assert all(len(titles) == len(set(titles)) for titles in screened)


def test_same_work_under_another_spelling_is_one_source():
    a = dict(doi="10.1/x", url="https://doi.org/10.1/x", title="Rate limiting: a study", authors=["Tiawan"])
    b = dict(url="https://doi.org/10.1/X", title="Other spelling", authors=["Tiawan Tiawan"])
    c = dict(doi="10.1/y", title="Rate limiting : A study")
    e = dict(doi="10.1/z", title="Queues")
    assert rx.distinct([a, b, c, e]) == [a, e] and rx.distinct([a, e], [b]) == [e]


LEAD = "The limiter demonstrates significant improvements in the consistency of request latency."
FOLLOW = "This regulation ensures that processing times remain predictable even when bursts are fully used."


def test_withdrawal_never_leaves_only_a_dependent_sentence():
    assert review._leaves_gap(f"{LEAD} {FOLLOW}", FOLLOW)
    plan = draft(before=f"{LEAD} {FOLLOW}")
    rows = [finding("This block restates earlier benefits.", "1.0", "repetition", proof=LEAD)]
    changed, _ = review.clear_removable_defects(plan, rows, {}, set())
    assert not changed and plan["body"][0][2][0][1] == f"{LEAD} {FOLLOW}"
    other = "Operators inspect the shared counters every morning before the regional traffic peak begins."
    plan["body"][0][2].append(("p", other))
    changed, _ = review.clear_removable_defects(plan, rows, {}, set())
    assert changed and [b[1] for b in plan["body"][0][2]] == [other]


def test_added_sentences_precede_the_figure_pointer():
    pointer = "Figure 3 shows the structure named in its caption."
    assert review._appended(f"{LEAD} {pointer}", [FOLLOW]) == f"{LEAD} {FOLLOW} {pointer}"
    assert review._appended(LEAD, [FOLLOW]) == f"{LEAD} {FOLLOW}"


def test_bare_repair_answer_is_read():
    assert review._changes({"6.3": "Text."}, {"6.3"}) == {"6.3": "Text."}
    assert review._changes({"changes": {"6.3": "A"}}, {"6.3"}) == {"6.3": "A"}
    assert review._changes({"error": "no"}, {"6.3"}) is None and review._changes(None, {"6.3"}) is None


def test_open_defect_on_unchanged_text_survives_another_review():
    before = {"s2.0": dict(blocks={"2.1": LEAD, "2.2": FOLLOW})}
    defect = finding("The illustrative result is presented as definitive.", "2.1", "misleading evidence", proof=LEAD)
    old = {"s2.0": dict(verdict="fail", findings=[defect])}
    new = {"s2.0": dict(verdict="pass", findings=[])}
    assert review.standing_findings(before, before, old, new)["s2.0"] == dict(verdict="fail", findings=[defect])
    assert review._removable(defect)
    edited = {"s2.0": dict(blocks={"2.1": "Corrected text.", "2.2": FOLLOW})}
    assert review.standing_findings(before, edited, old, new) == new
    for other in (dict(defect, category="repetition"), dict(defect, message="It contradicts section 4."),
                  dict(defect, message=review._UNESTABLISHED, category="unsupported claim")):
        assert review.standing_findings(before, before, {"s2.0": dict(verdict="fail", findings=[other])}, new) == new


def test_cleanup_elsewhere_does_not_clear_an_untouched_defect(report, monkeypatch):  # noqa: F811
    plan, d, keys = report
    del plan["body"][0][2][3]
    inventory = review.sections(plan, d["kind"])
    sid = sorted(review._summary_ids(inventory))[-1]
    key = next(iter(inventory[sid]["blocks"]))
    defect = review._finding(inventory[sid], key, "misleading evidence", "major",
                             "The result is presented as definitive.", str(inventory[sid]["blocks"][key]))
    asked = []

    async def reviews(candidate, d_, call, selected=None):
        asked.append(selected)
        now = review.sections(candidate, d["kind"])
        return {s: dict(verdict="fail" if s == sid and len(asked) == 1 else "pass", assessment="Checked.",
                        claims=[], findings=[defect] if s == sid and len(asked) == 1 else [])
                for s in (selected or now)}

    async def nothing(*a, **k):
        return []

    def clear(candidate, rows, sources, protected):
        if len(asked) > 1:
            return False, []
        del candidate["body"][0][2][1]
        return True, ["removed"]
    monkeypatch.setattr(review, "review_sections", reviews)
    monkeypatch.setattr(review, "technical_findings", nothing)
    monkeypatch.setattr(pr, "substance_findings", nothing)
    monkeypatch.setattr(review, "clear_removable_defects", clear)
    with job() as saved:
        with pytest.raises(ValueError, match="presented as definitive"):
            enforce(plan, d, Transport(bench.Model(plan, ())), max_repairs=0)
        assert len(asked) == 2
        with pytest.raises(ValueError, match="presented as definitive"):
            enforce(review.review_input(plan, saved), d, Transport(bench.Model(plan, ())), max_repairs=0)


def test_measured_input_name_is_relabelled_without_replanning():
    from portal.pdf_engine import verified_analysis as va
    spec = meter(0.8)
    spec["inputs"]["q"]["meaning"] = "Measured mass flow rate"
    d = dict(input="Flow measurement using a Venturi meter", kind="caseStudy", notes="")
    assert va.preflight(spec, d).startswith("Measured claims require")
    fixed = va.assumed_inputs(spec)
    assert fixed["inputs"]["q"]["meaning"] == "Assumed mass flow rate" and va.preflight(fixed, d) == ""
    assert spec["inputs"]["q"]["meaning"] == "Measured mass flow rate" and va.assumed_inputs(fixed) is None
