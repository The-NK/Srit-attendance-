"""Every blocking finding of claim_guards and consistency_guards recovers inside the real repair loop."""

import asyncio
import copy
import re

import pytest

from portal.pdf_engine import entailment, evidence, independent_review as review, paragraph_repair as pr
from tests.test_v15_grounded_repair import job
from tests.test_v15_preflight_mutations import (
    BODY, CLOSE, D, FAITHFUL, INTRO, PASSAGE, analysed, findings, graph, report, source,
)

MORE = ("Overflow weirs discharge surplus monsoon water away from foundations and into a soakaway pit filled "
        "with coarse gravel. Households inspect the outlet before each rainy season begins.")
SPARE = ("Tiled and metal roofs shed water quickly, whereas thatched surfaces retain moisture and release "
         "organic debris into the collected supply over the first hours of a storm.")
STEPS = ["Roof collection", "Leaf screening", "First flush diversion", "Cistern storage"]


def engine(fix=None, log=None):
    """A lenient judge and reviewer. ``fix`` maps a block to its repair; None echoes the block unchanged."""
    log = [] if log is None else log

    async def call(prompt, payload):
        if prompt == entailment.PROMPT:
            return {"results": [dict(id=c["id"], supported=True, evidence=[1], reason="") for c in payload["claims"]]}
        if prompt == pr.SUBSTANCE_PROMPT:
            return {"defects": []}
        if "paragraphs" in payload and "REPAIR" in prompt[:40]:
            log.append(payload)
            return {"changes": {k: (fix or (lambda v: v))(r["paragraph"]) for k, r in payload["paragraphs"].items()}}
        if prompt == review.REPAIR_PROMPT:
            log.append(payload)
            return {"changes": {k: (fix or (lambda v: v))(copy.deepcopy(v)) for k, v in payload["blocks"].items()}}
        if "statements" in payload:
            return {"results": [dict(id=s["id"], correct=True, reason="", figures=[]) for s in payload["statements"]]}
        if "snapshot" in payload:
            rows = {}
            for sid, section in payload["sections"].items():
                key = next(iter(section.get("statementIndex") or {}), None)
                block, value = next(iter(section["blocks"].items()))
                claim = dict(statement=key, basis="scope") if key else dict(
                    block=block, claim=value if isinstance(value, str) else value.get("caption") or value.get("title"),
                    basis="scope")
                rows[sid] = dict(verdict="pass", assessment="The section is coherent.", claims=[claim], findings=[])
            return {"snapshot": payload["snapshot"], "reviews": rows}
        return {"additions": {}}
    return call


def recover(plan, d=D, fix=None, log=None):
    with job():
        out, result = asyncio.run(review.enforce(plan, d, engine(fix, log), grounded=True))
    assert result["status"] == "passed"
    assert findings(out, d) == []
    return out, result


def text_of(plan):
    return " ".join(evidence.block_text(b) for _, _, bl in evidence.blocks(plan) for b in bl)


def swap(old, new):
    return lambda v: v.replace(old, new) if isinstance(v, str) else v


def test_clean_report_passes_untouched():
    out, result = recover(report(MORE))
    assert result["history"] == [] and MORE in text_of(out)


# ------------------------------------------------------------------ claim guards

@pytest.mark.parametrize("passage,good,bad", [
    ("The pilot scheme served 4.2 million households in the basin.",
     "In the basin, 4.2 million households were served by the pilot scheme [1].",
     "In the basin, 4.2 billion households were served by the pilot scheme [1]."),
    (PASSAGE, FAITHFUL, FAITHFUL.replace("2016", "2019")),
    ("Sand filtration reduces turbidity in stored rainwater during the dry season.",
     "During the dry season, sand filtration reduces turbidity in stored rainwater [1].",
     "During the dry season, sand filtration increases turbidity in stored rainwater [1]."),
    ("Shaded cisterns may limit algal growth in stored rainwater over summer.",
     "Over summer, shaded cisterns might limit algal growth in stored rainwater [1].",
     "Over summer, shaded cisterns definitely limit algal growth in stored rainwater [1]."),
    ("These measures reduce energy consumption in buildings, save resources and reduce pollution.",
     "These engineering measures reduce energy consumption in buildings and reduce pollution [1].",
     "These engineering measures increase energy consumption in buildings and reduce pollution [1]."),
    ("Sand filtration removes suspended sediment from harvested rainwater.",
     "Sand filtration can remove suspended sediment from harvested rainwater [1].",
     "Sand filtration cannot remove suspended sediment from harvested rainwater [1]."),
], ids=["quantity", "year", "direction", "certainty", "clause direction", "negation"])
def test_claim_guard_findings_are_rewritten(passage, good, bad):
    log = []
    plan = report(f"{MORE} {bad}", ledger=[source(1, passage)])
    out, result = recover(plan, fix=swap(bad, good), log=log)
    assert good in text_of(out) and bad not in text_of(out)
    assert result["history"][0]["findings"][0]["category"] == "unsupported claim"
    assert any(bad in r.get("mustRemove", []) for p in log for r in p.get("paragraphs", {}).values())


# ------------------------------------------------------------------ consistency guards

def fig(caption="Path of rainwater collection."):
    return ["fig", "flow", caption, list(STEPS)]


PROPOSED = dict(D, notes="This is a proposed experiment. No measurements have been collected.")
COUNTED = dict(D, notes="I counted 42 households using cisterns in my village.")
WEAK = "Charcoal filtration may reduce turbidity of stored monsoon runoff inside household cisterns."
TABLE = ["table", [["Item", "Cost"], ["Gutters", "1200"], ["Screens", "450"], ["Cistern", "6000"],
                   ["Total", "7750"]], [0.5, 0.5], "Component costs"]
ZERO_TABLE = ["table", [["Item", "Ratio"], ["Gutters", "12 / 0 = 3"], ["Screens", "8 / 4 = 2"],
                        ["Cistern", "9 / 3 = 3"]], [0.5, 0.5], "Component ratios"]

CASES = {
    "zero division": (lambda: report(f"{MORE} The ratio is 12 / 0 = 3."), D, "arithmetic"),
    "zero division equation": (lambda: report(MORE, ["eq", "12 / 0 = 3"]), D, "arithmetic"),
    "zero division cell": (lambda: report(MORE, copy.deepcopy(ZERO_TABLE)), D, "arithmetic"),
    "percent change": (lambda: report(f"{MORE} Demand grew from 200 to 250, an increase of 50%."), D, "arithmetic"),
    "table total": (lambda: report(MORE, copy.deepcopy(TABLE)), D, "arithmetic"),
    "dangling figure": (lambda: report(f"{MORE} Figure 1 traces collection. Figure 3 details the overflow weir.",
                                       fig()), D, "cross-reference"),
    "dangling only figure": (lambda: report(f"{MORE} Figure 3 details the overflow weir."), D, "cross-reference"),
    "computed caption": (lambda: analysed(f"{MORE} Figure 1 traces the path.",
                                          fig("Experimentally measured path of harvested rainwater.")),
                         D, "unsupported claim"),
    "proposed caption": (lambda: report(f"{MORE} Figure 1 traces the trial.",
                                        fig("Measured outcomes of the charcoal filter trial.")),
                         PROPOSED, "proposed work"),
    "proposed conclusion": (lambda: report(MORE, close="The results confirm that charcoal filters lower turbidity "
                                                       "in stored water. " + CLOSE), PROPOSED, "proposed work"),
    "student figure": (lambda: report(f"{MORE} The student notes report 57 households using cisterns in the "
                                      "village."), COUNTED, "unsupported claim"),
    "overstated conclusion": (lambda: report(f"{MORE} {WEAK}", close="Charcoal filtration conclusively reduces "
                              "turbidity of stored monsoon runoff inside household cisterns. " + CLOSE),
                              D, "overstated conclusion"),
}


@pytest.mark.parametrize("name", CASES)
def test_consistency_findings_recover_without_model_help(name):
    build, d, category = CASES[name]
    plan = build()
    assert category in {f["category"] for f in findings(plan, d)}
    out, _ = recover(plan, d)
    assert INTRO in text_of(out) and BODY in text_of(out)


def test_repairs_keep_the_supported_content():
    out, _ = recover(CASES["percent change"][0]())
    assert "Demand grew from 200 to 250." in text_of(out)
    out, _ = recover(CASES["table total"][0]())
    rows = next(b[1] for _, _, bl in evidence.blocks(out) for b in bl if b[0] == "table")
    assert [r[0] for r in rows] == ["Item", "Gutters", "Screens", "Cistern"]
    out, _ = recover(CASES["overstated conclusion"][0]())
    assert "Charcoal filtration may reduce turbidity" in out["body"][-1][2][0][1]
    out, _ = recover(CASES["proposed conclusion"][0](), PROPOSED)
    assert "The results would confirm" in text_of(out)


def test_defect_introduced_by_a_rewrite_is_repaired():
    bad = FAITHFUL.replace("2016", "2019")
    plan = report(f"{MORE} {bad}", ledger=[source(1, PASSAGE)])
    out, _ = recover(plan, fix=swap(bad, FAITHFUL + " Demand grew from 200 to 250, an increase of 50%."))
    assert "50%" not in text_of(out)


def test_lone_defective_paragraph_goes_to_the_rewriter():
    bad = ("The ratio of gutter width to downpipe width used by local builders along the coast for houses with "
           "wide tiled eaves is 12 / 0 = 3.")
    good = ("Local builders along the coast match gutter width to downpipe width so that heavy showers drain "
            "without spilling over the eaves onto the walls below.")
    log = []
    plan = report()
    plan["body"][1][2] = [["p", bad]]
    out, _ = recover(plan, fix=swap(bad, good), log=log)
    assert good in text_of(out)
    assert any("zero" in " ".join(r["problems"]) for p in log for r in p.get("paragraphs", {}).values())


def test_rewriter_is_told_when_a_candidate_repeats_the_defect():
    bad = ("The ratio of gutter width to downpipe width used by local builders along the coast for houses with "
           "wide tiled eaves is 12 / 0 = 3.")
    again = ("Builders near the shore still compute the gutter ratio for wide eaves as 9 / 0 = 4 whenever they "
             "fit new downpipes to older houses.")
    good = ("Local builders along the coast match gutter width to downpipe width so that heavy showers drain "
            "without spilling over the eaves onto the walls below.")
    answers, log = iter([again]), []
    plan = report()
    plan["body"][1][2] = [["p", bad]]
    out, _ = recover(plan, fix=lambda v: next(answers, good), log=log)
    assert good in text_of(out)
    assert any("zero" in r.get("previousAttemptRejected", "") for p in log for r in p.get("paragraphs", {}).values())


# ------------------------------------------------------------------ diagrams and order

@pytest.mark.parametrize("caption,prose", [
    ("Runoff path from catchment roof to storage cistern.", MORE),
    ("Components of the harvesting layout.", MORE + " The gutter channel feeds into the storage cistern."),
])
def test_reversed_edge_is_turned_around(caption, prose):
    plan = report(f"{prose} Figure 1 traces the layout.", ["fig", "architecture", caption, graph(True)])
    assert "diagram semantics" in {f["category"] for f in findings(plan)}
    out, _ = recover(plan)
    edges = next(b[3]["edges"] for _, _, bl in evidence.blocks(out) for b in bl if b[0] == "fig")
    assert [(e["from"], e["to"]) for e in edges] == [("n0", "n1"), ("n1", "n2")]


def test_swapped_chapters_are_put_back():
    plan = report(MORE)
    plan["academicPlan"]["sections"] = [dict(page=0, chapter="Conclusion"), dict(page=2, chapter="Introduction")]
    plan["body"][0], plan["body"][2] = plan["body"][2], plan["body"][0]
    assert "section order" in {f["category"] for f in findings(plan)}
    out, _ = recover(plan)
    assert [p[0] for p in out["body"]] == ["1. Introduction", "2. Collection design", "3. Conclusion"]
    assert [s["page"] for s in out["academicPlan"]["sections"]] == [2, 0]


def test_reordering_renumbers_figures_and_keeps_references_last():
    plan = report(f"{MORE} Figure 2 traces collection.", fig())
    plan["body"] = [["Conclusion", "", [["p", CLOSE + " Figure 1 traces overflow."], fig("Path of surplus overflow.")]],
                    ["Introduction", "", [["p", INTRO]]],
                    ["Collection design", "", [*plan["body"][1][2], ["h", "References"],
                                               ["ref", "[1]", "Mehta (2020). Roofs.", ""]]]]
    from portal.pdf_engine import guard_repair
    assert guard_repair.reorder(plan)
    assert [p[0] for p in plan["body"]] == ["Introduction", "Collection design", "Conclusion"]
    assert plan["body"][-1][2][-1][0] == "ref"
    assert "Figure 1 traces collection" in text_of(plan) and "Figure 2 traces overflow" in text_of(plan)


def test_conclusion_numbered_first_is_moved_last():
    plan = report(MORE)
    plan["body"][0], plan["body"][2] = plan["body"][2], plan["body"][0]
    for n, page in enumerate(plan["body"], 1):
        page[0] = f"{n}. {page[0].split('. ', 1)[1]}"
    out, _ = recover(plan)
    assert [p[0] for p in out["body"]] == ["1. Introduction", "2. Collection design", "3. Conclusion"]


def test_misnumbered_chapters_are_renumbered_in_place():
    plan = report(MORE)
    plan["body"][1][0] = "5. Collection design"
    plan["body"][1][2] += [["h", "5.1 Overflow"], ["p", SPARE]]
    out, _ = recover(plan)
    assert [p[0] for p in out["body"]] == ["1. Introduction", "2. Collection design", "3. Conclusion"]
    assert re.search(r"2\.1 Overflow", str(out["body"][1][2]))


# ------------------------------------------------------------------ polarity guards

@pytest.mark.parametrize("claim,quote", [
    ("These measures increase energy consumption in buildings and reduce pollution [1].",
     "These measures reduce energy consumption in buildings, save resources and reduce pollution."),
    ("Sand filtration cannot remove suspended sediment from harvested rainwater [1].",
     "Sand filtration removes suspended sediment from harvested rainwater."),
    ("Sand filtration removes suspended sediment from harvested rainwater [1].",
     "Sand filtration does not remove suspended sediment from harvested rainwater."),
])
def test_polarity_reversals_are_refused(claim, quote):
    from portal.pdf_engine import claim_guards as cg
    assert cg.reversed_direction(claim, quote) or cg.flipped_negation(claim, quote)


@pytest.mark.parametrize("claim,quote", [
    ("Base isolation increases the natural period and reduces storey shear [1].",
     "Base isolation reduces storey shear while increasing the natural period."),
    ("Sand filtration not only removes suspended sediment but also clears debris [1].",
     "Sand filtration removes suspended sediment and clears debris."),
    ("Sand filtration does not remove dissolved salts from harvested rainwater [1].",
     "Sand filtration removes suspended sediment from harvested rainwater."),
    ("The study examined whether sand filtration removes suspended sediment [1].",
     "Sand filtration does not remove suspended sediment."),
])
def test_faithful_polarity_is_accepted(claim, quote):
    from portal.pdf_engine import claim_guards as cg
    assert not (cg.reversed_direction(claim, quote) or cg.flipped_negation(claim, quote))
