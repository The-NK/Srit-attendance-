"""General fixes for defects the recovery pilot exposed."""

import asyncio
import copy

import pytest

from portal.gemini_router import Router
from portal.pdf_engine import (analysis_chain, entailment, independent_review as review, paragraph_repair as pr,
                               research_expansion as rx)
from tests import test_v15_research_expansion as research
from tests.test_router_capacity import ok, scripted, status
from tests.test_v15_effect_claims import SPRING
from tests.test_v15_grounded_repair import answer, job
from tests.test_v15_meaning_recovery import CAPABLE, GOOD, ON, engine, research_rows, route, src
from tests.test_v15_paragraph_repair import D, REWORDED, chain, plan_for, sources

TRANSIT = chain({"c": (5, "fare per passenger"), "k": (80, "daily trips"), "w": (3, "depot wage")},
                [("r", "Daily revenue", "c * k"), ("o", "Operating cost", "w * 40"), ("s", "Net surplus", "r - o")])


def standard(bad):
    async def call(prompt, payload):
        return {"results": [dict(id=c["id"], supported=bad not in c["claim"], evidence=[1], standard=True,
                                 reason="The source does not mention this.") for c in payload["claims"]]}
    return call


def detached(text, bad, protected=()):
    plan = plan_for(text, **ON)
    with entailment.scope(ON):
        asyncio.run(entailment.judge([text], sources(), standard(bad)))
        changed = entailment.detach_standard(plan, sources(), protected)
    return changed, plan["body"][0][2][1][1]


# ---------------------------------------------------------------- citations

@pytest.mark.parametrize("plain", ["Mangrove roots hold soft sediment in place along tidal shores",
                                   "Salinity describes the amount of dissolved salt in water"])
def test_textbook_statements_lose_a_borrowed_citation(plain):
    changed, text = detached(f"{REWORDED} {plain} [1].", plain[:8])
    assert changed == ["1.1"] and text == f"{REWORDED} {plain}."


@pytest.mark.parametrize("claim", [
    "Researchers observed that mangrove roots hold soft sediment in place [1].",
    "Rahman describes how mangrove roots hold soft sediment in place [1].",
    "Mangrove roots hold 40 tonnes of soft sediment in place each year [1].",
    "Mangrove roots guarantee that soft sediment stays in place along shores [1].",
])
def test_attributed_or_measured_claims_keep_their_citation(claim):
    assert detached(f"{REWORDED} {claim}", "angrove") == ([], f"{REWORDED} {claim}")


def test_last_citation_and_protected_blocks_are_kept():
    only = "Mangrove roots hold soft sediment in place along tidal shores [1]."
    assert detached(only, "Mangrove") == ([], only)
    assert detached(f"{REWORDED} {only}", "Mangrove", {"1.1"})[0] == []


def test_listed_relations_are_judged_by_meaning():
    s = src("Central moment of a simply supported beam: M = F L / 4")
    s["1"].update(evidenceScope="established relations only", url="")
    claim = "The greatest bending effect equals one quarter of the product of load and span [1]."
    calls = []

    async def call(prompt, payload):
        calls.append(payload)
        return {"results": [dict(id="c0", supported=True, evidence=[1])]}
    with entailment.scope(ON):
        asyncio.run(entailment.judge([claim], s, call))
        assert review.supporting_passage_quote(claim, s["1"]) == s["1"]["passage"]
    assert calls[0]["sources"]["1"]["sentences"] == {"1": s["1"]["passage"]}


def test_omitted_citation_reviews_use_recorded_verdicts():
    prompts = []

    async def call(prompt, payload):
        if prompt == review.REVIEW_PROMPT or prompt.startswith(review.REVIEW_PROMPT):
            prompts.append(prompt)
            out = answer(payload)
            for sid, row in out["reviews"].items():
                assert payload["sections"][sid]["statementIndex"]
                row["claims"] = [dict(c, basis="foundational", citation=None) for c in row["claims"]]
            return out
        return await engine(None)(prompt, payload)
    with job():
        _, result = asyncio.run(review.enforce(plan_for(REWORDED, **ON), D, call, grounded=True))
    assert result["status"] == "passed" and "statementIndex" in prompts[0]


# ---------------------------------------------------------------- writing

def rows():
    return [dict(id=f"{i}.0", requirement="Background", heading=h, objective=h, sources=[1], example="")
            for i, h in enumerate(["Seedlings", "Creeks", "Cooperatives"])]


def test_every_source_gets_a_home_in_computed_reports():
    entries = research_rows() + [dict(citation=3, title="Textbook", url="", evidenceScope="established relations only",
                                      passage="Pressure: P = F / A")]
    given = pr.allocate({"sections": rows(), "analysis": {"type": "chain"}}, {"entries": entries}, meaning=True)
    assert pr.confined(given, {"entries": entries})
    assert not pr.confined(given, {"entries": entries + [dict(citation=4, passage="Unplaced text.")]})
    assert pr.confined(given, {"entries": entries + [dict(citation=4, passage="Unplaced text.")]}, [4])
    assert not pr.confined({}, {"entries": entries})


def test_fragments_join_their_neighbour():
    full = " ".join(["word"] * 30) + "."
    assert pr.join_fragments([full, "Short tail."]) == [full + " Short tail."]
    assert pr.join_fragments(["Short lead.", full]) == ["Short lead. " + full]
    assert pr.join_fragments([full, full]) == [full, full] and pr.join_fragments(["Alone."]) == ["Alone."]


# ---------------------------------------------------------------- calculations

@pytest.mark.parametrize("spec, output, named, expected", [
    (SPRING, "fn", ["kS"], {"kS"}),
    (TRANSIT, "s", ["r"], {"c", "k"}),
    (TRANSIT, "s", [], {"c", "k", "w"}),
])
def test_sensitivity_survives_repair(spec, output, named, expected):
    out = analysis_chain.with_sensitivity(copy.deepcopy(spec), {"output": output, "inputs": named})
    assert set(out["sensitivity"]["inputs"]) == expected and "sensitivity" not in spec


def test_no_sensitivity_is_forced_on_fixed_inputs():
    spec = chain({"g": (3, "calibration constant")}, [("r", "Scaled", "g * 2"), ("t", "Doubled", "r * 2")])
    assert "sensitivity" not in analysis_chain.with_sensitivity(spec)
    broken = {"type": "chain", "inputs": {}, "steps": []}
    assert analysis_chain.with_sensitivity(broken) is broken


@pytest.mark.parametrize("spec, limit, wrong", [
    (chain({"a": (0.47, "share"), "b": (2, "scale")}, [("z", "Lever ratio", "a * b * 1.005"), ("y", "Twice", "z * 2")]),
     0.95, 0.97),
    (chain({"a": (3.1, "load"), "b": (2, "scale")}, [("z", "Demand index", "a * b"), ("y", "Twice", "z * 2")]),
     6.5, 6.4),
])
def test_stated_limits_are_not_misrounding(spec, limit, wrong):
    spec["checks"] = [{"left": "z", "relation": "<=", "right": limit, "label": "Upper limit"}]
    out = analysis_chain.solve(spec)
    assert not analysis_chain.misrounded_values(f"The value stays below the limit of {limit}.", out)
    assert analysis_chain.misrounded_values(f"The value is {wrong}.", out)


def test_sensitivity_percentages_are_not_misrounding():
    out = analysis_chain.solve(dict(copy.deepcopy(SPRING), sensitivity={"output": "fn", "inputs": ["kS"]}))
    out["inputs"][0] = dict(out["inputs"][0], value=0.05, unit="1")
    assert not analysis_chain.misrounded_values("It rises by 4.9%.", out)
    assert analysis_chain.misrounded_values("It rises by 4.6%.", out)


def test_coordinated_causes_are_read_separately():
    out = analysis_chain.solve(TRANSIT)
    assert not analysis_chain.unsupported_attribution(
        "Net surplus is sensitive to both daily revenue and the operating cost determined by the depot wage.", out)
    assert analysis_chain.unsupported_attribution(
        "Net surplus is sensitive to both operating cost and the daily revenue determined by the depot wage.", out)
    assert analysis_chain.unsupported_attribution("Daily revenue is determined by the depot wage.", out)


# ---------------------------------------------------------------- layout

LEAD = "Mangrove stands shelter juvenile fish during the early months of growth. "
MID = "Fallen leaves feed the crabs and snails that live among the roots. "
TAIL = "Wading birds hunt along the exposed margins whenever the tide falls."
OVERFLOW = "Content on page 2 is too long. Shorten it and regenerate."


def test_overflow_trims_only_whole_trailing_sentences():
    plan = plan_for(LEAD + MID + TAIL)
    out = review.trim_overflow(plan, "caseStudy", OVERFLOW, sources(), set())
    assert out["body"][0][2][1][1] == (LEAD + MID).strip() and plan["body"][0][2][1][1].endswith(TAIL)
    assert out["body"][1] == plan["body"][1]
    assert review.trim_overflow(plan, "caseStudy", OVERFLOW, sources(), {"1.1"}) is None
    assert review.trim_overflow(plan, "caseStudy", "Other failure", sources(), set()) is None
    assert review.trim_overflow(plan_for(LEAD + MID + REWORDED), "caseStudy", OVERFLOW, sources(), set()) is None
    assert review.trim_overflow(plan_for(LEAD + MID + "Stands reach 12 m."), "caseStudy", OVERFLOW, sources(), set()) is None


def test_corrections_survive_an_overflow():
    wrong = REWORDED.replace("more often", "less often")
    fixed = REWORDED + " " + MID + TAIL

    async def render(candidate):
        if TAIL in candidate["body"][0][2][1][1]:
            raise ValueError(OVERFLOW)
        return candidate
    with job():
        plan, result = asyncio.run(review.enforce(plan_for(wrong + " " + MID, **ON), D,
                                                  engine(lambda row: fixed, bad=["less often"]),
                                                  rerender=render, grounded=True))
    assert result["status"] == "passed" and plan["body"][0][2][1][1] == f"{REWORDED} {MID}".strip()


# ---------------------------------------------------------------- research and routing

def test_thin_evidence_triggers_one_broader_search(monkeypatch):
    real, asked = rx.gather_candidates, []

    async def gather(client, queries, topic, cited=()):
        asked.append(queries)
        found = await real(client, queries, topic)
        return found if queries == ["public hygiene"] else [c for c in found if c["doi"].endswith("/a")]

    async def call(prompt, payload):
        out = await research.model(prompt, payload)
        return dict(out, broaderQueries=["public hygiene"]) if prompt == rx.PLAN_PROMPT else out
    monkeypatch.setattr(rx, "gather_candidates", gather)
    out = research.expand(call)
    assert len(asked) == 2 and out["queries"][-1] == "public hygiene" and len(out["entries"]) == 5
    assert not any("spacecraft" in e["title"] for e in out["entries"])


def test_ample_evidence_needs_no_second_search():
    need = dict(sources=4, words=300)
    full = [dict(abstract="word " * 100)] * 3
    assert not rx.thin(full, need) and rx.thin(full[:1], need) and rx.thin([dict(abstract="word")] * 4, need)


def test_brief_overload_is_retried_once(monkeypatch):
    async def instant(_):
        return None
    monkeypatch.setattr("portal.gemini_router.asyncio.sleep", instant)
    router = Router()
    route(router, entailment.PROMPT, scripted({})[0])
    replies = iter([status(503), ok()])
    post, calls = scripted({CAPABLE[0]: lambda: next(replies)})
    assert route(router, entailment.PROMPT, post)[2] == CAPABLE[0] and len(calls) == 2
    post, calls = scripted({CAPABLE[0]: lambda: status(503)})
    assert route(router, entailment.PROMPT, post)[2] != CAPABLE[0]
    assert [m for m, _ in calls].count(CAPABLE[0]) == 2


def test_strict_mode_waits_briefly_after_overload(monkeypatch):
    import time
    waits = []
    for mode in ("0", "1"):
        monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", mode)
        router = Router()
        route(router, entailment.PROMPT, scripted({CAPABLE[0]: lambda: status(503)})[0])
        waits.append(router.health[CAPABLE[0]].cooldown_until - time.monotonic())
    assert waits[0] > 50 and 5 < waits[1] <= 10.001  # Float rounding can exceed 10.


# ---------------------------------------------------------------- second pilot round

def by_source(good):
    async def call(prompt, payload):
        return {"results": [dict(id=c["id"], supported=c["source"] in good, evidence=[1], reason="Not stated.")
                            for c in payload["claims"]]}
    return call


@pytest.mark.parametrize("good, expected", [(["1"], "[1]"), (["2"], "[2]"), (["1", "2"], "[1, 2]"), ([], "[1, 2]")])
def test_grouped_citations_keep_only_supporting_sources(good, expected):
    group = REWORDED.replace("[1]", "[1, 2]")
    plan = plan_for(f"{group} {REWORDED}", **ON)
    with entailment.scope(ON):
        asyncio.run(entailment.judge([group], sources(), by_source(good)))
        entailment.narrow_groups(plan, sources())
        assert entailment.settle_text(group, sources()).endswith(expected + ".")
    assert plan["body"][0][2][1][1].startswith(REWORDED.replace("[1]", expected))


def test_repeated_citation_style_is_not_blocking():
    async def call(prompt, payload):
        if prompt.startswith(review.REVIEW_PROMPT):
            out = answer(payload)
            for sid, section in payload["sections"].items():
                if "1.1" in section["blocks"]:
                    out["reviews"][sid].update(verdict="fail", findings=[dict(
                        block="1.1", category="citation", severity="major", evidence=REWORDED,
                        message="Double citation of Source 1 in the same block is unnecessary.")])
            return out
        return await engine(None)(prompt, payload)
    with job():
        assert asyncio.run(review.enforce(plan_for(REWORDED, **ON), D, call, grounded=True))[1]["status"] == "passed"


def test_renewed_paragraphs_get_unused_evidence():
    plan = plan_for(REWORDED, **ON)
    plan["body"][0][2].append(["p", "Shelter matters a great deal for planting in general terms."])
    inv = review.sections(plan, "caseStudy")
    section = next(s for s in inv.values() if "1.2" in s["blocks"])
    f = review._finding(section, "1.2", "repetition", "major", "Repeats 1.1.", plan["body"][0][2][2][1])
    seen = []
    with entailment.scope(ON):
        asyncio.run(entailment.judge_plan(plan, sources(), by_source(["1", "2"])))
        asyncio.run(pr.rewrite(plan, D, engine(lambda row: seen.append(dict(row)) or row["paragraph"]), {"1.2": [f]},
                               sources(), None, set(), [], inv))
    offered = " ".join(m["statement"] for m in seen[0]["sourceMaterial"])
    assert seen[0]["strategy"] == "renew" and "cooperatives" in offered
    assert "sheltered tidal" not in offered and "Abandoned" not in offered and "abandoned" not in offered
    assert pr.procedural("It evaluates the impact of changes in farming systems on rural life.")
    assert not pr.procedural("Farming systems changed rural life.")


def test_validity_check_sees_the_declared_method():
    from portal.pdf_engine import analysis_validity as av
    seen = []

    async def call(prompt, payload):
        seen.append((prompt, payload))
        return {"sound": False, "problem": "The model omits the damping that defines the topic."}
    assert "damping" in asyncio.run(av.check(SPRING, "Damped mounts", call, "", "Damped response"))["issue"]
    assert seen[0][0] == av.METHOD_PROMPT and seen[0][1]["declaredMethod"] == "Damped response"
    asyncio.run(av.check(SPRING, "Damped mounts", call))
    assert seen[1][0] == av.PROMPT and "declaredMethod" not in seen[1][1]


def test_vacuous_checks_are_dropped():
    spec = dict(copy.deepcopy(TRANSIT), checks=[dict(left="r", relation=">", right=0, label="Positive revenue"),
                                                dict(left="s", relation=">", right=0, label="No loss")])
    assert [c["left"] for c in analysis_chain.with_sensitivity(spec)["checks"]] == ["s"]


def test_unsupported_chart_falls_back_to_the_calculation_order():
    from portal.pdf_engine import planner
    spec = SPRING
    out = analysis_chain.solve(analysis_chain.with_sensitivity(spec))
    fig, _ = planner._recover_analysis_chart({"sections": []}, {"diagramType": "bar"}, "mini", [3], "", set(), out, {})
    assert fig[1] == "flow" and fig[3][1] == "Static deflection"
    plain = analysis_chain.solve(spec)
    assert planner._recover_analysis_chart({"sections": []}, {"diagramType": "bar"}, "mini", [3], "", set(), plain, {})[0] is None


@pytest.mark.parametrize("heading, word", [("Advantages", "advantages"), ("4. Benefits", "advantages"),
                                           ("Limitations", "limitations"), ("Objectives", "aims")])
def test_fixed_role_sections_state_their_duty(heading, word):
    assert word in pr.section_duty(heading)


@pytest.mark.parametrize("heading", ["Historical background", "Benefits and costs of dredging", ""])
def test_open_sections_have_no_fixed_duty(heading):
    assert pr.section_duty(heading) == "" and pr.section_duty("Objectives", first=False) == ""


@pytest.mark.parametrize("mixed, plain, clear", [
    ("The gains from canal irrigation were unevenly distributed among farmers.",
     "Canal irrigation began in the upper valley.", "Canal irrigation improved farm incomes in the valley."),
    ("The benefits of bus lanes were unequal across districts.",
     "Bus lanes were painted along the main avenue.", "Bus lanes improved journey reliability for commuters."),
])
def test_benefit_sections_prefer_clear_gains(mixed, plain, clear):
    pool = [dict(citation="[1]", statement=s) for s in (mixed, plain, clear)]
    assert [m["statement"] for m in pr.fresh_material("Advantages", "", pool, set(), set())] == [clear, plain]
    assert len(pr.fresh_material("Background", "", pool, set(), set())) == 3


def test_renewal_avoids_evidence_the_report_already_covers():
    old = "Copper wiring in older substations overheats during summer peaks."
    new = "Battery storage shifts evening demand away from substations."
    pool = [dict(citation="[1]", statement=s) for s in (old, new)]
    said = ["During summer peaks the copper wiring of older substations overheats."]
    assert pr.fresh_material("Grid", "Copper wiring overheats.", pool, set(), set(), said=said)[0]["statement"] == new


def test_aim_repairs_carry_their_duty_to_the_checker():
    text = "The evidence for this subject comes from several published coastal surveys of planting."
    plan = plan_for(text, heading="Objectives", **ON)
    inv = review.sections(plan, "caseStudy")
    section = next(s for s in inv.values() if "1.1" in s["blocks"])
    f = review._finding(section, "1.1", "incoherent paragraph", "major", "No aim is stated.", text)
    seen, checked = [], []
    inner = engine(lambda row: seen.append(dict(row)) or
                   "This report aims to compare planting outcomes on sheltered and exposed shores of the estuary.")

    async def call(prompt, payload):
        if prompt == pr.FIDELITY_PROMPT:
            checked.extend(s["text"] for s in payload["statements"])
        return await inner(prompt, payload)
    with entailment.scope(ON):
        asyncio.run(pr.rewrite(plan, D, call, {"1.1": [f]}, sources(), None, set(), [], inv))
    assert "aims" in seen[0]["sectionDuty"] and seen[0]["sourceMaterial"] == []
    assert "specific aims" in checked[0]

@pytest.mark.parametrize("central", ["steady-state heat conduction", "open-channel uniform flow"])
def test_secondary_aspects_are_not_core_for_technical_reports(central):
    need = dict(qualitative=False)
    assert rx.graded_fit(dict(fit="core", addressesCentral=False), {}, central, need) == "supporting"
    assert rx.graded_fit(dict(fit="core", addressesCentral=True), {}, central, need) == "core"
    assert rx.graded_fit(dict(fit="core"), {}, central, need) == "core"
    assert rx.graded_fit(dict(fit="core", addressesCentral=False), {}, "", need) == "core"
    assert rx.graded_fit(dict(fit="peripheral", addressesCentral=False), {}, central, need) == "peripheral"
    assert rx.graded_fit(dict(fit="core", addressesCentral=False), {}, central, dict(qualitative=True)) == "core"


def test_second_search_targets_the_central_principle(monkeypatch):
    import httpx
    real, asked, screens = rx.gather_candidates, [], []

    async def gather(client, queries, topic, cited=()):
        asked.append(queries)
        return await real(client, queries, topic)

    async def call(prompt, payload):
        out = await research.model(prompt, payload)
        if prompt != rx.SCREEN_PROMPT:
            return out
        screens.append(payload)
        return dict(central="gravity sewer sizing", centralQuery="sewer pipe sizing",
                    results=[dict(r, addressesCentral=len(screens) > 1) for r in out["results"]])

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(research.handler)) as client:
            return await rx.expand(research.D, research.record(), ["quantitative"], call, client)
    monkeypatch.setattr(rx, "gather_candidates", gather)
    out = asyncio.run(go())
    assert asked[1][0] == "sewer pipe sizing" and out["centralPrinciple"] == "gravity sewer sizing"
    assert all(e.get("fit") != "core" for e in out["entries"])

@pytest.mark.parametrize("mode, code, failures, expected", [
    ("1", "AI_UNAVAILABLE", 6, 7), ("1", "AI_HIGH_DEMAND", 20, 10), ("0", "AI_UNAVAILABLE", 6, 5),
    ("1", "AI_INVALID_SCHEMA", 6, 5)])
def test_strict_mode_outlasts_overload_within_bounds(monkeypatch, mode, code, failures, expected):
    from portal import ai_provider
    from portal.pdf_engine import planner
    calls, waits = [], []

    async def call(*a, **k):
        calls.append(1)
        if len(calls) <= failures:
            raise ai_provider.AIProviderError("busy", code, 503)
        return {"ok": True}

    async def sleep(t):
        waits.append(t)
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", mode)
    monkeypatch.setattr(planner, "get_ai_provider_status", lambda: {"configured": True})
    monkeypatch.setattr(ai_provider, "get_ai_provider_status", lambda: {"provider": "test"})
    monkeypatch.setattr(planner, "_call_llm_json", call)
    monkeypatch.setattr(planner.asyncio, "sleep", sleep)
    try:
        asyncio.run(planner.provider_call(entailment.PROMPT, {}))
    except ValueError:
        assert failures >= expected
    assert len(calls) == expected and sum(waits) <= 240

@pytest.mark.parametrize("prose, ok", [
    ("The timer was compared against adaptive controllers.", False),
    ("Schedules are fixed before any adaptive logic is installed.", False),
    ("This study uses open-loop dosing. Other plants rely on feedback.", False),
    ("This model uses feedback from the outlet sensor.", True),
    ("The regulator uses feedback, unlike manual valves.", True),
])
def test_contrasted_loops_do_not_justify_feedback(prose, ok):
    from portal.pdf_engine import diagram_semantics as ds
    assert ds.loop_supported("Dosing", "Compute the dose from fixed inputs", prose) is ok


@pytest.mark.parametrize("text, flagged", [
    ("The pump runs at a constant speed throughout the day.", True),
    ("The objective is to size the pump for peak demand.", False),
    ("This project compares two pump sizes.", False),
    ("To determine the required head.", False),
])
def test_audit_requires_an_aim(text, flagged):
    from portal.pdf_engine import substance_audit as sa
    from tests.test_v15_meaning_recovery import report
    assert ("academic_presentation" in sa.audit(report(("4. Objective", text)))) is flagged


@pytest.mark.parametrize("spec", [SPRING, TRANSIT])
def test_audit_requires_results_after_method(spec):
    from portal.pdf_engine import substance_audit as sa
    from tests.test_v15_meaning_recovery import report
    calc = ("Worked analysis", analysis_chain.solve(spec)["paragraphs"][1])
    method = ("6. Methodology", "The procedure applies the governing relation.")
    assert "academic_presentation" in sa.audit(report(calc, method), {"analysisSpec": spec})
    assert "academic_presentation" not in sa.audit(report(method, calc), {"analysisSpec": spec})


@pytest.mark.parametrize("every, flagged", [(20, True), (3, False)])
def test_audit_flags_sparse_citation_in_source_based_reports(every, flagged):
    from portal.pdf_engine import substance_audit as sa
    from tests.test_v15_meaning_recovery import report
    body = " ".join(f"Guild {i} kept its own charter{' [1]' if i % every == 0 else ''}." for i in range(40))
    contract = {"researchLedger": research_rows(), "disciplines": ["interpretive"]}
    found = str(sa.audit(report(("Guilds", body)), contract))
    assert ("cite evidence" in found) is flagged
    assert "cite evidence" not in str(sa.audit(report(("Guilds", body)), dict(contract, disciplines=["quantitative"])))

@pytest.mark.parametrize("words, moves", [(150, True), (20, False)])
def test_crowded_calculation_leaves_room_for_results(words, moves):
    from portal.pdf_engine import academic_plan, planner
    layout = planner.section_plan("caseStudy", 8)
    heads = [f"Section {i}" for i in range(9)]
    plan = {"sections": academic_plan.outline("caseStudy", layout, [], heads, [])}
    analysis = {"paragraphs": ["word " * words], "table": {"rows": [[]] * 6}}
    new, moved = planner.room_for_results(layout, plan, analysis)
    assert (new != layout) is moves and len(new) == len(layout)
    assert [x for g in new for x in g] == list(range(9))
    assert moved["sections"] == academic_plan.outline("caseStudy", new, [], heads, [])
    assert plan["sections"] == academic_plan.outline("caseStudy", layout, [], heads, [])
    for pages in (7, 9, 10, 12):
        other = planner.section_plan("caseStudy", pages)
        assert planner.room_for_results(other, plan, analysis)[0] == other

@pytest.mark.parametrize("noun", ["flow ratio", "load ratio"])
def test_computed_sensitivity_is_not_judged_as_a_claim(noun):
    spec = chain({"a": (0.3, f"{noun} for stage 1"), "b": (0.25, f"{noun} for stage 2"),
                  "t": (10, "total setup time per batch")},
                 [("s", f"Sum of {noun}s", "a + b"), ("o", "Optimum batch length", "(1.5 * t + 5) / (1 - s)")])
    out = analysis_chain.solve(dict(spec, sensitivity={"output": "o", "inputs": ["t", "a", "b"]}))
    own = pr.sentences(out["paragraphs"][-1])[0]
    for check in (analysis_chain.contradicted_effect, analysis_chain.unsupported_attribution,
                  analysis_chain.unsupported_confirmation, analysis_chain.unsupported_relation,
                  analysis_chain.undeclared_parameter_claim):
        assert not check(own, out)
    assert analysis_chain._computed_sensitivity(own, out)
    altered = own.replace("increases", "decreases")
    assert not analysis_chain._computed_sensitivity(altered, out)
    assert analysis_chain.contradicted_effect(f"Increasing total setup time per batch increases the sum of {noun}s.", out)

def test_signed_verdicts_reach_a_later_audit():
    with job():
        plan, result = asyncio.run(review.enforce(plan_for(GOOD, **ON), D, engine(None), grounded=True))
    contract, srcs, _ = review.source_evidence(plan, D)
    record = result["citationVerdicts"]
    with entailment.replay(contract, record) as judged:
        assert judged and entailment.verdict(REWORDED, srcs["1"])["ok"]
    forged = copy.deepcopy(record)
    forged["verdicts"]["x"] = {}
    for c, r in ((contract, forged), (contract, None), ({}, record)):
        with entailment.replay(c, r) as judged:
            assert not judged and not entailment.active()

@pytest.mark.parametrize("bad", ["Riverside Education Foundation, India", "Hillview Academy, Kenya",
                                 "Northern Polytechnic", "City Research Centre, Leeds"])
def test_affiliations_are_not_authors(bad):
    assert rx.clean_authors([bad, "Asha Menon"]) == ["Asha Menon"]


@pytest.mark.parametrize("good", ["Smith, John", "Institute of Physics", "Martin Luther King, Jr.", "Elena Centre"])
def test_real_authors_are_kept(good):
    assert rx.clean_authors([good]) == [good]