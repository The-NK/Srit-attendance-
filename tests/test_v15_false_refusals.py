"""Ordinary text, tables, layouts and code that the newer guards used to refuse."""

import pytest

from portal.pdf_engine import (analysis_chain, code_boundaries, consistency_guards as kg, guard_repair as gr,
                               planner, spelled_units)
from portal.pdf_engine.citation_ranges import expand_citations
from tests.test_v15_preflight_mutations import chain

RESULT = analysis_chain.solve(chain())  # 120 m^2 * 750 mm annual rainfall = 90 m^3


def one(label, value, unit):
    return {"type": "chain", "inputs": [], "steps": [{"symbol": "q", "label": label, "value": value, "unit": unit}]}


# ------------------------------------------------------------------ citations

@pytest.mark.parametrize("text", [
    "The mean difference was 4.2 [2-6] in the treated group.",
    "The hazard ratio was 3 [2-5] among smokers.",
    "Survival was 12 [8-16] overall.",
    "Any closed interval, e.g. [1-5], includes its endpoints.",
    "The interval reported [2-6] excludes zero.",
    "The function maps inputs onto [1-10].",
    "Consider the set [1-5] of reals.",
    "Define the segment [2-8] on the number line.",
    "Students in grades [6-8] took the test.",
    "Repeat steps [2-5] until convergence.",
    "Lines [10-20] handle parsing.",
    "The hidden layers [2-4] use ReLU.",
    "Exons [2-5] encode the kinase domain.",
    "Verses [3-9] describe the flood.",
    "The point [3; 4] marks the origin.",
    "The list [1; 2; 3] holds three items.",
    "Rainfall [10-20] inches fell.",
    "Patients received [10-20] milligrams.",
])
def test_intervals_and_numbered_spans_stay_as_written(text):
    assert expand_citations(text) == text
    assert planner._sanitize_citations(text, 1) == text


@pytest.mark.parametrize("text,want", [
    ("Diverters reduce sediment [1-3].", "Diverters reduce sediment [1, 2, 3]."),
    ("This was reported in [2-3].", "This was reported in [2, 3]."),
    ("Several methods exist, e.g. [1-2].", "Several methods exist, e.g. [1, 2]."),
    ("Interval methods appear in studies [1-2].", "Interval methods appear in studies [1, 2]."),
    ("Sediment fell by 40 [1-3].", "Sediment fell by 40 [1, 2, 3]."),
    ("Gutters clog often [1; 3].", "Gutters clog often [1, 3]."),
])
def test_real_citation_groups_still_expand(text, want):
    assert expand_citations(text) == want


# ------------------------------------------------------------------ spelled units

@pytest.mark.parametrize("s", [
    "The costs of storage total 5 L.",
    "The storage is 5 L rupees.",
    "The storage is valued at 5 L.",
    "The storage is 5 L litres.",
    "The storage is 5 L in INR.",
])
def test_lakh_shorthand_is_not_litres(s):
    assert spelled_units.mismatch(s, one("Storage", 900.0, "L")) is None


def test_lakh_shorthand_beside_another_dimension_passes():
    assert spelled_units.mismatch("The outlay is 12 L.", one("Outlay", 12.0, "kW")) is None
    assert spelled_units.mismatch("The allocation is 45 L.", one("Allocation", 45.0, "ha")) is None
    assert spelled_units.mismatch("The storage is 500 L.", one("Storage", 900.0, "L"))


@pytest.mark.parametrize("s", [
    "The monthly harvested volume is 7.5 cubic metres.",
    "The daily harvested volume is 250 litres.",
    "The harvested volume is 7.5 cubic metres in a month.",
    "The harvested volume in June is 8 cubic metres.",
    "The harvested volume is 50 cubic metres or more.",
    "The harvested volume fills a cistern of 10 cubic metres.",
    "The harvested volume is stored in a tank of 10 cubic metres.",
    "The harvested volume meets the demand of 80 cubic metres.",
    "The harvested volume is a fraction of 200 cubic metres.",
    "The harvested volume is in excess of 80 cubic metres.",
    "The harvested volume shortfall is 8 cubic metres.",
    "The surplus harvested volume is 9 cubic metres.",
    "The harvested volume has a mass of 90 tonnes.",
    "The harvested volume is 5 litres s-1.",
    "The harvested volume is held in 200-litre drums.",
])
def test_other_periods_and_objects_pass(s):
    assert spelled_units.mismatch(s, RESULT) is None


@pytest.mark.parametrize("s,analysis", [
    ("The power is supplied at 5 kilovolts.", one("Power", 5.0, "kW")),
    ("The energy is 5 kilowatt hrs.", one("Energy", 5.0, "kWh")),
    ("The torque is 5 newton-metres.", one("Torque", 5.0, "N")),
    ("The mass is 1200 kilograms.", one("Mass", 1234.0, "kg")),
])
def test_compound_and_rounded_figures_pass(s, analysis):
    assert spelled_units.mismatch(s, analysis) is None


@pytest.mark.parametrize("s", [
    "The harvested volume is 95 cubic metres.",
    "The annual harvested volume is 95 cubic metres.",
    "The harvested volume for the site is 95 cubic metres.",
    "The harvested volume is estimated at 95 cubic metres.",
    "The harvested volume is 90 L.",
])
def test_wrong_restatements_stay_refused(s):
    assert spelled_units.mismatch(s, RESULT)


def test_far_round_figure_stays_refused():
    assert spelled_units.mismatch("The mass is 1000 kilograms.", one("Mass", 1234.0, "kg"))


# ------------------------------------------------------------------ totals

@pytest.mark.parametrize("head,a,b", [
    ("Cost", "Equipment", "Salvage"), ("Cost", "Equipment", "Benefits"), ("Cost", "Equipment", "Reimbursement"),
    ("Volume", "Precipitation", "Evaporation"), ("Mass", "Accumulation", "Ablation"),
    ("Budget", "Allocation", "Spending"), ("Quantity", "Received", "Issued"),
])
def test_negative_balance_totals_pass(head, a, b):
    assert kg.total_issue([["Item", head], [a, "500"], [b, "800"], ["Total", "-250"]]) == ""


def test_negative_total_of_plain_costs_stays_refused():
    assert kg.total_issue([["Item", "Cost"], ["Equipment", "500"], ["Installation", "800"], ["Total", "-250"]])


# ------------------------------------------------------------------ captions

@pytest.mark.parametrize("caption", [
    "Magnetic field measurements around a solenoid.",
    "Near-field measurements of the antenna.",
    "Field measurements in the proposed design.",
    "Field measurements for a hypothetical design.",
    "Field measurements required for the design.",
    "Field measurement setup.",
    "Laboratory measurement techniques.",
    "Measurements taken from the datasheet.",
])
def test_captions_without_claimed_results_pass(caption):
    assert kg.observed_caption(caption, "bar") == ""


@pytest.mark.parametrize("bad,good", [
    ("Laboratory test results.", "Calculated test results."),
    ("Our findings.", "Calculated findings."),
    ("Field survey results.", "Calculated survey results."),
    ("Measurements collected by the drone.", "Calculated values for the drone."),
    ("Field observations of runoff in the design.", "Calculated values of runoff in the design."),
])
def test_rewritten_captions_keep_their_noun(bad, good):
    assert kg.observed_caption(bad, "bar")
    assert gr.fix_caption(bad, False) == good


# ------------------------------------------------------------------ conclusions

@pytest.mark.parametrize("s", [
    "Filters doesn’t always work.",
    "Operators must always clean filters.",
    "Nothing always works.",
    "Do filters always work?",
    "We recommend that operators always clean filters.",
    "Engineers clearly convey limits.",
])
def test_negated_asked_or_prescribed_firmness_passes(s):
    assert kg.firmness(s) is None


@pytest.mark.parametrize("s,want", [
    ("Filters reduce turbidity, in all cases.", "Filters reduce turbidity."),
    ("Filters, in all cases, reduce turbidity.", "Filters reduce turbidity."),
    ("Filters always bias readings.", "Filters may bias readings."),
])
def test_softening_leaves_clean_punctuation(s, want):
    assert kg.firmness(s) and gr.soften(s) == want


# ------------------------------------------------------------------ order

def book(*titles):
    return {"body": [[t, "", [["p", f"Text of {t}."]]] for t in titles]}


@pytest.mark.parametrize("names", [
    ("Introduction", "Design", "Conclusion", "Appendix A", "Methodology"),
    ("Introduction", "Design", "Conclusion", "References", "Appendix", "Results"),
    ("Introduction", "Design", "Conclusion", "Supplementary Material", "Results"),
    ("I. Intro", "II. Body", "Appendix", "I. Data", "II. Code"),
    ("1. Intro", "2. Body", "Appendix", "1. Data", "2. Code"),
    ("Part I", "I. Intro", "II. Body", "Part II", "I. Intro again", "II. Body again"),
    ("Chapter V of the Act", "Chapter II of the Act"),
    ("IV. Fluids", "I. Newton"),
])
def test_back_matter_and_quoted_numbers_keep_their_order(names):
    plan = book(*names)
    assert kg.order_issue(plan) is None and not gr.reorder(plan)


def test_appendix_named_only_in_the_label_is_back_matter():
    plan = book("Introduction", "Design", "Conclusion", "Results")
    plan["body"][-1][1] = "Appendix A"
    assert kg.order_issue(plan) is None


def test_repair_leaves_appendix_numbering_alone():
    plan = book("1. Introduction", "3. Design", "2. Conclusion", "Appendix", "1. Data", "2. Code")
    assert gr.reorder(plan)
    assert [p[0] for p in plan["body"]] == ["1. Introduction", "2. Design", "3. Conclusion", "Appendix",
                                            "1. Data", "2. Code"]


# ------------------------------------------------------------------ code

@pytest.mark.parametrize("code", [
    "def find(xs):\n    r = None\n    for x in xs:\n        if x > 1: r = x\n    return r\nassert find([2]) is not None",
    "NONE = None\ndef find(xs, t):\n    for x in xs:\n        if x == t: return x\n    return NONE\n"
    "assert find([1, 2], 2) is not None",
    "D = {'a': 1, 'b': None}\ndef find(k):\n    return D[k]\nassert find('a') is not None",
])
def test_presence_check_with_a_held_none_is_kept(code):
    assert "only check that a result exists" not in code_boundaries.boundary_issue(code)


def tank(step, high, low):
    up, down = int(high / step), int((high - low) / step)
    return (f"def tank(ev, b):\n    b['level'] = min(100, b['level'] + {step}) if ev else max(0, b['level'] - {step})\n"
            f"    if b['level'] >= {high}:\n        b['alarm'] = True\n"
            f"    elif b['level'] <= {low}:\n        b['alarm'] = False\n    return b['alarm']\n"
            f"b = {{'level': {step * 0}, 'alarm': False}}\nassert tank(False, b) == False\n"
            f"assert [tank(True, b) for i in range({up})][-1] == True\n"
            f"assert [tank(False, b) for i in range({down})][-1] == False")


@pytest.mark.parametrize("code", [tank(20.0, 80.0, 60.0), tank(20, 80, 60), tank(2, 80, 70)])
def test_hysteresis_on_a_level_is_not_stale_state(code):
    assert code_boundaries.boundary_issue(code) == ""


def test_partly_cleared_counter_stays_refused():
    code = ("def login(ok, acct):\n    if acct['mode'] == 'locked':\n        if ok:\n"
            "            acct['mode'] = 'active'\n            acct['fails'] = 1\n        return acct['mode']\n"
            "    if not ok:\n        acct['fails'] += 1\n        if acct['fails'] >= 3:\n"
            "            acct['mode'] = 'locked'\n    return acct['mode']\n"
            "a = {'mode': 'active', 'fails': 0}\nassert [login(False, a) for i in range(3)][-1] == 'locked'\n"
            "assert login(True, a) == 'active'")
    assert "after recovering" in code_boundaries.boundary_issue(code)
