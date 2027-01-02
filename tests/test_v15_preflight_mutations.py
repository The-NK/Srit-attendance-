"""Independent single-defect mutations of the academic checks (matrix EVID, UNIT, GRAPH, USER, MUTATE).

Every expectation is derived by hand from arithmetic or from the fixture's own source text.
Each case runs the unmutated control, the mutation (which must be refused for its specific reason)
and a corrected control. Cases named ``model_`` depend on a model reviewer: only the plumbing that
carries the payload and the verdict is verified here.
"""

import asyncio
import copy
import re
from fractions import Fraction

import pytest

from portal.pdf_engine import (
    analysis_chain, analysis_validity, bibliography, claim_recovery, content_recovery,
    diagram_semantics as ds, entailment, evidence, finding_ledger as fl, independent_review as review,
    paragraph_repair as pr, provenance, reliability, research_ledger, review_integrity as ri, semantic_v9,
)
from portal.pdf_engine.academic_plan import RecoverableAcademicError
from portal.pdf_engine.quality_gate import check_inline_arithmetic
from tests.test_v15_grounded_repair import job as _job


@pytest.fixture
def job():
    with _job() as held:
        yield held

POLICY = {"coherence": pr.VERSION, "entailment": entailment.VERSION, "reliability": reliability.VERSION}
D = dict(kind="caseStudy", input="Rooftop rainwater harvesting", notes="")


def source(n, passage, **extra):
    return dict(dict(citation=n, title=f"Harvesting study {n} by author{n}", authors=[f"Author{'abcdefg'[n]}"],
                     year=2021, url=f"https://doi.org/10.5555/harvest.{n}", doi=f"10.5555/harvest.{n}",
                     metadataStatus="verified", evidenceScope="abstract only", passage=passage), **extra)


INTRO = ("Rooftop harvesting collects precipitation from impermeable roof surfaces and routes it through gutters "
         "towards a storage cistern beside the building. Designers size each component around local rainfall.")
BODY = ("Gutters carry runoff along the eaves towards a downpipe, where a leaf screen intercepts twigs before "
        "water enters the cistern. Regular cleaning keeps the screen open during monsoon storms.")
CLOSE = ("Harvesting works best when roof area, gutter capacity and cistern volume are matched to seasonal "
         "rainfall, and when households maintain screens and first-flush diverters throughout the year.")


def report(*middle, ledger=(), heading="2. Collection design", close=CLOSE, spec=None, d=D):
    contract = dict(POLICY, academicVersion=15, topic=d["input"], kind=d["kind"], disciplines=["quantitative"],
                    researchLedger=[copy.deepcopy(e) for e in ledger])
    if spec:
        contract["analysisSpec"] = spec
    return dict(title="Rooftop rainwater harvesting", abstract=[], numericEvidence=[],
                academicPlan=dict(disciplines=["quantitative"], method="Descriptive design review."),
                refs=[f"{e['title']}. {e['url']}" for e in ledger],
                evidenceContract=evidence.seal(contract),
                body=[["1. Introduction", "", [["p", INTRO]]],
                      [heading, "", [["p", BODY], *[list(b) if not isinstance(b, str) else ["p", b] for b in middle]]],
                      ["3. Conclusion", "", [["p", close]]]])


def findings(plan, d=D):
    contract, sources, analysis = review.source_evidence(plan, d)
    with entailment.scope(contract), reliability.scope(contract):
        return review._blocking(review.deterministic(plan, d, sources, analysis))


def reasons(plan, d=D):
    return " || ".join(f"{f['category']}: {f['message']}" for f in findings(plan, d))


def clean(plan, d=D):
    assert reasons(plan, d) == ""


def refused(plan, pattern, d=D):
    found = reasons(plan, d)
    assert re.search(pattern, found, re.I), f"expected /{pattern}/, got: {found or 'NO FINDING (survivor)'}"


def judge(claim, passage, supported=True, reason="", **extra):
    """Run the entailment check with a scripted judge. Returns (verdict, payload)."""
    src = {"1": source(1, passage, **extra)}
    seen = []

    async def call(prompt, payload):
        seen.append((prompt, payload))
        return {"results": [dict(id=c["id"], supported=supported, evidence=[1] if supported else [],
                                 reason=reason) for c in payload["claims"]]}

    async def go():
        with entailment.scope(POLICY):
            await entailment.judge([claim], src, call, D["input"])
            return entailment.verdict(claim, src["1"])
    return asyncio.run(go()), seen


def accepted(claim, passage):
    verdict, _ = judge(claim, passage)
    assert verdict and verdict["ok"], verdict


def rejected(claim, passage, pattern):
    """The judge is lenient on purpose, so only a deterministic guard can refuse."""
    verdict, _ = judge(claim, passage)
    assert verdict and not verdict["ok"], f"survivor: {claim}"
    assert re.search(pattern, verdict["reason"], re.I), verdict["reason"]


def verify(plan, notes="", teaching=""):
    token = evidence.active.set(evidence.trusted(plan.get("evidenceContract")))
    try:
        provenance.verify_claims(plan, notes, teaching)
    finally:
        evidence.active.reset(token)
    return plan


def test_control_report_is_clean():
    clean(report())
    verify(report())
    assert evidence.integrity_issues(report(), D) == []


# ------------------------------------------------------------------ EVID: meaning

PASSAGE = ("Installing first-flush diverters reduced sediment contamination in rooftop cisterns across rural "
           "households surveyed in 2016.")
FAITHFUL = "Across rural households in 2016, sediment contamination in rooftop cisterns fell after first-flush diverters were installed [1]."


def test_evid_faithful_paraphrase_passes():
    accepted(FAITHFUL, PASSAGE)


def test_evid_swapped_source_is_rejected_by_lexical_fallback():
    other = source(2, "Turbine blades in offshore wind farms suffer leading-edge erosion from salt spray.")
    assert review.supporting_passage_quote(FAITHFUL, source(1, PASSAGE))
    assert review.supporting_passage_quote(FAITHFUL, other) == ""
    plan = report(FAITHFUL.replace("[1]", "[2]"), "Salt spray erodes the leading edge of offshore turbine blades [1].",
                  ledger=[source(1, PASSAGE), other])
    refused(plan, r"unsupported claim: The passage of source \[2\] does not establish")


@pytest.mark.parametrize("name,claim,rule", [
    ("causality", "Sediment contamination in rooftop cisterns reduced the installation of first-flush diverters [1].",
     "cause and effect"),
    ("population", "First-flush diverters reduced sediment contamination in cisterns of urban factories [1].",
     "the group studied"),
    ("comparator", "First-flush diverters outperformed ultraviolet lamps at reducing sediment in cisterns [1].",
     "reverses a direction, a comparison"),
    ("uncertainty", "First-flush diverters certainly eliminate sediment contamination in rooftop cisterns [1].",
     "turns a possibility"),
])
def test_evid_model_reversals_reach_the_judge_and_its_refusal_binds(name, claim, rule):
    verdict, seen = judge(claim, PASSAGE, supported=False, reason=f"{name} differs from the source")
    prompt, payload = seen[0]
    assert rule in prompt
    assert payload["claims"][0]["claim"] == claim.replace(" [1]", "")
    assert payload["sources"]["1"]["sentences"]["1"] == PASSAGE
    assert verdict == dict(ok=False, reason=f"{name} differs from the source")
    accepted(FAITHFUL, PASSAGE)


def test_evid_model_refusal_blocks_review_validation():
    claim = "First-flush diverters increased sediment contamination in rooftop cisterns [1]."
    src = {"1": source(1, PASSAGE)}
    section = dict(id="s2.0", page=3, section="Design", chapter="Design", blocks={"2.1": claim})
    row = dict(verdict="pass", assessment="Looks supported.", findings=[],
               claims=[dict(block="2.1", claim=claim, basis="published", citation="1", quote=PASSAGE)])

    async def call(prompt, payload):
        return {"results": [dict(id=c["id"], supported=False, evidence=[], reason="The source reports a reduction.")
                            for c in payload["claims"]]}

    async def go():
        with entailment.scope(POLICY):
            await entailment.judge([claim], src, call)
            return review._validate_reviews({"reviews": {"s2.0": row}}, {"s2.0": section}, src, D, None)
    out, errors = asyncio.run(go())
    assert not errors and out["s2.0"]["verdict"] == "fail"
    assert out["s2.0"]["findings"][0]["message"] == review._UNESTABLISHED


def test_evid_reversed_polarity_with_same_words():
    passage = "Sand filtration reduces turbidity in stored rainwater during the dry season."
    accepted("During the dry season, sand filtration reduces turbidity in stored rainwater [1].", passage)
    rejected("Sand filtration increases turbidity in stored rainwater during the dry season [1].", passage,
             r"opposite direction")
    accepted("Turbidity in stored rainwater is lowered by sand filtration during the dry season [1].", passage)


def test_evid_changed_date():
    rejected(FAITHFUL.replace("2016", "2019"), PASSAGE, r"year 2019")
    accepted(FAITHFUL, PASSAGE)


def test_evid_possibility_turned_into_certainty():
    passage = "Shaded cisterns may limit algal growth in stored rainwater over summer."
    accepted("Over summer, shaded cisterns might limit algal growth in stored rainwater [1].", passage)
    rejected("Shaded cisterns definitely limit algal growth in stored rainwater over summer [1].", passage,
             r"certainty")
    rejected("Shaded cisterns always limit algal growth in stored rainwater over summer [1].", passage, r"always")


def test_evid_scope_widened_from_proposal_to_practice():
    passage = "We propose a float-actuated diverter for separating the initial runoff from tiled roofs."
    accepted("The authors propose a float-actuated diverter that separates initial runoff from tiled roofs [1].", passage)
    rejected("Float-actuated diverters are widely used for separating initial runoff from tiled roofs [1].", passage,
             r"established practice")


def test_evid_changed_scope_invalidates_saved_verdict(job):
    calls = []

    async def call(prompt, payload):
        calls.append(payload["sources"]["1"]["scope"])
        return {"results": [dict(id="c0", supported=True, evidence=[1], reason="")]}

    def run(scope):
        asyncio.run(_judged(call, {"1": source(1, PASSAGE, evidenceScope=scope)}, FAITHFUL))
    run("abstract only")
    run("abstract only")
    run("abstract and open-access full-text excerpts")
    assert calls == ["abstract only", "abstract and open-access full-text excerpts"]


async def _judged(call, src, claim):
    with entailment.scope(POLICY):
        await entailment.judge([claim], src, call, "topic")
        return entailment.verdict(claim, src["1"])


@pytest.mark.parametrize("good,bad", [
    ("The cistern balance changed by 12 litres over the dry week [1].",
     "The cistern balance changed by -12 litres over the dry week [1]."),
    ("Overflow occurs when the fill ratio p > 0.8 in the cistern [1].",
     "Overflow occurs when the fill ratio p < 0.8 in the cistern [1]."),
])
def test_evid_symbol_only_change_needs_a_new_verdict(good, bad):
    passage = "The cistern balance changed by 12 litres over the dry week and overflow occurs when fill ratio p > 0.8."
    src, asked = {"1": source(1, passage)}, []

    async def call(prompt, payload):
        asked.append(payload["claims"][0]["claim"])
        return {"results": [dict(id="c0", supported=len(asked) == 1, evidence=[1], reason="symbol differs")]}

    async def go():
        with entailment.scope(POLICY):
            await entailment.judge([good], src, call)
            assert entailment.verdict(bad, src["1"]) is None, "survivor: old approval reused"
            await entailment.judge([bad], src, call)
            return entailment.verdict(good, src["1"]), entailment.verdict(bad, src["1"])
    first, second = asyncio.run(go())
    assert first["ok"] and not second["ok"] and len(asked) == 2


@pytest.mark.parametrize("answer", [
    {"results": []},
    {"results": [dict(id="c9", supported=True, evidence=[1])]},
    {"results": [dict(id="c0", supported=True, evidence=[1]), dict(id="c0", supported=False, evidence=[])]},
    {"results": [dict(id="c0", supported=True, evidence=[])]},
])
def test_evid_incomplete_conflicting_or_misaddressed_judgement_fails_closed(answer):
    async def call(prompt, payload):
        return answer
    with pytest.raises(RecoverableAcademicError, match="citation support check is incomplete"):
        asyncio.run(_judged(call, {"1": source(1, PASSAGE)}, FAITHFUL))


def test_evid_invented_quotation_is_unsupported():
    src = {"1": source(1, PASSAGE)}
    section = dict(id="s2.0", page=3, section="Design", chapter="Design", blocks={"2.1": FAITHFUL})

    def run(quote):
        row = dict(verdict="pass", assessment="Checked the citation.", findings=[],
                   claims=[dict(block="2.1", claim=FAITHFUL, basis="published", citation="1", quote=quote)])
        return review._validate_reviews({"reviews": {"s2.0": row}}, {"s2.0": section}, src, D, None)[0]["s2.0"]
    assert run(PASSAGE)["verdict"] == "pass"
    bad = run("Diverters were proven to purify all cistern water everywhere.")
    assert bad["findings"][0]["message"] == review._UNESTABLISHED


# ------------------------------------------------------------------ UNIT: cited quantities

def test_unit_changed_number():
    passage = "Coated roofs delivered 37% more runoff than bare concrete roofs."
    accepted("Compared with bare concrete roofs, coated roofs delivered 37% more runoff [1].", passage)
    rejected("Compared with bare concrete roofs, coated roofs delivered 47% more runoff [1].", passage,
             r"number in the claim is absent")


@pytest.mark.parametrize("passage,good,bad,why", [
    ("The storage tank held a reserve of 450 kg of filter gravel.",
     "A reserve of 450 kg of filter gravel sat in the storage tank [1].",
     "A reserve of 450 km of filter gravel sat in the storage tank [1].", r"unit"),
    ("The pilot scheme served 4.2 million households in the basin.",
     "In the basin, 4.2 million households were served by the pilot scheme [1].",
     "In the basin, 4.2 billion households were served by the pilot scheme [1].", r"scale"),
    ("Installing each diverter cost 85 USD for participating farms.",
     "Participating farms paid 85 USD to install each diverter [1].",
     "Participating farms paid 85 INR to install each diverter [1].", r"currency"),
    ("The mean change in stored volume was -6.5 litres per household.",
     "Stored volume changed by -6.5 litres per household on average [1].",
     "Stored volume changed by 6.5 litres per household on average [1].", r"sign"),
    ("Household adoption rose by 8 percentage points after the subsidy.",
     "After the subsidy, household adoption rose by 8 percentage points [1].",
     "After the subsidy, household adoption rose by 8% [1].", r"percentage points"),
    ("The contamination rate was 14 cases per 1000 households in the district.",
     "In the district the contamination rate was 14 cases per 1000 households [1].",
     "In the district the contamination rate was 14 cases per 100 households [1].", r"absent|denominator"),
    ("The contamination rate was 14 cases per million households in the district.",
     "In the district the contamination rate was 14 cases per million households [1].",
     "In the district the contamination rate was 14 cases per thousand households [1].", r"denominator"),
])
def test_unit_right_number_wrong_meaning(passage, good, bad, why):
    accepted(good, passage)
    rejected(bad, passage, why)
    accepted(good, passage)


def test_unit_valid_conversion_of_cited_value_passes():
    passage = "The outlet pipe of the cistern had a length of 2.5 m along the wall."
    accepted("Along the wall the cistern outlet pipe had a length of 250 cm [1].", passage)
    rejected("Along the wall the cistern outlet pipe had a length of 25 cm [1].", passage, r"absent")


def test_unit_valid_conversion_of_supplied_value_passes():
    notes = "The pump draws 1500 W and the riser is 2.4 m long."
    verify(report("The riser measures 240 cm."), notes)
    verify(report("The pump draws 1.5 kW."), notes)
    with pytest.raises(provenance.UnsupportedQuantity, match="Unsupported quantity 15 kw"):
        verify(report("The pump draws 15 kW."), notes)


def test_unit_official_series_population_and_date():
    src = {"1": source(1, "In 2015, rural water access in Kenya was 52.1 %. In 2020, rural water access in Kenya was 58.4 %.",
                       evidenceScope="official statistical series", url="https://data.worldbank.org/indicator/X")}
    good = "Rural water access in Kenya was 52.1 % in 2015 [1]."
    assert pr.official_issue(good, src) == ""
    assert "describes Kenya" in pr.official_issue(good.replace("Kenya", "Ghana"), src)
    assert "belongs to 2015" in pr.official_issue(good.replace("2015", "2020"), src)


def test_unit_foreign_baseline():
    src = {"1": source(1, "Coated roofs delivered 37% more runoff than bare concrete roofs.")}
    good = "Coated roofs delivered 37% more runoff than bare concrete roofs in one trial [1]."
    bad = "Coated roofs delivered 37% more runoff compared with our baseline design [1]."
    assert review._claim_scope_issue(good, src, False, {"type": "chain"}, "") is None
    assert "relative to this report's own case" in review._claim_scope_issue(bad, src, False, {"type": "chain"}, "")[1]


# ------------------------------------------------------------------ UNIT: arithmetic

@pytest.mark.parametrize("good,bad", [
    ("12.5 × 4 = 50", "12.5 × 4 = 55"),
    ("3 - 8 = -5", "3 - 8 = 5"),
    ("2 × 3 = 6", "2 × 3 = -6"),
    ("2^10 = 1024", "2^10 = 1000"),
    ("0.0003 × 0.002 = 0.0000006", "0.0003 × 0.002 = 0.0000009"),
    ("3 × 1.5e-6 = 4.5e-6", "3 × 1.5e-6 = 4.5e-5"),
    ("10 / 3 = 3.33", "10 / 3 = 3.34"),
    ("(0.1 + 0.2) × 10 = 3", "(0.1 + 0.2) × 10 = 3.1"),
])
def test_unit_inline_arithmetic(good, bad):
    assert check_inline_arithmetic(f"The result is {good}.") == []
    assert any("Arithmetic mismatch" in e for e in check_inline_arithmetic(f"The result is {bad}."))


def test_unit_zero_denominator_inline():
    assert check_inline_arithmetic("The ratio is 12 / 4 = 3.") == []
    refused(report("The ratio is 12 / 0 = 3."), r"arithmetic: .*zero")
    clean(report("The ratio is 12 / 4 = 3."))


@pytest.mark.parametrize("good,bad,why", [
    ("Adoption rose from 40% to 50%, an increase of 10 percentage points.",
     "Adoption rose from 40% to 50%, an increase of 25 percentage points.", r"percentage points"),
    ("Adoption rose from 40% to 50%, a relative increase of 25%.",
     "Adoption rose from 40% to 50%, a relative increase of 10%.", r"relative"),
    ("Demand grew from 200 to 250, an increase of 25%.",
     "Demand grew from 200 to 250, an increase of 50%.", r"25%"),
    ("Losses fell from 80 to 60, a decrease of 25%.",
     "Losses fell from 80 to 60, an increase of 25%.", r"decrease"),
])
def test_unit_percent_change_recomputed(good, bad, why):
    d = dict(D, notes="Recorded adoption was 40% and later 50%.")
    clean(report(good), d)
    refused(report(bad), r"arithmetic: .*" + why, d)
    clean(report(good), d)


def chain(expression="area * depth", unit="m^3", **inputs):
    base = {"area": {"value": 120, "unit": "m^2", "meaning": "catchment roof area"},
            "depth": {"value": 750, "unit": "mm", "meaning": "annual rainfall depth"}}
    base.update(inputs)
    return {"type": "chain", "assumptions": "All rainfall on the roof reaches storage.", "inputs": base,
            "steps": [{"symbol": "vol", "label": "Harvested volume", "expression": expression, "unit": unit}]}


def test_unit_chain_recomputed_independently():
    expected = Fraction(120) * Fraction(750, 1000)  # 90 m^3
    assert analysis_chain.solve(chain())["steps"][0]["value"] == pytest.approx(float(expected))
    assert analysis_chain.solve(chain(unit="L"))["steps"][0]["value"] == pytest.approx(float(expected * 1000))


@pytest.mark.parametrize("spec,why", [
    (chain(unit="kg"), r"Incompatible units"),
    (chain("area * depth / 1000"), r"applied twice|Incompatible units"),
    (chain("area * depth * factor"), r"Undefined analysis variable factor"),
    (chain("area * depth / zero", zero={"value": 0, "unit": "1", "meaning": "divisor"}),
     r"ZeroDivisionError|finite"),
    (chain("vol * 2"), r"Undefined analysis variable vol"),
    (dict(chain(cap={"value": 50, "unit": "m^3", "meaning": "cistern capacity"}),
          checks=[{"label": "Fits cistern", "left": "vol", "right": "cap", "relation": "<="}]),
     r"consistency check failed: Fits cistern"),
])
def test_unit_invalid_chain_is_refused(spec, why):
    with pytest.raises(ValueError, match=why):
        analysis_chain.solve(spec)


def test_unit_circular_check_text_is_refused():
    result = dict(analysis_chain.solve(chain()), checks=["vol = area * depth"])
    assert "no independent verification" in analysis_validity.issue(result)


def test_unit_circular_check_is_refused():
    # Solved output keeps only the label of an '=' check, so planning judges the specification.
    from tests.test_v15_code_alignment import validate

    good = chain(tank={"value": 100, "unit": "m^3", "meaning": "cistern capacity"})
    good["steps"].append({"symbol": "spare", "label": "Spare cistern volume", "expression": "tank - vol",
                          "unit": "m^3"})
    spec = dict(good, checks=[{"label": "Volume balance", "left": "vol", "right": "area * depth", "relation": "="}])
    assert analysis_chain.solve(spec)["checks"] == ["Volume balance"]
    with pytest.raises(ValueError, match="no independent verification"):
        validate(STATELESS, spec)
    assert validate(STATELESS, good)["analysis"]["steps"][0]["value"] == pytest.approx(90)
    fixed = dict(good, checks=[{"label": "Fits cistern", "left": "vol", "right": "tank", "relation": "<="}])
    assert validate(STATELESS, fixed)["analysis"]["checks"]


STATELESS = "def volume(area, depth):\n    return area * depth\nassert volume(120, 0.75) == 90\nassert volume(0, 2) == 0"


def test_unit_computed_record_needs_grounded_inputs():
    notes = "Side lengths are 12 m and 3 m."

    def plan(derivation, value, unit="m"):
        p = report(f"The combined length is {value} {unit}.")
        p["numericEvidence"] = [dict(basis="computed", derivation=derivation, value=value, unit=unit)]
        return p
    verify(plan("12 + 3", 15), notes)
    with pytest.raises(ValueError, match="does not reproduce"):
        verify(plan("12 + 3", 16), notes)
    with pytest.raises(ValueError, match="inputs must be supplied"):
        verify(plan("12 + 7", 19), notes)
    with pytest.raises(ValueError, match="changes units"):
        verify(plan("12 + 3", 15, "kg"), notes)
    with pytest.raises(ValueError, match="does not reproduce"):
        verify(plan("12 / 0", 15), notes)


def analysed(*extra, close=CLOSE):
    spec = chain()
    result = analysis_chain.solve(spec)
    table = ["table", result["table"]["rows"], [0.4, 0.3, 0.3], result["table"]["title"]]
    return report(*result["paragraphs"], table, *extra, spec=spec, close=close)


def test_unit_mutated_verified_value_and_rounding():
    spec = chain(depth={"value": 733, "unit": "mm", "meaning": "annual rainfall depth"})
    result = analysis_chain.solve(spec)  # 87.96
    assert analysis_chain.misrounded_values("The harvested volume is 88.0 cubic metres.", result) == []
    assert analysis_chain.misrounded_values("The harvested volume is 87.9 cubic metres.", result)[0]["rounded"] == "88.0"
    plan = analysed()
    clean(plan)
    bad = copy.deepcopy(plan)
    cell = bad["body"][1][2][-1][1]
    bad["body"][1][2][-1][1] = [[c.replace("90", "95") for c in row] for row in cell]
    refused(bad, r"missing analysis")


# ------------------------------------------------------------------ status of evidence

def test_computed_value_cannot_become_measured():
    verify(analysed("The calculation gives a harvested volume of 90 m^3."))
    with pytest.raises(provenance.UnsupportedMeasurement, match="documented method"):
        verify(analysed("The harvested volume measured at the outlet was 90 m^3."))
    with pytest.raises(provenance.UnsupportedMeasurement, match="documented method"):
        verify(analysed(["fig", "flow", "Measured harvested volume of 90 m^3.", ["Roof", "Gutter", "Cistern"]]))


def test_computed_caption_cannot_claim_observation():
    fig = ["fig", "flow", "Calculated path of harvested rainwater.", ["Roof surface", "Gutter", "Cistern"]]
    clean(analysed("Figure 1 traces the path.", fig))
    bad = ["fig", "flow", "Experimentally measured path of harvested rainwater.", fig[3]]
    refused(analysed("Figure 1 traces the path.", bad), r"unsupported claim: .*computed")


def test_proposed_test_cannot_become_observed():
    d = dict(D, notes="This is a proposed experiment. No measurements have been collected.")
    good = "Results would show whether charcoal filters lower turbidity in stored water."
    clean(report(good, heading="2. Results"), d)
    refused(report("Results show that charcoal filters lower turbidity in stored water.", heading="2. Results"),
            r"proposed work", d)
    refused(report(close="The results confirm that charcoal filters lower turbidity in stored water. " + CLOSE),
            r"proposed work", d)
    fig = ["fig", "flow", "Measured outcomes of the charcoal filter trial.", ["Intake", "Charcoal bed", "Outlet"]]
    refused(report("Figure 1 traces the trial.", fig), r"proposed work", d)


def test_relabelling_as_illustrative_does_not_rescue_a_conclusion():
    refused(report("The illustrative design guarantees complete safety for every household."), r"absolute claim")
    refused(report("An illustrative sensitivity analysis shows that gutter slope dominates overflow."),
            r"unsupported calculation")
    refused(report("The illustrative design is safe under every storm."), r"safety claim")


# ------------------------------------------------------------------ USER

NOTES = "Method: float gauge readings each morning. Dataset: one household cistern. Results: water depth 1.8 m."
UD = dict(D, notes=NOTES)
OWN = "We measured a water depth of 1.8 m."


def test_user_observation_stays_attributed_and_invented_one_fails():
    d = dict(D, notes=NOTES + " " + OWN)
    plan = verify(report(OWN), d["notes"])
    assert plan["quantitySources"] == [dict(value="1.8", unit="m", source="draft notes")]
    assert evidence.integrity_issues(plan, d) == []
    with pytest.raises(provenance.UnsupportedMeasurement):
        verify(report(OWN + " We measured a second water depth of 2.6 m."), d["notes"])
    forged = report(OWN)
    forged["numericEvidence"] = [dict(basis="measured", value=2.6, unit="m")]
    with pytest.raises(provenance.ModelMeasurement, match="not authorized"):
        verify(forged, d["notes"])


def _user_review(text, d):
    section = dict(id="s2.0", page=3, section="Design", chapter="Design", blocks={"2.1": text})
    row = dict(verdict="pass", assessment="Checked the supplied data.", findings=[],
               claims=[dict(block="2.1", claim=text, basis="user-supplied")])
    return review._validate_reviews({"reviews": {"s2.0": row}}, {"s2.0": section}, {}, d, None)[0]["s2.0"]


def test_user_generator_added_count_is_not_laundered():
    d = dict(D, notes="I counted 42 households using cisterns in my village.")
    good = "The student notes report 42 households using cisterns in the village."
    bad = "The student notes report 57 households using cisterns in the village."
    assert _user_review(good, d)["verdict"] == "pass"
    out = _user_review(bad, d)
    assert out["verdict"] == "fail" and "57" in out["findings"][0]["message"]
    assert _user_review(good, D)["findings"][0]["message"] == review._STUDENT_DATA_MESSAGE
    clean(report(good), d)
    refused(report(bad), r"unsupported claim: .*57", d)


def test_user_recovery_keeps_supplied_and_removes_invented():
    notes = "The riser is 2.4 m long."
    keep = "The supplied notes give a riser length of 2.4 m."
    plan = report(f"{keep} A side branch extends another 7.5 m.")

    async def call(prompt, payload):
        return {"replacements": ["A side branch extends beyond the riser."]}
    asyncio.run(claim_recovery.verify_generated(plan, notes, "", [], "", call))
    text = plan["body"][1][2][1][1]
    assert keep in text and "7.5" not in text
    verify(plan, notes)


def test_user_omitted_optional_references_are_not_an_error():
    contract = evidence.build_contract(dict(D, userRefs=[]))
    assert contract["sources"] == [] and contract["input"] == "topic only"
    assert "stay optional" in evidence.prompt_contract(contract)["rules"]
    assert not claim_recovery.requires_own_data(D["input"])


# ------------------------------------------------------------------ GRAPH

def graph(reverse=False):
    labels = ["Catchment roof", "Gutter channel", "Storage cistern"]
    edges = [{"from": "n0", "to": "n1", "type": "flow"}, {"from": "n1", "to": "n2", "type": "flow"}]
    if reverse:
        edges[1] = {"from": "n2", "to": "n1", "type": "flow"}
    return {"nodes": [{"id": f"n{i}", "label": x} for i, x in enumerate(labels)], "edges": edges}


def test_graph_reversed_arrow_against_caption():
    cap = "Runoff path from catchment roof to storage cistern."
    assert ds.diagram_issues("architecture", graph(), cap) == []
    assert "runs the other way" in ds.diagram_issue("architecture", graph(True), cap)


def test_graph_reversed_arrow_against_prose():
    cap = "Components of the harvesting layout."
    prose = "The gutter channel feeds into the storage cistern."
    assert ds.diagram_issues("architecture", graph(), cap, "", "", prose) == []
    assert re.search(r"opposite|other way|revers", ds.diagram_issue("architecture", graph(True), cap, "", "", prose))


def test_graph_caption_mutation_is_repaired_and_rechecked():
    steps = ["Roof collection", "Leaf screening", "First flush diversion", "Cistern storage"]
    good = ["fig", "flow", "Four stages of rainwater collection.", steps]
    clean(report("Figure 1 traces collection.", good))
    plan = report("Figure 1 traces collection.", ["fig", "flow", "Five stages of rainwater collection.", steps])
    refused(plan, r'diagram semantics: The caption mentions "Five stages"')
    assert review.settle_diagrams(plan, D, set()) == ["2.2"]
    assert plan["body"][1][2][2][2] == good[2]
    clean(plan)


def test_graph_wrong_figure_number_is_repaired():
    fig = ["fig", "flow", "Path of rainwater collection.", ["Roof collection", "Leaf screening", "Cistern storage"]]
    plan = report("Figure 4 traces collection.", fig)
    refused(plan, r"figure reference")
    assert review.repair_local_defects(plan, findings(plan), set(), "caseStudy")
    assert content_recovery.missing_figure_references(plan) == []


def test_graph_dangling_figure_number():
    fig = ["fig", "flow", "Path of rainwater collection.", ["Roof collection", "Leaf screening", "Cistern storage"]]
    clean(report("Figure 1 traces collection.", fig))
    refused(report("Figure 1 traces collection. Figure 3 details the overflow weir.", fig),
            r"cross-reference: .*Figure 3")


def test_graph_generic_diagram_cannot_replace_technical_figure():
    semantic_v9.figure_contract("flow", ("fig", "flow", "Path.", ["Roof", "Gutter", "Cistern"]))
    with pytest.raises(ValueError, match="Generic stages"):
        semantic_v9.figure_contract("flow", ("fig", "flow", "Path.", ["Input", "Process", "Output"]))
    with pytest.raises(ValueError, match="required er"):
        semantic_v9.figure_contract("er", ("fig", "flow", "Path.", ["Roof", "Gutter", "Cistern"]))


def test_graph_plotted_scale():
    prose = "North 12 m, South 18 m, East 25 m."
    chart = dict(title="Riser length (m)", unit="m", basis="computed",
                 dataExplanation="Lengths taken from the supplied site notes.",
                 bars=[["North", 12], ["South", 18], ["East", 25]])
    provenance.check_chart(chart, prose, prose)
    scaled = dict(chart, bars=[[k, v * 100] for k, v in chart["bars"]])
    with pytest.raises(ValueError, match="exact value and unit"):
        provenance.check_chart(scaled, prose, prose)
    with pytest.raises(ValueError, match="common unit"):
        provenance.check_chart(dict(chart, unit="km"), prose, prose)


def test_graph_table_total():
    d = dict(D, notes="Gutters 1200, screens 450, cistern 6000, total 7650, alternative 7750.")

    def table(total):
        return ["table", [["Item", "Cost"], ["Gutters", "1200"], ["Screens", "450"], ["Cistern", "6000"],
                          ["Total", total]], [0.5, 0.5], "Component costs"]
    assert 1200 + 450 + 6000 == 7650
    clean(report(table("7650")), d)
    refused(report(table("7750")), r"arithmetic: .*7650", d)
    clean(report(table("7,650")), d)


# ------------------------------------------------------------------ references

def test_reference_id_out_of_range():
    plan = report(FAITHFUL, ledger=[source(1, PASSAGE)])
    clean(plan)
    refused(report(FAITHFUL.replace("[1]", "[7]"), ledger=[source(1, PASSAGE)]), r"citation: Citation \[7\] has no")


def test_reference_distinct_editions_stay_distinct():
    a = dict(title="Design of small rainwater harvesting systems", authors=["R. Mehta"], year=2004, doi="10.1002/9780470000001")
    b = dict(a, year=2018, doi="10.1002/9781119000002")
    assert bibliography.same_work(a, dict(a, title="Another rendering"))
    assert not bibliography.same_work(a, b)
    c = dict(title="Design of small rainwater harvesting systems, second edition", authors=["R. Mehta"])
    assert not bibliography.same_work(c, dict(c, title=c["title"].replace("second", "third")))


def test_reference_renumbering_rebinds_citations():
    entries = [source(i, f"Passage {i}.", title=t, authors=[f"Writer{t[:3]}"]) for i, t in
               enumerate(["Gutter hydraulics on tiled roofs", "Sediment traps", "Cistern sizing under monsoon rain"], 1)]
    research = dict(entries=entries, sources=[(e["title"], e["url"]) for e in entries])
    plan = dict(sections=[dict(sources=[1, 3]), dict(sources=[2, 3])], rejectedSources=[2],
                sourceUse=[dict(citation=3, relevant=True)])
    out, moved = research_ledger.remove_rejected(research, plan, "caseStudy")
    assert [(e["citation"], e["title"]) for e in out["entries"]] == [(1, entries[0]["title"]), (2, entries[2]["title"])]
    assert [s["sources"] for s in moved["sections"]] == [[1, 2], [2]] and moved["sourceUse"][0]["citation"] == 2


# ------------------------------------------------------------------ structure and conclusion

def test_conclusion_cannot_contradict_the_model():
    clean(analysed(close="Increasing catchment roof area increases harvested volume. " + CLOSE))
    refused(analysed(close="Increasing catchment roof area decreases harvested volume. " + CLOSE),
            r"opposite of what the sentence claims")


def test_conclusion_cannot_strengthen_a_weaker_finding():
    weak = "Charcoal filtration may reduce turbidity of stored monsoon runoff inside household cisterns."
    clean(report(weak, close="Charcoal filtration may reduce turbidity of stored monsoon runoff. " + CLOSE))
    refused(report(weak, close="Charcoal filtration conclusively reduces turbidity of stored monsoon runoff "
                               "inside household cisterns. " + CLOSE), r"overstated conclusion")


def test_section_order():
    plan = report()
    plan["body"][0], plan["body"][2] = plan["body"][2], plan["body"][0]
    refused(plan, r"section order")
    plan["body"][0], plan["body"][2] = plan["body"][2], plan["body"][0]
    clean(plan)


def test_duplicate_section_purpose():
    refused(report(BODY), r"repetition")


# ------------------------------------------------------------------ review revision

def _reviewer(log, tamper=None):
    async def call(prompt, payload):
        log.append(payload)
        rows = {}
        for sid, section in payload["sections"].items():
            key = next(iter(section.get("statementIndex") or {}), None)
            block = next(iter(section["blocks"]))
            claim = dict(statement=key, basis="scope") if key else dict(
                block=block, claim=section["blocks"][block], basis="scope")
            rows[sid] = dict(verdict="pass", assessment="The section is coherent.", claims=[claim], findings=[])
        answer = {"snapshot": payload["snapshot"], "reviews": rows}
        return tamper(answer) if tamper else answer
    return call


def _run_review(plan, call, d=D):
    contract = evidence.trusted(plan["evidenceContract"])

    async def go():
        with entailment.scope(contract), reliability.scope(contract):
            return await review.review_sections(plan, d, call)
    return asyncio.run(go())


def test_review_stale_revision_is_refused():
    saved, log = {}, []
    _run_review(report(), _reviewer(log, lambda a: saved.setdefault("a", copy.deepcopy(a))))

    async def stale(prompt, payload):
        return copy.deepcopy(saved["a"])
    changed = report("Overflow weirs discharge surplus water away from foundations.")
    with pytest.raises(RecoverableAcademicError, match=ri.STALE):
        _run_review(changed, stale)
    assert all(r["verdict"] == "pass" for r in _run_review(changed, _reviewer([])).values())


@pytest.mark.parametrize("tamper,why", [
    (lambda r: r.update(verdict="fail"), ri.CONFLICT),
    (lambda r: r.update(claims=[]), "no claim was reviewed"),
    (lambda r: r.update(claims=[dict(statement="9.9#1", basis="scope")]), "unknown report statement"),
    (lambda r: r.update(verdict="fail", findings=[dict(block="2.0", severity="major", message="Wrong.", evidence="")]),
     "finding has no evidence"),
    (lambda r: r.update(verdict="fail", findings=[dict(block="7.1", severity="major", message="Wrong.", evidence="x")]),
     "another section"),
])
def test_review_invalid_responses(tamper, why):
    view = {"s2.0": review.sections(report(), "caseStudy")["s2.0"]}
    row = dict(verdict="pass", assessment="The section is coherent.", findings=[],
               claims=[dict(statement="2.0#1", basis="scope")])
    assert review._validate_reviews({"reviews": {"s2.0": row}}, view, {}, D, None)[1] == []
    tamper(row)
    out, errors = review._validate_reviews({"reviews": {"s2.0": row}}, view, {}, D, None)
    assert not out and why in errors[0]


def test_review_cache_is_bound_to_inputs(job, monkeypatch):
    log = []
    plan = report()
    _run_review(plan, _reviewer(log))
    _run_review(plan, _reviewer(log))
    assert len(log) == 1
    _run_review(plan, _reviewer(log), dict(D, notes="New site notes."))
    assert len(log) == 2
    _run_review(report(ledger=[source(1, PASSAGE)]), _reviewer(log))
    assert len(log) == 3
    monkeypatch.setattr(review, "REVIEW_PROMPT", review.REVIEW_PROMPT + "\nRevised criterion.")
    _run_review(plan, _reviewer(log))
    assert len(log) == 4


def test_review_open_finding_survives_retry_and_records_closure():
    bad = "Overflow weirs draw surplus water upward into the gutters."
    view = review.sections(report(bad), "caseStudy")
    ledger = fl.Ledger("preflight")
    ledger.reconcile(view, {"review": [review._finding(view["s2.0"], "2.1", "technical error", "major",
                                                       "Gravity flow is reversed.", bad)]})
    added, _ = ledger.reconcile(view, {"review": []})
    assert [f["message"] for f in added] == ["Gravity flow is reversed."]
    fixed = review.sections(report("Overflow weirs discharge surplus water away from foundations."), "caseStudy")
    assert ledger.reconcile(fixed, {"review": []})[0] == []
    assert ledger.summary()["resolved"] == {"content changed": 1}


def test_model_conclusion_contradiction_plumbing():
    plan = report(close="Cisterns should be omitted from every harvesting layout. " + CLOSE)
    seen = []

    async def call(prompt, payload):
        seen.append(payload)
        return {"defects": [dict(block="3.0", kind="contradiction", evidence="Cisterns should be omitted",
                                 reason="Contradicts the body, which relies on cisterns.")]}
    out = asyncio.run(pr.substance_findings(plan, D, call, set(), None))
    assert {b["block"] for b in seen[0]["report"]} == {"1.0", "2.0", "3.0"}
    assert out[0]["category"] == "technical error" and "Contradicts" in out[0]["message"]


# ------------------------------------------------------------------ dependency map

def test_claim_map_ids_survive_reordering_and_track_evidence():
    from portal.pdf_engine import claim_map

    plan = analysed(FAITHFUL, ["fig", "flow", "Path of rainwater.", ["Roof", "Gutter", "Cistern"]])
    contract = dict(evidence.trusted(plan["evidenceContract"]), researchLedger=[source(1, PASSAGE)])
    contract.pop("signature", None)
    plan.update(evidenceContract=evidence.seal(contract), refs=[f"Harvesting study 1 by author1. https://doi.org/10.5555/harvest.1"])

    async def call(prompt, payload):
        return {"results": [dict(id=c["id"], supported=True, evidence=[1]) for c in payload["claims"]]}

    async def go():
        with entailment.scope(POLICY):
            sources = review.source_evidence(plan, D)[1]
            await entailment.judge([FAITHFUL], sources, call)
            return entailment.sealed(plan, sources)
    record = {"citationVerdicts": asyncio.run(go())}
    first = claim_map.build(plan, D, record)
    kinds = {row["kind"] for row in first["dependencies"].values()}
    assert {"source", "computed"} <= kinds
    src = next(k for k, row in first["dependencies"].items() if row["kind"] == "source")
    (cid,) = claim_map.dependents(first, src)
    assert first["claims"][cid]["verifiers"][0] == dict(verifier="entailment", ok=True, quote=PASSAGE)

    moved = copy.deepcopy(plan)
    moved["body"].insert(1, ["2. Site", "", [["p", BODY]]])
    second = claim_map.build(moved, D, record)
    assert second["claims"][cid]["location"] != first["claims"][cid]["location"]
    assert claim_map.invalidated(first, second) == []

    contract["researchLedger"] = [source(1, PASSAGE, evidenceScope="archival text excerpts")]
    changed = dict(plan, evidenceContract=evidence.seal(contract))
    assert claim_map.invalidated(first, claim_map.build(changed, D, record)) == [cid]


# ------------------------------------------------------------------ precision controls

@pytest.mark.parametrize("text", [
    "Output rose from 200 to 250 over five years, an increase of 4.6% per year.",
    "Adoption rose from 40% to 50%, an increase of 10%.",
    "The share fell from 12.4% to 10.1%, a drop of 2.3 percentage points.",
])
def test_precision_valid_changes_pass(text):
    from portal.pdf_engine import consistency_guards
    assert consistency_guards.change_issue(text) == ""


def test_precision_non_additive_totals_pass():
    from portal.pdf_engine import consistency_guards
    rows = [["Group", "Efficiency (%)"], ["A", "80%"], ["B", "90%"], ["Total", "85%"]]
    assert consistency_guards.total_issue(rows) == ""
    rows = [["Group", "Share"], ["A", "33.3%"], ["B", "33.3%"], ["C", "33.3%"], ["Total", "100%"]]
    assert consistency_guards.total_issue(rows) == ""


@pytest.mark.parametrize("claim,quote", [
    ("Losses fell by 6.5 litres per household [1].", "The mean change in stored volume was -6.5 litres per household."),
    ("Rao (2021) found that sand filtration reduces turbidity [1].", "In 2016 sand filtration reduced turbidity."),
    ("Sand filtration increases water clarity in stored rainwater during the dry season [1].",
     "Sand filtration reduces turbidity and improves clarity in stored rainwater during the dry season."),
    ("The scheme served 4,200,000 households [1].", "The scheme served 4.2 million households."),
])
def test_precision_faithful_restatements_pass(claim, quote):
    accepted(claim, quote)