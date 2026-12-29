"""Claims stay within what the analysis and the cited passages cover, and repairs converge."""

import asyncio
from unittest.mock import patch

from portal.pdf_engine import analysis_chain, checkpoints, evidence, independent_review as review
from tests.test_v15_grounded_repair import BAD, D, GOOD, TARIFF, answer, job, rail_plan, sources
from tests.test_v15_quantitative_requirements import WALL, WALL_COMPARED

TOPIC = "Pump scheduling for municipal reservoirs"
PUMP = {"1": {"title": "Adaptive pumping", "passage": (
    "In a simulated three-reservoir network, the adaptive controller reduces pumping energy by 17.4% "
    "compared with the fixed schedule. Reservoir levels stayed within their operating limits."
)}}


def scope(sentence, src=PUMP, analysis=None, interpretive=False):
    return review._claim_scope_issue(sentence, src, interpretive, analysis, TOPIC)


def test_a_limit_check_or_ratio_is_not_a_sensitivity_analysis():
    single = dict(WALL, steps=WALL["steps"] + [
        {"symbol": "r", "label": "Flux ratio", "expression": "q / qMax", "unit": "1"},
    ], inputs=dict(WALL["inputs"], qMax={"value": 20, "unit": "W/m^2", "meaning": "maximum heat flux"}))
    result = analysis_chain.solve(single)
    assert analysis_chain.has_comparison(result) and not analysis_chain.has_sensitivity(result)
    assert analysis_chain.has_sensitivity(analysis_chain.solve(WALL_COMPARED))
    plan = {"title": "Wall conduction", "abstract": [], "body": [("Analysis", "", [
        ("h", "2.1 Sensitivity of Heat Loss"),
        ("p", "Sensitivity analysis shows that thicker insulation lowers the heat flux through the wall."),
    ])]}
    d = dict(input="Wall conduction", kind="caseStudy", notes="")
    found = {f["category"] for f in review.deterministic(plan, d, {}, result)}
    assert {"unsupported calculation", "heading mismatch"} <= found
    found = {f["category"] for f in review.deterministic(plan, d, {}, analysis_chain.solve(WALL_COMPARED))}
    assert not found & {"unsupported calculation", "heading mismatch"}


def test_a_unit_in_the_symbol_column_becomes_its_quantity():
    plan = {"units": [["L", "m", "insulation thickness"], ["W/m²", "watts per square metre", "heat flow"]]}
    result = analysis_chain.solve(WALL)
    plan["units"][1][0] = analysis_chain.display_unit(analysis_chain._unit("W/m^2")[1])
    analysis_chain.align_unit_rows(plan, result)
    assert plan["units"][1][0] == "q" and plan["units"][1][2] == "Heat flux"


def test_saved_diagrams_are_redrawn_after_an_engine_change():
    class Canvas:
        def __init__(self):
            self.drawn = []

        def stringWidth(self, *args):
            return 1

        def drawString(self, x, y, text):
            self.drawn.append(text)

    with job() as saved:
        saved.put("diagrams[" + checkpoints.digest((("pump",), {})) + "]", [("drawString", (0, 0, "DATA"), {})])
        canvas = Canvas()
        checkpoints.diagram(lambda c, name: c.drawString(0, 0, "Data"))(canvas, "pump")
        checkpoints.diagram(lambda c, name: c.drawString(0, 0, "unused"))(canvas, "pump")
        assert canvas.drawn == ["Data", "Data"]
        with patch.object(checkpoints, "_renderer", "next"):
            checkpoints.diagram(lambda c, name: c.drawString(0, 0, "Signals"))(canvas, "pump")
        assert canvas.drawn[-1] == "Signals"


def test_every_cited_sentence_needs_support():
    assert scope("The adaptive controller reduces pumping energy compared with the fixed schedule [1].") is None
    assert scope("Operators replaced corroded valves throughout the northern district [1].")[0] == "unsupported claim"
    assert review._UNSUPPORTED_REVIEW.search("Source 2 does not discuss valve corrosion.")


def test_overreaching_claims_are_flagged():
    analysis = analysis_chain.solve(WALL)
    assert scope("The controller ensures that the supply network remains operational during outages.")
    assert scope("The controller is designed to help the supply network remain operational.") is None
    assert scope("Soft mounts lengthen the natural period of the frame beyond the dominant frequency range.")[0] == "technical error"
    assert scope("Soft mounts lengthen the natural period of the frame beyond the dominant period of the excitation.") is None
    assert scope("Recent studies show that adaptive pumping halves maintenance spending.", analysis=analysis)
    assert scope("The adaptive controller reduces pumping energy by 17.4% compared to this fixed baseline [1].", analysis=analysis)
    assert scope("In that simulation the adaptive controller reduces pumping energy by 17.4% compared with the fixed schedule [1].", analysis=analysis) is None


def test_an_official_share_written_with_a_percent_sign_needs_an_official_passage():
    assert review.unverified_national_figure("Public procurement covered 64% of the barley crop [1].", PUMP)
    assert review.unverified_national_figure("Public procurement covered 64 percent of the barley crop [1].", PUMP)


def test_a_cited_aim_keeps_the_aim_without_its_citation():
    aim = "This report aims to trace how indentured labourers from Punjab laid the track [1]."
    assert "citation placement" in {f["category"] for f in review.deterministic(rail_plan(aim + " " + GOOD), D, sources(), None)}

    async def call(prompt, payload):
        assert prompt != review.REPAIR_PROMPT
        return answer(payload)

    with job():
        plan, _ = asyncio.run(review.enforce(rail_plan(aim + " " + GOOD), D, call, grounded=True))
    assert aim.replace(" [1]", "") in plan["body"][0][2][1][1]


def test_repair_does_not_reintroduce_failing_material():
    weak = "Harbour cranes were electrified by municipal engineers [1]."
    text, dropped = review.screen_repair(GOOD + " " + BAD, f"{GOOD} {weak}", sources(), D["input"], [BAD])
    assert text == GOOD and dropped == [weak]
    assert review.screen_repair(GOOD, f"{GOOD} {TARIFF}", sources(), D["input"], [], [TARIFF]) == (GOOD, [TARIFF])
    assert review._removable({"category": "citation mismatch"}) and not review._removable({"category": "missing analysis"})


def test_described_arithmetic_and_adverbs_are_not_false_dependencies():
    circuit = analysis_chain.solve({
        "type": "chain", "assumptions": "Ohmic conductor at constant temperature.",
        "inputs": {"V": {"value": 12, "unit": "V", "meaning": "applied voltage"},
                   "R": {"value": 4, "unit": "ohm", "meaning": "conductor resistance"}},
        "steps": [{"symbol": "I", "label": "current", "expression": "V / R", "unit": "A"},
                  {"symbol": "Z", "label": "impedance", "expression": "V / I", "unit": "ohm"}],
    })
    assert analysis_chain.unsupported_attribution(
        "The impedance is determined by taking the ratio of the applied voltage to the current.", circuit) is None
    assert analysis_chain.unsupported_attribution("The impedance is determined by the applied voltage.", circuit)
    assert analysis_chain.undeclared_parameter_claim("Variations in applied voltage directly alter the current.", circuit) is None
    assert "humidity" in analysis_chain.undeclared_parameter_claim("Variations in humidity directly alter the current.", circuit)


def test_a_planned_protocol_is_not_a_method_mismatch():
    plan = rail_plan(GOOD + " A monitoring protocol is proposed with the independent variable set by the researcher.")
    plan["academicPlan"]["method"] = "Interpretive reading applied to an experimental design."
    assert "method mismatch" not in {f["category"] for f in review.deterministic(plan, D, sources(), None)}


def test_a_section_reference_is_not_a_misrounded_value():
    result = analysis_chain.solve(WALL)
    assert analysis_chain.misrounded_values("As shown in Section 8.2, the heat flux is 8.0 W/m².", result) == []
    assert analysis_chain.misrounded_values("The heat flux is 8.2 W/m².", result)


def test_repair_is_not_offered_rejected_figures_or_fragments():
    passage = "Harbour dues rose (HPA); 12,000 boats left the coast; catches fell (Coastal Board studies)."
    src = {"1": {"url": "https://doi.org/10.5281/zenodo.1", "passage": passage}}
    assert "12,000" not in review.repair_sources(src)["1"]["passage"]
    assert "12,000" in src["1"]["passage"]
    assert review._whole_sentences("The harbour was planned by A.B. Okoro in the dry season. Trade grew.")[0].endswith("season.")
    assert review._removable({"category": "academic content", "message": "This repeats block 2.1."})
    assert not review._removable({"category": "academic content", "message": "The section lacks a method."})


def test_conclusions_and_calculated_reports_are_balanced_by_reasoning():
    assert review._COMPARATIVE_CLAIM.search("Sensitivity evaluations revealed that thickness dominates.")
    seen = []

    async def call(prompt, payload):
        seen.append(payload["blocks"])
        return {"additions": {"3.1": TARIFF}}

    with job():
        plan = rail_plan(GOOD)
        assert asyncio.run(review.balance_pages(plan, D, call, {3: 30}, sources(), None)) == plan
        asyncio.run(review.balance_pages(plan, D, call, {1: 30}, sources(), analysis_chain.solve(WALL)))
    assert all(not row["sourceMaterial"] for blocks in seen for row in blocks.values())


def test_a_digression_leaves_with_the_rest_of_its_source():
    keep = "Access to the line shaped where traders settled and which crops reached distant buyers."
    aside = "African farmers walked produce to distant depots because feeder roads were scarce [2]."
    original = f"{keep} {TARIFF} {aside}"
    finding = dict(category="unrelated material", evidence=TARIFF, message="Off topic.")
    assert review.drop_digression(original, f"{keep} {aside}", [finding], sources()) == (keep, [aside])
    assert review.drop_digression(original, original, [finding], sources()) == (original, [])


def test_combining_unlike_quantities_is_not_a_sensitivity_analysis():
    chain = {"type": "chain", "steps": [
        {"symbol": "Q", "label": "flow", "expression": "A * v", "unit": "m^3/s"},
        {"symbol": "H", "label": "head", "expression": "h / 2", "unit": "m"},
        {"symbol": "k", "label": "index", "expression": "Q / H", "unit": "m^2/s"},
    ]}
    assert not analysis_chain.has_sensitivity(chain)
    chain["steps"] += [{"symbol": "Q2", "label": "outlet", "expression": "B + 1", "unit": "m^3/s"},
                       {"symbol": "e", "label": "gap", "expression": "Q - Q2", "unit": "m^3/s"}]
    assert analysis_chain.has_sensitivity(chain)


def test_lost_limitations_are_developed_again():
    plan = rail_plan(GOOD)
    limit = "The steady conduction assumption limits this model, which cannot describe transient heating."
    contract = dict(evidence.trusted(plan["evidenceContract"]), disciplines=["quantitative"],
                    requirements={"limitations": "Explain the limits of the model."})
    analysis = analysis_chain.solve(WALL)

    async def call(prompt, payload):
        if prompt == review.BALANCE_PROMPT:
            assert list(payload["blocks"]) == ["3.1"] and payload["undevelopedRequirements"]
            return {"additions": {"3.1": limit}}
        return answer(payload)

    async def fits(candidate):
        return candidate

    async def overflows(candidate):
        if limit in candidate["body"][2][2][1][1]:
            raise ValueError("Page overflow.")
        return candidate

    for rerender, expected in ((fits, True), (overflows, False)):
        with job() as saved, patch.object(review, "source_evidence", return_value=(contract, sources(), analysis)), \
                patch.object(evidence, "trusted", return_value=contract), \
                patch.object(review, "deterministic", return_value=[]):
            review.record_passed(saved, review.content_digest(plan), plan, "origin")
            done, result = asyncio.run(review.enforce(plan, D, call, rerender=rerender, grounded=True))
        assert result["status"] == "passed" and (limit in done["body"][2][2][1][1]) is expected


def test_an_accepted_correction_is_resumed():
    with job() as saved:
        original, accepted = rail_plan(), rail_plan(GOOD)
        review.record_passed(saved, review.content_digest(accepted), accepted, review.content_digest(original))
        assert review.review_input(original, saved)["body"][0][2][1][1] == GOOD
        other = rail_plan(TARIFF)
        assert review.review_input(other, saved) is other
