"""Coherence checks, whole-paragraph repair and validity of calculations."""

import asyncio

import pytest

from portal.pdf_engine import (academic_plan, analysis_chain, analysis_validity as av, evidence,
                               independent_review as review, paragraph_repair as pr, research_expansion as rx)
from tests.test_v15_effect_claims import SPRING
from tests.test_v15_grounded_repair import answer, job

TOPIC = "Mangrove restoration"
D = {"kind": "caseStudy", "input": TOPIC, "notes": ""}
FIRST = ("Seedlings planted on sheltered tidal mudflats survive monsoon storms far more often than seedlings "
         "exposed to open waves along the outer estuary. Village cooperatives guard young plantations against "
         "grazing livestock during the dry season. Reopening blocked tidal creeks restores natural recruitment "
         "of propagules without nursery planting.")
SECOND = ("Aquaculture ponds abandoned after disease outbreaks leave compacted saline soils behind. "
          "Carbon payments rarely reach the fishers who depend on estuary resources.")
COPIED = FIRST.split(". ")[0] + " [1]."
REWORDED = "Along the outer estuary, seedlings on sheltered tidal mudflats survive monsoon storms more often than those exposed to open waves [1]."
OTHER = "Compacted saline soils remain where aquaculture ponds were abandoned after disease outbreaks [2]."
SERIES = " ".join(rx.statistic_sentences("Peru", "Forest area (% of land area)", [(1990, 60.5), (2020, 56.2)])
                  + rx.statistic_sentences("Peru", "Fish production (metric tons)", [(1990, 6800000), (2020, 5600000)]))


def ledger():
    rows = [dict(citation=i, title=t, url=f"https://doi.org/10.1234/m{i}", authors=[a], year=2018, passage=p,
                 metadataStatus="verified", evidenceScope="abstract only")
            for i, (t, a, p) in enumerate([("Planting outcomes", "Rahman", FIRST), ("Ponds and payments", "Silva", SECOND)], 1)]
    return rows


def plan_for(text, heading="Establishment", coherent=True, **extra):
    contract = {"academicVersion": 15, "disciplines": ["interpretive"], "researchLedger": ledger(), **extra}
    if coherent:
        contract["coherence"] = pr.VERSION
    return {
        "title": TOPIC, "abstract": [], "academicPlan": {"disciplines": ["interpretive"]},
        "body": [[heading, "", [["h", heading], ["p", text]]],
                 ["Economy", "", [["h", "Economy"], ["p", OTHER]]],
                 ["Conclusion", "", [["h", "Conclusion"], ["p", "Site choice shapes the outcome of planting."]]]],
        "refs": [f"{e['authors'][0]} (2018). {e['title']}. {e['url']}" for e in ledger()],
        "evidenceContract": evidence.seal(contract),
    }


def sources():
    return review.source_evidence(plan_for(REWORDED), D)[1]


def found(plan):
    return {f["category"] for f in review.deterministic(plan, D, sources(), None)}


def official():
    return {"1": dict(title="World Development Indicators for Peru", authors=["World Bank"], year=2025,
                      url="https://data.worldbank.org/indicator/AG.LND.FRST.ZS?locations=PE",
                      metadataStatus="verified", evidenceScope="official statistical series", passage=SERIES)}


def test_copied_wording_is_rejected_and_paraphrase_passes():
    assert pr.copied_from(COPIED, sources()) == "1"
    assert pr.copied_from(REWORDED, sources()) == ""
    assert pr.copied_from(f'"{COPIED[:-5]}" [1].', sources()) == ""
    assert "copied wording" in found(plan_for(COPIED))
    assert "copied wording" not in found(plan_for(COPIED, coherent=False))


@pytest.mark.parametrize("parts, index, bad", [
    (["To overcome these limitations, cooperatives fence the plots."], 0, True),
    (["Moreover, cooperatives fence the plots."], 0, True),
    (["Cooperatives fence the plots.", "A second challenge is grazing by livestock."], 1, True),
    (["To ease the issues of grazing, cooperatives fence plots.", "A secondary challenge is theft of timber."], 1, True),
    (["The first challenge is grazing.", "A second challenge is theft of timber."], 1, False),
    (["This report examines planting on mudflats."], 0, False),
    (["Planting leaves gaps in cover.", "Cooperatives close these gaps by hand."], 1, False),
])
def test_dangling_references(parts, index, bad):
    assert bool(pr.dangling_reference(parts, index)) is bad


def test_section_must_answer_its_role():
    assert pr.role_issue("4.2 Advantages", "Volunteers count seedlings on each plot in March.")
    assert not pr.role_issue("4.2 Advantages", "Fencing reduces losses to grazing.")
    assert pr.role_issue("Limitations", "Volunteers count seedlings on each plot in March.")
    assert not pr.role_issue("Establishment", "Volunteers count seedlings.")


def test_claims_beyond_the_computed_case():
    chain = analysis_chain.solve(SPRING)
    claim = "The analysis confirmed that the response is highly sensitive to spring stiffness."
    assert pr.sentence_issue(claim, {}, chain)[0] == "unsupported calculation"
    assert not pr.sentence_issue("In general the response depends on spring stiffness.", {}, chain)
    assert pr.sentence_issue("Deflection is x = F divided by kS for the mount.", {}, chain)[0] == "notation"
    assert pr.sentence_issue("The mount prevents severe damage to the machine.", {}, chain)
    assert not pr.sentence_issue("The mount is designed to prevent severe damage.", {}, chain)


@pytest.mark.parametrize("text, ok", [
    ("In 1990, forest area in Peru was 60.5% of land area [1].", True),
    ("Forest area in Peru fell from 60.5% in 1990 to 56.2% in 2020 [1].", True),
    ("Between 1990 and 2020, fish production in Peru fell from 6.8 to 5.6 million tonnes [1].", True),
    ("Fish production in Peru fell from 6.8 million tonnes in 1990 to 5.6 million tonnes in 2020 [1].", True),
    ("In 1990, forest area in Peru was 61.5% of land area [1].", False),
    ("In 2020, forest area in Peru was 60.5% of land area [1].", False),
    ("Forest area in Peru rose from 56.2% in 1990 to 60.5% in 2020 [1].", False),
    ("In 1990, mangrove cover in Peru was 60.5% [1].", False),
    ("In 1990, fish production in Peru was 6.8 billion tonnes [1].", False),
    ("Forest area in Peru was 60.5% [1].", False),
])
def test_official_figures_keep_value_year_indicator_and_unit(text, ok):
    assert (not pr.official_issue(text, official())) is ok
    assert pr.verified_official(text, official()) is ok


def test_exact_official_figure_skips_the_recalled_statistic_check():
    entry = dict(official()["1"], citation=1)
    plan = {"title": "t", "evidenceContract": evidence.seal({"coherence": 1, "researchLedger": [entry]})}
    asked = []

    async def call(prompt, payload):
        asked.extend(s["text"] for s in payload["statements"])
        return {"results": [dict(id=s["id"], figures=[]) for s in payload["statements"]]}
    exact = "In 1990, forest area in Peru was 60.5% of land area [1]."
    other = "In 1990, forest area in Chile was 60.5% of land area [1]."
    asyncio.run(review.statistic_findings(plan, call, {"1.0": exact, "2.0": other}, {}, None))
    assert asked == [other]


def test_long_passages_need_nearby_support():
    filler = " ".join(f"Observers recorded ordinary weather during visit number {w}." for w in "abcdefghijklmnop")
    passage = f"Herons colonise the canopy. {filler} Crabs burrow through sediment. {filler}"
    claim = "Herons colonise sediment where crabs gather [1]."
    source = dict(title="x", passage=passage)
    assert review.supporting_passage_quote(claim, source)
    assert not review.supporting_passage_quote(claim, dict(source, bounded=True))


def test_deleting_a_sentence_also_removes_its_dependants():
    keep = "Cooperatives guard young plantations against grazing livestock during the whole dry season."
    gone = "A donor funded fences in the north."
    follower = "This allowed planting to continue."
    assert pr.mend(f"{keep} {gone} {follower}", f"{keep} {follower}") == (keep, [follower])


def test_coherence_verdicts_outside_scope_are_ignored():
    text = REWORDED + " Cooperatives therefore choose sheltered ground before ordering nursery stock."

    def run(reason, heading="Establishment"):
        async def call(prompt, payload):
            return {"results": [dict(id=s["id"], correct=False, evidence="", reason=reason) for s in payload["statements"]]}
        return asyncio.run(pr.model_findings(plan_for(text, heading), D, call, set(), None))
    assert run("disjoint: unrelated closing sentence.")
    assert not run("offRole: not about establishment.")
    assert run("offRole: no benefit.", "Benefits")
    assert not run("overclaim: nothing computed.") and not run("The prose is dull.")

    async def broken(prompt, payload):
        return {"results": "none"}
    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(pr.model_findings(plan_for(text), D, broken, set(), None))


def test_affected_paragraph_is_rewritten_whole():
    fixed = REWORDED + " Sheltered ground is therefore the safer choice for a first planting."
    seen = []

    async def call(prompt, payload):
        assert prompt != review.REPAIR_PROMPT
        if prompt == pr.REWRITE_PROMPT:
            row = payload["paragraphs"]["1.1"]
            seen.append(row)
            assert row["sourceMaterial"][0]["keepTerms"] and row["mustCite"] == ["[1]"]
            return {"changes": {"1.1": COPIED if len(seen) == 1 else fixed}}
        return answer(payload)
    with job():
        plan, result = asyncio.run(review.enforce(plan_for(COPIED), D, call, grounded=True))
    assert result["status"] == "passed" and plan["body"][0][2][1][1] == fixed
    assert result["history"][0]["rewrittenParagraphs"] == ["1.1"]
    assert seen[1]["previousAttempt"] == COPIED


def test_unchanged_rewrite_falls_through_to_targeted_repair():
    fixed = REWORDED

    async def call(prompt, payload):
        if prompt == pr.REWRITE_PROMPT:
            return {"changes": {"1.1": COPIED}}
        if prompt == review.REPAIR_PROMPT:
            return {"changes": {"1.1": fixed}}
        return answer(payload)
    with job():
        plan, result = asyncio.run(review.enforce(plan_for(COPIED), D, call, grounded=True))
    assert result["status"] == "passed" and plan["body"][0][2][1][1] == fixed


def test_an_unrepaired_copy_is_never_accepted():
    async def call(prompt, payload):
        if prompt in (pr.REWRITE_PROMPT, review.REPAIR_PROMPT):
            return {"changes": {"1.1": COPIED}}
        return answer(payload)
    with job() as saved:
        with pytest.raises(academic_plan.RecoverableAcademicError):
            asyncio.run(review.enforce(plan_for(COPIED), D, call, grounded=True))
        assert saved.get(review.PENDING_REVIEW)["findings"]


def test_rewrite_propagates_exhausted_capacity():
    async def call(prompt, payload):
        error = ValueError("quota")
        error.provider_failure = True
        raise error
    plan = plan_for(COPIED)
    inv = review.sections(plan, "caseStudy")
    f = pr.findings(plan, D, inv, sources(), None, set())
    with pytest.raises(ValueError):
        asyncio.run(pr.rewrite(plan, D, call, {"1.1": f}, sources(), None, set(), [], inv))


def test_saved_drafts_adopt_the_checks():
    old = plan_for(COPIED, coherent=False)
    with job() as saved:
        accepted = plan_for(REWORDED, coherent=False)
        review.record_passed(saved, review.content_digest(accepted), accepted, review.content_digest(old))
        draft = review.review_input(pr.adopt(old), saved)
    assert draft["body"][0][2][1][1] == REWORDED
    assert pr.active(evidence.trusted(draft["evidenceContract"]))


def test_evidence_is_spread_without_reuse():
    rows = [dict(id=f"{i}.0", requirement="Body", heading=h, objective=h, sources=[1], example="")
            for i, h in enumerate(["Seedling survival", "Grazing livestock"])]
    given = pr.allocate({"sections": rows}, {"entries": ledger()})
    items = [x for v in given.values() for x in v]
    assert len(items) == len(set(items)) and any("[2]" in x for x in items)


def chain(inputs, steps):
    return dict(type="chain", assumptions="Illustrative.",
                inputs={k: dict(value=v, unit="1", meaning=m) for k, (v, m) in inputs.items()},
                steps=[dict(symbol=s, label=l, expression=e, unit="1") for s, l, e in steps])


def interval(n, z=1.96):
    return chain({"mu": (20, "mean germination days"), "sd": (4, "standard deviation of germination days"),
                  "n": (n, "sample size"), "z": (z, "critical value")},
                 [("se", "Standard error", "sd / sqrt(n)"), ("hi", "Upper confidence bound", "mu + z * se")])


def test_misleading_calculations_are_rejected():
    assert "2.306" in av.issue(analysis_chain.solve(interval(9)))
    assert not av.issue(analysis_chain.solve(interval(9, 2.306))) and not av.issue(analysis_chain.solve(interval(60)))
    folds = interval(50)
    folds["inputs"]["n"]["meaning"] = "number of folds over repeated runs"
    assert "repeated" in av.issue(analysis_chain.solve(folds))
    rate = chain({"lam": (3, "arrival rate"), "t": (2, "window")},
                 [("m", "Expected arrivals", "lam * t"), ("q", "Doubled arrivals", "2 * m")])
    assert "dimensionless" in av.issue(analysis_chain.solve(rate))
    prob = chain({"a": (3, "hits"), "b": (2, "trials")},
                 [("p", "Probability of a hit", "a / b"), ("q", "Half share", "p / 2")])
    assert "outside" in av.issue(analysis_chain.solve(prob))
    assert not av.issue(analysis_chain.solve(SPRING))
    solved = analysis_chain.solve(interval(9))
    assert av.issue(solved) == academic_plan.saved_plan_issue({"analysis": solved}, "Germination", ["experimental"])


def test_validity_check_reports_and_fails_closed():
    def run(reply):
        async def call(prompt, payload):
            assert payload["results"]
            return reply
        return asyncio.run(av.check(SPRING, "Spring mount", call))
    assert run({"sound": True, "problem": ""}) == {"issue": ""}
    assert "too stiff" in run({"sound": False, "problem": "The spring is too stiff."})["issue"]
    with pytest.raises(academic_plan.RecoverableAcademicError):
        run({"sound": "maybe"})


def test_denominator_word_does_not_name_an_input():
    spec = chain({"c": (5, "Fare per passenger"), "k": (100, "Daily trips")},
                 [("r", "Revenue", "c * k"), ("s", "Surplus", "r - 50")])
    solved = analysis_chain.solve(spec)
    assert analysis_chain.contradicted_effect("More passenger volume reduces revenue on the route.", solved) is None
    assert analysis_chain.contradicted_effect("Increasing the fare reduces revenue on the route.", solved)


def test_rewrite_stays_with_the_paragraphs_own_evidence():
    plan = plan_for(COPIED)
    pool = review.source_material({}, sources())
    rows = pr.material_for(plan, "1.1", "Establishment", COPIED, sources(), pool)
    assert rows[0]["statement"] == FIRST.split(". ")[0] + "."
    assert {r["citation"] for r in rows} == {"[1]"}
    assert pr.material_for(plan, "1.1", "Establishment", "Planting needs care.", sources(), pool) == []
    assert pr.material_for(plan, "1.1", "Establishment", "Planting needs care.", sources(), pool, ["2"])
    left = pr.problems_in("The load is 40 kN.", "The load is forty kilonewtons on the span.", {}, "", None, [], [], [], set())
    assert left and "digits" in left[0]


def test_last_attempt_drops_only_a_failing_sentence():
    good = ("Cooperatives choose sheltered ground before they order nursery stock for the season. "
            "Fencing keeps grazing animals away from the youngest plants along the creek banks.")
    bad = "Moreover this fails."
    check = lambda t: ["x"] if bad in t else []
    assert pr._salvage(f"{good} {bad}", ["x"], check) == (good, [])
    assert pr._salvage(bad, ["x"], check) == (bad, ["x"])


def test_overclaim_needs_a_finding_of_this_work():
    extra = {"verifiedResults": [1], "variedCases": False}
    assert pr._in_scope("overclaim", "H", extra, "The evaluation assesses how varying stiffness affects sway.")
    assert not pr._in_scope("overclaim", "H", extra, "Reducing stiffness lowers the natural frequency.")


def test_old_drafts_with_peripheral_sources_are_rebuilt():
    contract = {"researchLedger": [dict(e, doi=f"10.1234/m{e['citation']}") for e in ledger()]}

    def run(fits):
        async def call(prompt, payload):
            return {"results": [dict(id=c["id"], fit=fit, credible=True) for c, fit in zip(payload["candidates"], fits)]}
        return asyncio.run(rx.adoption_issue({}, contract, D, call))["issue"]
    assert run(["peripheral", "peripheral"]) and run(["core", "peripheral"]) and not run(["core", "supporting"])
    with pytest.raises(academic_plan.RecoverableAcademicError):
        run([])


def test_grouped_digits_of_an_official_value_are_supported():
    passage = " ".join(rx.statistic_sentences("Peru", "Maize yield (kg per hectare)", [(1990, 1200), (2020, 3400)]))
    source = dict(official()["1"], passage=passage)
    good = "Maize yield in Peru rose from 1,200 kg per hectare in 1990 to 3,400 kg per hectare in 2020 [1]."
    assert review.supporting_passage_quote(good, source) == passage
    assert not review.supporting_passage_quote(good.replace("3,400", "3,500"), source)


def test_distorted_attributions_are_rejected():
    chain = analysis_chain.solve(SPRING)
    assert pr.sentence_issue("We further investigate how geometric parameters influence sway.", {}, chain)
    assert not pr.sentence_issue("Future work could investigate how parameters influence sway.", {}, chain)
    assert pr.sentence_issue("For growers, this study compares two planting seasons [1].", {}, None)
    assert pr.sentence_issue("Crews planted in wet and dry plots, respectively [1].", {}, None)
    assert not pr.sentence_issue("Crews A and B planted wet and dry plots, respectively.", {}, None)


def test_unfaithful_rewrite_is_sent_back():
    bad = REWORDED + " Sheltered ground therefore guarantees a full harvest every year."
    good = REWORDED + " Sheltered ground is therefore the safer choice for a first planting."
    seen = []

    async def call(prompt, payload):
        if prompt == pr.REWRITE_PROMPT:
            seen.append(dict(payload["paragraphs"]["1.1"]))
            return {"changes": {"1.1": bad if len(seen) == 1 else good}}
        wrong = "guarantees" in payload["statements"][0]["text"]
        return {"results": [dict(id="1.1", correct=not wrong, reason="It guarantees a harvest." if wrong else "")]}
    plan = plan_for(COPIED)
    inv = review.sections(plan, "caseStudy")
    f = pr.findings(plan, D, inv, sources(), None, set())
    assert asyncio.run(pr.rewrite(plan, D, call, {"1.1": f}, sources(), None, set(), [], inv)) == {"1.1": good}
    assert "guarantees a harvest" in seen[1]["previousAttemptRejected"]


def test_assumed_property_outside_accepted_range_is_rejected():
    spec = chain({"eta": (1.8, "pump efficiency"), "q": (4, "units")},
                 [("a", "Output", "eta * q"), ("b", "Twice output", "2 * a")])

    async def call(prompt, payload):
        if prompt == av.RANGE_PROMPT:
            assert "value" not in payload["inputs"][0]
            return {"results": [dict(symbol="eta", low=0.5, high=0.9, basis="Centrifugal pumps.")]}
        return {"sound": True}
    assert "accepted range" in asyncio.run(av.check(spec, "Pump", call))["issue"]
    assert not asyncio.run(av.check(spec, "Pump", call, "efficiency 1.8"))["issue"]


def test_evidence_suits_the_section_role_and_names_its_place():
    assert not pr.suits("Advantages", "Pollution and soil degradation harmed farms.")
    assert pr.suits("Advantages", "Yields grew and incomes improved.")
    assert not pr.suits("Limitations", "Yields grew and incomes improved.")
    assert "Peru" in pr.official_issue("In 1990, forest area was 60.5% of land area [1].", official())


def test_one_of_two_repaired_paragraphs_keeps_the_last_citation():
    plan = plan_for(COPIED)
    plan["body"][0][2].append(["p", COPIED])
    inv = review.sections(plan, "caseStudy")
    targets = {}
    for f in pr.findings(plan, D, inv, sources(), None, set()):
        targets.setdefault(f["block"], []).append(f)
    seen = {}

    async def call(prompt, payload):
        if prompt == pr.REWRITE_PROMPT:
            seen.update(payload["paragraphs"])
            return {"changes": {k: REWORDED for k in payload["paragraphs"]}}
        return answer(payload)
    asyncio.run(pr.rewrite(plan, D, call, targets, sources(), None, set(), [], inv))
    assert [r.get("mustCite") for r in seen.values()] == [["[1]"], None]


def test_computed_reports_keep_literature_out_of_results():
    rows = [dict(id=f"{i}.0", requirement=h, heading=h, objective=h, sources=[1], example="")
            for i, h in enumerate(["Background", "Results"])]
    given = pr.allocate({"sections": rows, "analysis": {"type": "chain"}}, {"entries": ledger()})
    assert list(given) == ["0.0"] and len(given["0.0"]) == 2
    assert rx.clean_authors(["Department of Botany, Coast University", "Okafor*", "Reyes.", "J. K."]) == [
        "Okafor", "Reyes", "J. K."]


def test_objection_that_restates_the_same_formula_is_reviewed_again():
    spec = dict(type="chain", assumptions="Empirical relation.", inputs={
        "T": dict(value=20, unit="K", meaning="water temperature"),
        "a": dict(value=0.8, unit="1", meaning="empirical coefficient"),
        "b": dict(value=4, unit="K", meaning="empirical offset constant")}, steps=[
        dict(symbol="R", label="Reference temperature", expression="a * T + b", unit="K"),
        dict(symbol="Q", label="Doubled reference", expression="2 * R", unit="K")])
    assert av.restated_step(spec, "The formula is (0.8T + 4). The term is 4, not b.") == "R"
    assert av.restated_step(spec, "It is a * T + b; the step uses 0.8T instead of 16.") == "R"
    assert not av.restated_step(spec, "Use 0.8 * T + 6 instead of a * T + b.")
    assert not av.restated_step(spec, "The model ignores evaporation.")

    def run(reason, verdict):
        asked = []

        async def call(prompt, payload):
            asked.append(prompt)
            if prompt == av.CONFIRM_PROMPT:
                return verdict
            return {"sound": False, "problem": reason}
        return asyncio.run(av.check(spec, "Evaporation", call))["issue"], asked

    same = "The relation is R = 0.8 * T + 4, not a * T + b."
    assert not run(same, {"upheld": False})[0]
    assert run(same, {"upheld": True})[0] and run(same, {})[0]
    issue, asked = run("Evaporation is ignored.", {"upheld": False})
    assert issue and av.CONFIRM_PROMPT not in asked

    async def formula(prompt, payload):
        if prompt == av.CONFIRM_PROMPT:
            return {"upheld": False}
        if prompt == academic_plan.FORMULA_PROMPT:
            return {"results": [dict(symbol="R", correct=False, reason=same), dict(symbol="Q", correct=True)]}
        return {"results": [dict(symbol=s, low=None, high=None) for s in "RQ"]}
    assert asyncio.run(academic_plan.formula_check(spec, "Evaporation", formula)) == {"issue": ""}


def test_range_open_at_zero_still_bounds_an_input():
    spec = chain({"s": (50, "allowable stress"), "q": (2, "share")},
                 [("a", "Output", "s * q"), ("b", "Twice output", "2 * a")])

    async def call(prompt, payload):
        return {"results": [dict(symbol="s", low=0, high=20, basis="Code limit.")]}
    assert "accepted range" in asyncio.run(av.range_issue(spec, "Slab", call))
    assert rx.clean_authors(["National Institute of Botany"]) == ["National Institute of Botany"]


def test_unitless_table_values_need_evidence():
    rows = [["Crop", "Coefficient"], ["Rice", "1.35"], ["Maize", "0.62"]]
    src = {"1": {"passage": "The coefficient for rice is 1.35."}}
    assert pr.unsupported_cells(rows, {}, src, None) == ["0.62"]
    assert not pr.unsupported_cells(rows, {"notes": "maize 0.62"}, src, None)
    assert not pr.unsupported_cells([["Step", "Count"], ["A", "3"]], {}, src, None)
    extra = {"verifiedResults": [1], "variedCases": False}
    assert not pr._in_scope("overclaim", "H", extra, "Calculations indicate that the pump meets its pressure limit.")


def test_findings_in_author_voice_remain_available():
    passage = ("This paper examines harbour dredging in coastal ports. The findings demonstrate that regular "
               "dredging of the outer channel (ROC) kept fishing harbours open through winter storms. "
               "The study argues that harbour boards should share the cost of dredging equipment. "
               "Dredging costs rose by 12% between 2001 and 2009 in the northern ports.")
    src = {"1": dict(passage=passage, url="https://doi.org/10.1234/h", metadataStatus="verified")}
    assert not review.source_material({}, src)
    wide = [m["statement"] for m in review.source_material({}, src, widen=True)]
    assert wide[0].startswith("Regular dredging of the outer channel kept") and wide[1].startswith("Researchers argue")
    assert len(wide) == 2 and len(review.source_material({}, src, widen="figures")) == 3
    src["1"]["url"] = "https://doi.org/10.5281/zenodo.1"
    assert len(review.source_material({}, src, widen="figures")) == 2


def test_withdrawing_a_sentence_leaves_no_author_fragment():
    bad = "Okafor et al. (2019) proved that every harbour in the region silted up within one winter."
    text = "Tidal currents carry sand along the coast and deposit it where the flow slows near the harbour mouth. " + bad
    kept, gone = review.withdraw_unrepaired(text, [dict(category="unsupported claim", message="x", evidence=bad)], {})
    assert gone == [bad] and "Okafor" not in kept
    assert len(pr.sentences("This was shown by Okafor et al. Later work disagreed.")) == 2


def test_author_year_citations_resolve_by_surname():
    src = {"1": dict(authors=["Amara Okafor", "Li Wei"], year=2019), "2": dict(authors=["Novak", "Berg"], year=2021),
           "3": dict(authors=[], year=None, title="Helen R. Marsh, Coastal Engineering.")}
    assert review.named_citations("Dredging helps (Okafor et al., 2019).", src) == ["1"]
    assert review.named_citations("Dredging helps (Novak & Berg, 2021).", src) == ["2"]
    assert review.named_citations("Dredging helps (Marsh, n.d.).", src) == ["3"]
    assert review.named_citations("Okafor visited the port in 2019.", src) == []


def test_exact_restated_figures_regain_their_citation():
    from portal.pdf_engine.claim_recovery import verify_generated

    entry = dict(official()["1"], citation=1)
    paper = dict(citation=2, url="https://doi.org/10.1234/h", metadataStatus="verified", title="Dredging",
                 passage="Dredging costs rose by 12% in the northern fishing harbours after the storm.")
    contract = {"coherence": pr.VERSION, "researchExpansion": 3, "researchLedger": [entry, paper]}
    exact = "In 1990, forest area in Peru was 60.5% of land area."
    wrong = "In 2020, forest area in Peru was 60.5% of land area."
    study = "After the storm, dredging costs in the northern fishing harbours rose by 12%."
    plan = {"title": "Harbours", "abstract": [("p", exact)], "refs": [entry["url"], paper["url"]],
            "body": [["Trends", "", [("p", f"{exact} {study}")]], ["Conclusion", "", [("p", exact)]]]}
    pr.cite_restated_figures(plan, contract)
    assert plan["body"][0][2][0][1] == f"{exact[:-1]} [1]. {study[:-1]} [2]."
    assert plan["abstract"][0][1] == exact and plan["body"][1][2][0][1] == exact
    other = {"title": "Harbours", "body": [["Trends", "", [("p", wrong)]]]}
    pr.cite_restated_figures(other, contract)
    assert other["body"][0][2][0][1] == wrong
    plan["abstract"], plan["body"] = [], plan["body"][:1]

    async def call(*args):
        raise AssertionError("No recovery call is needed.")
    token = evidence.active.set(contract)
    try:
        asyncio.run(verify_generated(plan, "", "", [], "", call))
    finally:
        evidence.active.reset(token)
    assert pr.sentence_issue("In 1990, forest area in Peru was recorded.", official(), None)[0] == "unsupported claim"
    assert not pr.sentence_issue("In 1990, forest area in Peru was recorded at 60.5% [1].", official(), None)


def test_allocation_prefers_findings_over_procedure():
    assert pr.plain_statement("Third, silt narrowed the channel.") == "Silt narrowed the channel."
    passage = ("Various curves are developed for harbour dredging cost planning. "
               "Regular dredging keeps fishing harbours open through winter storms.")
    research = {"entries": [dict(citation=1, passage=passage, url="https://doi.org/10.1234/h")]}
    pre = {"sections": [dict(id="a", heading="Harbour dredging cost planning", requirement="", sources=[1])]}
    given = pr.allocate(pre, research)["a"]
    assert len(given) == 1 and given[0].startswith("Regular dredging")
    assert pr.dangling_reference(["Third, silt narrowed the channel."], 0)


def test_balance_does_not_offer_a_failed_statement_again():
    seen = []

    async def call(prompt, payload):
        seen.append([m["statement"] for m in payload["blocks"]["1.1"]["sourceMaterial"]])
        return {"additions": {"1.1": COPIED}}

    plan = plan_for("Cooperatives choose where mangrove seedlings go before the monsoon season begins.")
    asyncio.run(review.balance_pages(plan, D, call, {1: 30}, sources(), None))
    first = FIRST.split(". ")[0] + "."
    assert first in seen[0] and first not in seen[1] and seen[1]


def test_official_data_is_not_framed_as_a_study():
    text = "One study of forestry reported that forest area in Peru was 60.5% in 1990 [1]."
    assert "official statistical series" in pr.sentence_issue(text, official(), None)[1]
    assert not pr.sentence_issue("Forest area in Peru was 60.5% in 1990 [1].", official(), None)
