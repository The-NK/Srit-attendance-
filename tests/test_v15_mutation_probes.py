"""The 21 variant mutations that once survived, and corrected controls for the mapped classes.

Each probe runs a valid control and requires the variant to be refused for its own reason.
The original exploratory probe scripts were not kept; these rebuild each recorded variant.
"""

import copy
import json
import re

import pytest

from portal.pdf_engine import (academic, academic_plan, claim_guards as cg, code_boundaries,
                               consistency_guards as kg, diagram_semantics as ds, guard_repair as gr,
                               quality_gate, review_integrity as ri)
from portal.pdf_engine.academic_plan import RecoverableAcademicError
from tests.test_v15_guard_repair import MORE, WEAK, fig
from tests.test_v15_mutation_survivors_code import far, nest
from tests.test_v15_preflight_mutation_map import (BREAKER, STALE, VOLUME, audit, costs, load, pdf,
                                                   store)  # noqa: F401
from tests.test_v15_preflight_mutations import (BODY, CLOSE, FAITHFUL, INTRO, PASSAGE, _reviewer, _run_review,
                                                accepted, analysed, clean, graph, reasons, rejected, report,
                                                source, verify)

KEPT = r"needs \d+ events to leave state 'CLOSED' at first, but only 1 after recovering"


def code(s):
    return academic_plan.code_issue(s, None, planning=True)


def conflict(claim, quote):
    return cg.conflict(claim, quote, {"passage": quote})


def cited(group):
    return reasons(report(FAITHFUL.replace("[1]", group), ledger=[source(1, PASSAGE)]))


def caption(text):
    return reasons(analysed(f"{MORE} Figure 1 traces the path.", fig(text)))


def closing(word):
    return reasons(report(WEAK, close=f"Charcoal filtration {word} turbidity of stored monsoon runoff "
                                      f"inside household cisterns. {CLOSE}"))


def layout(*titles):
    plan = report()
    plan["body"] = [[t, "", [["p", x]]] for t, x in titles]
    return reasons(plan)


def raised(fn):
    try:
        fn()
    except (ValueError, LookupError, PermissionError, RecoverableAcademicError) as e:
        return str(e) or type(e).__name__
    return ""


def dangling():
    g = graph()
    g["edges"][1]["to"] = "n9"
    return g


def tagged(extra):
    def tamper(answer):
        for row in answer["reviews"].values():
            for c in row["claims"]:
                if "statement" in c:
                    c["statement"] += extra
        return answer
    return raised(lambda: _run_review(report(), _reviewer([], tamper)))


THIRD = ("Overflow weirs discharge surplus water away from the foundations of the building during heavy storms. "
         "A soakaway pit lined with gravel then lets that discharge infiltrate slowly into the subsoil.")
ROMAN = [("I. Introduction", INTRO), ("II. Collection design", BODY), ("III. Overflow handling", THIRD),
         ("IV. Conclusion", CLOSE)]

# (class, detector, expected reason, [(control, variant)])
PROBES = {
    "float counter": (code, KEPT, [tuple(s.replace("'n': 0}", "'n': 0.0}") for s in (BREAKER, STALE))]),
    "renamed forced state": (code, KEPT, [tuple(s.replace("'HALF'", "'READY'") for s in (BREAKER, STALE))]),
    "named total": (kg.total_issue, "adds up to 7650",
                    [(costs(x, "7650"), costs(x, "7750")) for x in ("Total cost", "Totals")]),
    "spelled value": (lambda s: reasons(analysed(s)), "verified analysis gives 90",
                      [("The harvested volume is 90 cubic metres.", "The harvested volume is 95 cubic metres.")]),
    "litres": (lambda s: reasons(analysed(s)), "verified analysis gives 90",
               [("The harvested volume is 90000 L.", "The harvested volume is 90 L."),
                ("The harvested volume is 90000 L.", "The harvested volume is 91 L.")]),
    "gallons": (lambda c: conflict(c, "The tank holds 450 litres."), "different unit",
                [("The tank holds 450 litres.", "The tank holds 450 gallons.")]),
    "grouped citation": (cited, r"Citation \[7\] has no", [("[1]", g) for g in ("[1-7]", "[1–7]", "[1; 7]")]),
    "citation in caption or cell": (lambda t: audit(pdf(x=60, text=t)), "no matching reference",
                                    [("Figure 1. Path of runoff [1].", "Figure 1. Path of runoff [7]."),
                                     ("Gutters [1]", "Gutters [7]")]),
    "presence assertion": (code, "only check that a result exists",
                           [(VOLUME + "assert volume(120, 0.75) == 90",
                             VOLUME + "assert volume(120, 0.75) is not None")]),
    "distant threshold": (code_boundaries.boundary_issue, KEPT, [(far(BREAKER), far(STALE))]),
    "nested counter": (code_boundaries.boundary_issue, KEPT, [(nest(BREAKER), nest(STALE))]),
    "markdown total": (lambda c: raised(lambda: quality_gate.check_clean(c, kind="caseStudy")),
                       "Invalid maths or placeholder", [("Total", "**Total**"), ("7750", "**7750**")]),
    "exact and negative total": (kg.total_issue, "adds up to 7650",
                                 [(costs("Total", "7650", "Cost (INR)"), costs("Total", "7651", "Cost (INR)")),
                                  (costs("Total", "7650"), costs("Total", "-7650"))]),
    "unknown endpoint": (lambda g: raised(lambda: academic.graph(g)), "Invalid node reference 'n9'",
                         [(graph(), dangling())]),
    "observation caption": (caption, "unsupported claim: .*computed",
                            [("Calculated path of harvested rainwater.", "Field observations of harvested rainwater."),
                             ("Calculated runoff in the design.", "Experimentally recorded runoff in the design.")]),
    "firm conclusion": (closing, "overstated conclusion",
                        [("may reduce", f"{w} reduces") for w in ("clearly", "always", "invariably")]),
    "roman order": (lambda t: layout(*t), "section order: .*follows chapter III",
                    [(ROMAN, [ROMAN[0], ROMAN[2], ROMAN[1], ROMAN[3]])]),
    "unnumbered order": (lambda t: layout(*t), "section order",
                         [([("Introduction", INTRO), ("Methodology", BODY), ("Conclusion", CLOSE)],
                           [("Introduction", INTRO), ("Conclusion", CLOSE), ("Methodology", BODY)]),
                          ([("Introduction", INTRO), ("Methodology", BODY), ("Conclusion", CLOSE)],
                           [("Methodology", BODY), ("Introduction", INTRO), ("Conclusion", CLOSE)])]),
    "second stale tag": (tagged, f"unknown report statement|{ri.STALE}", [("", " 2.0#1@deadbeef")]),
}


@pytest.mark.parametrize("name", PROBES)
def test_variant_probe(name):
    check, why, pairs = PROBES[name]
    for good, bad in pairs:
        assert check(good) == ""
        found = check(bad)
        assert re.search(why, found), f"{name}: {found or 'survived'}"


def test_probe_manifest_naming_another_render(store):  # noqa: F811
    meta, other = store(pdf()), store(pdf(), draft="draft-b")
    path, _ = load(meta)
    (path.parent / "meta.json").write_text(json.dumps(dict(meta, renderId=other["renderId"])), encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="not found or expired"):
        load(meta)


def test_probe_render_without_digest(store):  # noqa: F811
    meta = store(pdf())
    path, _ = load(meta)
    held = {k: v for k, v in meta.items() if k != "pdfSha256"}
    (path.parent / "meta.json").write_text(json.dumps(held), encoding="utf-8")
    path.write_bytes(pdf(text="Swapped content."))
    with pytest.raises(ValueError, match="could not be verified"):
        load(meta)


def test_all_variants_are_probed():
    assert len(PROBES) + 2 == 21


# ------------------------------------------------------------------ corrected controls

def test_corrected_verified_number():
    def plan(derivation, value):
        p = report(f"The combined length is {value} m.")
        p["numericEvidence"] = [dict(basis="computed", derivation=derivation, value=value, unit="m")]
        return p
    notes = "Side lengths are 12 m and 3 m and 4 m."
    with pytest.raises(ValueError, match="The evidence calculation does not reproduce its result."):
        verify(plan("12 + 3", 16), notes)
    verify(plan("12 + 4", 16), notes)


def test_corrected_cited_passage_and_reference():
    other = source(2, "Turbine blades in offshore wind farms suffer leading-edge erosion from salt spray.")
    ledger = [source(1, PASSAGE), other]
    assert "The passage of source [2] does not establish this statement." in reasons(
        report(FAITHFUL.replace("[1]", "[2]"), ledger=ledger))
    wind = "Salt spray causes leading-edge erosion of turbine blades in offshore wind farms"
    clean(report(FAITHFUL, f"{wind} [2].", ledger=ledger))
    assert "Citation [7] has no corresponding source." in cited("[7]")
    clean(report(f"{wind} [1].", FAITHFUL.replace("[1]", "[2]"),
                 ledger=[source(1, other["passage"]), source(2, PASSAGE)]))


def test_corrected_evidence_scope():
    passage = "We propose a float-actuated diverter for separating the initial runoff from tiled roofs."
    rejected("Float-actuated diverters are widely used for separating initial runoff from tiled roofs [1].",
             passage, "The claim presents as established practice")
    accepted("A float-actuated diverter is proposed for separating initial runoff from tiled roofs [1].", passage)


def test_corrected_arrow_conclusion_and_order():
    cap = "Runoff path from catchment roof to storage cistern."
    assert "runs the other way" in ds.diagram_issue("architecture", graph(True), cap)
    assert ds.diagram_issues("architecture", gr.fix_edges(graph(True), cap, ("", "", "")), cap) == []

    bad = "Charcoal filtration conclusively reduces turbidity of stored monsoon runoff inside household cisterns."
    assert "The conclusion asserts certainty" in reasons(report(WEAK, close=f"{bad} {CLOSE}"))
    clean(report(WEAK, close=f"{gr.soften(bad)} {CLOSE}"))

    plan = report()
    plan["body"][0], plan["body"][2] = plan["body"][2], plan["body"][0]
    assert "The chapters are out of order" in reasons(copy.deepcopy(plan))
    assert gr.reorder(plan)
    clean(plan)


def test_exact_recorded_rejections():
    """Mapped tests for these classes match a looser pattern than the one recorded in the map."""
    from pathlib import Path
    rows = {r["class"]: r["expected_rejection"] for r in json.loads(
        (Path(__file__).parent / "fixtures" / "mutation_map.json").read_text(encoding="utf-8"))}
    rejected("Stored volume changed by 6.5 litres per household on average [1].",
             "The mean change in stored volume was -6.5 litres per household.", re.escape(rows["sign"]))
    rejected("A reserve of 450 km of filter gravel sat in the storage tank [1].",
             "The storage tank held a reserve of 450 kg of filter gravel.", re.escape(rows["unit"]))
    assert rows["breaker reset"] in code(STALE)
    table = ["table", costs("Total", "7750"), [0.5, 0.5], "Component costs"]
    assert rows["table total"] in reasons(report(MORE, table))
    steps = ["Roof collection", "Leaf screening", "First flush diversion", "Cistern storage"]
    assert rows["figure caption"] in reasons(report("Figure 1 traces collection.", [
        "fig", "flow", "Five stages of rainwater collection.", steps]))
