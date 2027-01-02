"""Mutation variants that used to survive: each is refused, has valid controls and recovers in the loop."""

import pytest

from portal.pdf_engine import (analysis_chain, consistency_guards as kg, evidence, guard_repair as gr,
                               provenance, spelled_units)
from tests.test_v15_guard_repair import MORE, PROPOSED, WEAK, fig, recover, text_of
from tests.test_v15_preflight_mutations import BODY, CLOSE, D, INTRO, analysed, chain, clean, refused, report

RESULT = analysis_chain.solve(chain())  # 120 m^2 * 750 mm = 90 m^3


# ------------------------------------------------------------------ verified number and unit

@pytest.mark.parametrize("s", [
    "The harvested volume is 95 cubic metres.",
    "The harvested volume is 95 cubic meters.",
    "The calculation gives a harvested volume of 95 cu. m.",
    "The harvested volume is 95,000 litres.",
    "The harvested volume amounts to 120 kilolitres.",
    "The catchment roof area is 150 square metres.",
    "The annual rainfall depth is 600 millimetres.",
])
def test_wrong_value_in_spelled_units_is_refused(s):
    assert "verified analysis gives" in spelled_units.mismatch(s, RESULT)[3]


@pytest.mark.parametrize("s", [
    "The harvested volume is 90 L.",
    "The harvested volume is 90 litres.",
    "The harvested volume is 90 kilograms.",
    "The harvested volume is 90 square metres.",
])
def test_wrong_unit_in_spelled_units_is_refused(s):
    assert "90 m" in spelled_units.mismatch(s, RESULT)[3]


@pytest.mark.parametrize("s", [
    "The harvested volume is 90 cubic metres.",
    "The harvested volume is 90,000 litres.",
    "The harvested volume is 90000 L.",
    "The catchment roof area is 120 square metres.",
    "The annual rainfall depth is 0.75 metres.",
    "The annual rainfall depth is 75 centimetres.",
    "The harvested volume is 90 cubic metres per year.",
    "A typical household tank holds 500 litres.",
    "If the harvested volume were 95 cubic metres, a larger cistern would be needed.",
    "The harvested volume is more than 50 cubic metres.",
    "The harvested volume is 95 cubic metres [1].",
    "The harvested volume is 95 m^3.",  # Left to provenance.
])
def test_valid_or_unrelated_quantities_pass(s):
    assert spelled_units.mismatch(s, RESULT) is None


def test_supplied_figure_and_lakh_shorthand_pass():
    assert spelled_units.mismatch("The harvested volume is 95 cubic metres.", RESULT, "design target 95 m^3") is None
    assert spelled_units.quantities("The project budget is 12 L.") == []
    assert spelled_units.quantities("It costs Rs 12 L.") == []


def test_qualifier_inside_the_verified_label_does_not_exempt():
    beam = {"type": "chain", "inputs": [], "steps": [
        {"symbol": "sig", "label": "Maximum flexural stress", "value": 4000.0, "unit": "kPa"}]}
    assert spelled_units.mismatch("The maximum flexural stress is 5000 kilopascals.", beam)
    assert spelled_units.mismatch("The maximum flexural stress is 4 megapascals.", beam) is None
    assert spelled_units.mismatch("The maximum flexural stress is typically 5000 kilopascals.", beam) is None


def test_shared_provenance_pattern_is_unchanged():
    assert provenance.quantities("95 cubic metres and 90 L") == set()


@pytest.mark.parametrize("bad", ["The harvested volume is 95 cubic metres.", "The harvested volume is 90 L."])
def test_spelled_quantity_is_restored_in_the_loop(bad):
    clean(analysed(f"{MORE} The harvested volume is 90 cubic metres."))
    plan = analysed(f"{MORE} {bad}")
    refused(plan, r"unsupported claim: .*verified analysis gives")
    out, _ = recover(plan)
    assert bad not in text_of(out) and "The harvested volume is 90 m" in text_of(out)


# ------------------------------------------------------------------ table totals

def rows(head, *cells, total):
    return [["Item", head], *[[n, c] for n, c in zip(("Gutters", "Screens", "Cistern"), cells)], ["Total", total]]


@pytest.mark.parametrize("table", [
    rows("Cost (INR)", "1200", "450", "6000", total="7651"),
    rows("Cost (Rs.)", "1200", "450", "6000", total="7649"),
    rows("Cost in USD", "1200", "450", "6000", total="7651"),
    rows("Cost", "1200", "450", "6000", total="-7650"),
    rows("Cost (INR)", "1200", "450", "6000", total="-300"),
])
def test_off_by_one_and_negative_totals_are_refused(table):
    assert "adds up to" in kg.total_issue(table)


@pytest.mark.parametrize("table", [
    rows("Cost (INR)", "1200", "450", "6000", total="7650"),
    rows("Cost (INR)", "1200", "-450", "6000", total="6750"),
    rows("Cost (INR crore)", "12", "12", "12", total="37"),
    rows("Consumption (TWh)", "5", "3", "2", total="11"),
    [["Item", "Energy (kJ)"], ["Bonds broken", "500"], ["Bonds formed", "700"], ["Total", "-200"]],
    [["Item", "Cost"], ["Materials", "500"], ["Resale", "700"], ["Total", "-200"]],
    [["Item", "Amount"], ["Receipts", "500"], ["Payments", "700"], ["Fees", "100"], ["Total", "-350"]],
])
def test_exact_rounded_and_balance_totals_pass(table):
    assert kg.total_issue(table) == ""


@pytest.mark.parametrize("total", ["7651", "-7650"])
def test_wrong_total_is_withdrawn_in_the_loop(total):
    table = ["table", rows("Cost (INR)", "1200", "450", "6000", total=total), [0.5, 0.5], "Component costs"]
    plan = report(MORE, table)
    refused(plan, r"arithmetic: .*adds up to 7650")
    out, _ = recover(plan)
    kept = next(b[1] for _, _, bl in evidence.blocks(out) for b in bl if b[0] == "table")
    assert [r[0] for r in kept] == ["Item", "Gutters", "Screens", "Cistern"]


# ------------------------------------------------------------------ captions

CAPTIONS = [
    ("Field observations of harvested rainwater.", "Calculated values of harvested rainwater."),
    ("Experimentally recorded runoff in the design.", "Calculated runoff in the design."),
    ("Empirically measured losses across the collection process.", "Calculated losses across the collection process."),
    ("Laboratory measurements of cistern turbidity.", "Calculated values of cistern turbidity."),
    ("On-site readings from the cistern outlet.", "Calculated values from the cistern outlet."),
]


@pytest.mark.parametrize("bad,good", CAPTIONS)
def test_observation_captions_are_refused_and_rewritten(bad, good):
    assert kg.observed_caption(bad, "flow")
    assert gr.fix_caption(bad, False) == good
    assert not kg.observed_caption(good, "flow")


@pytest.mark.parametrize("caption", [
    "Planned field observations of harvested rainwater.",
    "Protocol for field observations of runoff.",
    "Workflow for collecting field measurements.",
    "Design of the field measurement layout.",
    "Sensor transmits field readings to the gateway.",
    "Stages of the collection process.",
    "Observations on the design of gutters.",
    "Experimentally recorded runoff compared with the model.",
    "Field observations reported in earlier work [1].",
])
def test_planned_or_cited_captions_pass(caption):
    assert kg.observed_caption(caption, "flow") == ""


def test_observation_captions_recover_in_the_loop():
    out, _ = recover(analysed(f"{MORE} Figure 1 traces the path.", fig(CAPTIONS[1][0])))
    assert CAPTIONS[1][1] in text_of(out)
    out, _ = recover(report(f"{MORE} Figure 1 traces the trial.", fig(CAPTIONS[0][0])), PROPOSED)
    assert "Expected values of harvested rainwater." in text_of(out)


# ------------------------------------------------------------------ conclusions

TAIL = "turbidity of stored monsoon runoff inside household cisterns."


@pytest.mark.parametrize("word", ["clearly", "always", "invariably", "obviously", "inevitably", "undeniably"])
def test_firm_conclusion_over_a_hedged_finding_is_softened(word):
    s = f"Charcoal filtration {word} reduces {TAIL}"
    assert word in kg.overstated(s, [WEAK])
    assert gr.soften(s) == f"Charcoal filtration may reduce {TAIL}"


def test_other_firm_forms_are_softened():
    s = f"It is clear that charcoal filtration reduces {TAIL}"
    assert kg.overstated(s, [WEAK]) and gr.soften(s).startswith("It is possible that")
    s = f"Charcoal filtration reduces {TAIL[:-1]} in all cases."
    assert kg.overstated(s, [WEAK]) and gr.soften(s) == f"Charcoal filtration reduces {TAIL}"


@pytest.mark.parametrize("s,body", [
    (f"Charcoal filtration may reduce {TAIL}", WEAK),
    (f"Charcoal filtration clearly reduces {TAIL}", f"Charcoal filtration reduces {TAIL}"),
    (f"Charcoal filtration does not always reduce {TAIL}", WEAK),
    (f"Charcoal filtration almost always reduces {TAIL}", WEAK),
    (f"Charcoal filtration always reduces {TAIL}", f"Charcoal filtration may always reduce {TAIL}"),
    (f"Charcoal filtration should always reduce {TAIL}", WEAK),
    ("Leaf screens clearly reduce clogging of downpipes along wide eaves.", WEAK),
])
def test_supported_or_qualified_conclusions_pass(s, body):
    assert kg.overstated(s, [body]) == ""


def test_firm_conclusion_recovers_in_the_loop():
    plan = report(f"{MORE} {WEAK}", close=f"Charcoal filtration invariably reduces {TAIL} " + CLOSE)
    refused(plan, r"overstated conclusion")
    out, _ = recover(plan)
    assert "Charcoal filtration may reduce" in out["body"][-1][2][0][1]


# ------------------------------------------------------------------ section order

def book(*titles, text=None):
    text = text or {}
    return {"body": [[t, "", [["p", text.get(t, f"Text of {t}.")]]] for t in titles]}


def titles(plan):
    return [p[0] for p in plan["body"]]


@pytest.mark.parametrize("form", ["{}. ", "{}) ", "Chapter {}: ", "Chapter {} - "])
def test_swapped_roman_chapters_are_renumbered(form):
    names = [form.format(n) + t for n, t in (("I", "Introduction"), ("III", "Gutters"), ("II", "Cisterns"),
                                             ("IV", "Conclusion"))]
    plan = book(*names, text={names[0]: "Chapter III covers gutters and Chapters II and III cover storage."})
    assert "follows chapter III" in kg.order_issue(plan)[1]
    assert gr.reorder(plan)
    assert titles(plan) == [form.format(n) + t for n, t in (("I", "Introduction"), ("II", "Gutters"),
                                                            ("III", "Cisterns"), ("IV", "Conclusion"))]
    assert plan["body"][0][2][0][1] == "Chapter II covers gutters and Chapters III and II cover storage."


def test_roman_labels_are_renumbered():
    plan = {"body": [["Gutters", "Chapter II", [["p", "a"]]], ["Cisterns", "Chapter I", [["p", "b"]]]]}
    plan["body"][0][0], plan["body"][1][0] = "Chapter II: Gutters", "Chapter I: Cisterns"
    assert gr.reorder(plan)
    assert [p[1] for p in plan["body"]] == ["Chapter I", "Chapter II"]


@pytest.mark.parametrize("before,after", [
    (("Introduction", "Conclusion", "Methodology", "References"),
     ("Introduction", "Methodology", "Conclusion", "References")),
    (("Methodology", "Results", "Introduction", "Conclusion"),
     ("Introduction", "Methodology", "Results", "Conclusion")),
    (("Abstract", "Literature Review", "Introduction", "Conclusion", "Discussion", "References"),
     ("Abstract", "Introduction", "Literature Review", "Discussion", "Conclusion", "References")),
    (("1. Methodology", "2. Introduction", "3. Conclusion"), ("1. Introduction", "2. Methodology", "3. Conclusion")),
])
def test_misplaced_end_chapters_are_moved(before, after):
    plan = book(*before)
    assert kg.order_issue(plan)
    assert gr.reorder(plan)
    assert tuple(titles(plan)) == after


@pytest.mark.parametrize("names", [
    ("I. Introduction", "II. Methods", "III. Results", "IV. Conclusion"),
    ("Chapter I: Gutters", "Chapter II: Cisterns", "Chapter II: Cisterns (continued)", "Chapter IX: Pumps"),
    ("V. Raman and light scattering", "I. Newton and optics"),
    ("I. Newton and optics", "V. Raman and light scattering"),
    ("Summary of the Seminar", "Overview", "Objectives", "Introduction", "Advantages", "Applications"),
    ("Introduction", "Methodology", "Conclusion", "Recommendations", "Future Scope", "References", "Appendix A"),
    ("Introduction", "Results", "Conclusion", "Limitations", "Acknowledgements"),
    ("Introduction to solar cells", "History", "Introduction to wind power"),
    ("Preface", "Introduction", "Discussion", "Conclusions and future work", "Bibliography"),
])
def test_ordinary_layouts_pass(names):
    plan = book(*names)
    assert kg.order_issue(plan) is None and not gr.reorder(plan)


@pytest.mark.parametrize("order,after", [
    ((("I. Introduction", INTRO), ("III. Collection design", BODY), ("II. Conclusion", CLOSE)),
     ["I. Introduction", "II. Collection design", "III. Conclusion"]),
    ((("Introduction", INTRO), ("Conclusion", CLOSE), ("Methodology", BODY)),
     ["Introduction", "Methodology", "Conclusion"]),
    ((("Methodology", BODY), ("Introduction", INTRO), ("Conclusion", CLOSE)),
     ["Introduction", "Methodology", "Conclusion"]),
])
def test_order_recovers_in_the_loop(order, after):
    plan = report()
    plan["body"] = [[t, "", [["p", x]]] for t, x in order]
    refused(plan, r"section order")
    out, _ = recover(plan)
    assert titles(out) == after
