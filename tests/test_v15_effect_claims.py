"""A claim that changing an input changes a result must agree with the report's own verified chain."""

import pytest

from portal.pdf_engine import analysis_chain, independent_review
from tests.test_v15_protected_layout import analysis_plan
from tests.test_v15_quantitative_requirements import WALL

SPRING = {
    "type": "chain",
    "assumptions": "Linear spring mount with a rigid machine.",
    "inputs": {
        "kS": {"value": 20000, "unit": "N/m", "meaning": "spring stiffness"},
        "mS": {"value": 50, "unit": "kg", "meaning": "machine mass"},
        "F": {"value": 400, "unit": "N", "meaning": "applied force"},
    },
    "steps": [
        {"symbol": "x", "label": "Static deflection", "expression": "F / kS", "unit": "m"},
        {"symbol": "fn", "label": "Natural frequency", "expression": "sqrt(kS / mS) / (2 * pi)", "unit": "Hz"},
    ],
}


@pytest.mark.parametrize("chain, sentence, expected", [
    (WALL, "Increasing the insulation thickness reduces the heat flux through the wall panel.", None),
    (WALL, "Increasing the insulation thickness raises the heat flux through the wall panel.", "opposite"),
    (WALL, "Doubling the temperature difference increases the thermal resistance of the wall layer.",
     "does not depend"),
    (WALL, "Raising the temperature difference does not change the thermal resistance of the layer.", None),
    (WALL, "Higher heat flux increases the thermal resistance required from the insulation layer.", None),
    (SPRING, "Stiffer springs reduce the static deflection under the applied machine load.", None),
    (SPRING, "Softer springs raise the natural frequency of the mounted machine considerably.", "opposite"),
    (SPRING, "Heavier machines increase the static deflection of each spring mount noticeably.", "does not depend"),
    (SPRING, "Reducing the spring stiffness lowers the natural frequency and increases the static deflection.",
     None),
])
def test_effect_claims_are_checked_against_the_chain(chain, sentence, expected):
    message = analysis_chain.contradicted_effect(sentence, analysis_chain.solve(chain))
    if expected is None:
        assert message is None
    else:
        assert expected in message


SHAKER = {
    "type": "chain",
    "assumptions": "Linear mounts under a rigid instrument platform.",
    "inputs": {
        "m": {"value": 80, "unit": "kg", "meaning": "platform mass"},
        "kMount": {"value": 20000, "unit": "N/m", "meaning": "mount stiffness"},
        "Sa": {"value": 0.2, "unit": "1", "meaning": "floor acceleration coefficient"},
        "g": {"value": 9.81, "unit": "m/s^2", "meaning": "gravity"},
    },
    "steps": [
        {"symbol": "T", "label": "isolation period", "expression": "2 * pi * sqrt(m / kMount)", "unit": "s"},
        {"symbol": "F", "label": "transmitted force", "expression": "Sa * m * g", "unit": "N"},
    ],
}


@pytest.mark.parametrize("sentence, expected", [
    ("Increasing the stiffness typically reduces the isolation period but increases the transmitted force.",
     "does not depend"),
    ("Higher mount stiffness increases the transmitted force.", "does not depend"),
    ("Increasing the stiffness reduces the isolation period.", None),
    ("Increasing the platform mass increases the transmitted force.", None),
])
def test_hedged_parameter_claims_follow_the_verified_chain(sentence, expected):
    message = analysis_chain.contradicted_effect(sentence, analysis_chain.solve(SHAKER))
    if expected is None:
        assert message is None
    else:
        assert expected in message


@pytest.mark.parametrize("sentence, expected", [
    ("The transmitted force confirms the effectiveness of calibrating the mount stiffness.",
     "does not depend"),
    ("The mounts lower the transmitted force through the selection of appropriate mount stiffness.",
     "does not depend"),
    ("The transmitted force depends on the mount stiffness.", "does not depend"),
    ("The isolation period confirms the effectiveness of calibrating the mount stiffness.", None),
    ("The transmitted force depends on the platform mass.", None),
    ("The transmitted force does not depend on the mount stiffness.", None),
    ("The isolation period is calculated from mount stiffness and platform mass, which in turn informs the transmitted force.",
     "does not depend"),
    ("The platform mass informs the transmitted force.", None),
])
def test_attributed_results_follow_the_verified_chain(sentence, expected):
    message = analysis_chain.unsupported_attribution(sentence, analysis_chain.solve(SHAKER))
    if expected is None:
        assert message is None
    else:
        assert expected in message


def test_a_sensitivity_claim_needs_a_declared_parameter():
    solved = analysis_chain.solve(SHAKER)
    message = analysis_chain.undeclared_parameter_claim(
        "Variations in coolant viscosity significantly affect the transmitted force.",
        solved,
    )
    assert message and "does not declare" in message
    sensitive = analysis_chain.undeclared_parameter_claim(
        "Outlet temperature is highly sensitive to variations in coolant viscosity.",
        solved,
    )
    assert sensitive and "does not declare" in sensitive
    assert analysis_chain.undeclared_parameter_claim(
        "Variations in mount stiffness significantly affect the isolation period.",
        solved,
    ) is None
    assert analysis_chain.undeclared_parameter_claim(
        "The mounts do not claim that variations in coolant viscosity affect the transmitted force.",
        solved,
    ) is None


def test_a_second_listed_cause_is_not_treated_as_the_result():
    solved = analysis_chain.solve(SPRING)
    assert analysis_chain.unsupported_attribution(
        "The choice of mount is determined by the applied force and the natural frequency.", solved,
    ) is None
    message = analysis_chain.unsupported_attribution(
        "The static deflection is determined by the machine mass and the natural frequency.", solved,
    )
    assert message and "Static deflection" in message and "does not depend" in message


def test_a_qualifier_on_a_declared_parameter_is_not_an_undeclared_one():
    solved = analysis_chain.solve(SPRING)
    assert analysis_chain.undeclared_parameter_claim(
        "Variations in coil stiffness affect the static deflection.", solved,
    ) is None
    message = analysis_chain.undeclared_parameter_claim(
        "Ride comfort is sensitive to variations in machine mass and spring friction.", solved,
    )
    assert message and "does not declare friction" in message


def test_a_result_name_is_not_read_as_a_limit_input():
    chain = {
        "type": "chain",
        "assumptions": "Linear spring mount with a rigid machine.",
        "inputs": {
            "kS": {"value": 20000, "unit": "N/m", "meaning": "spring stiffness"},
            "F": {"value": 400, "unit": "N", "meaning": "applied force"},
            "xLimit": {"value": 0.03, "unit": "m", "meaning": "maximum allowable static deflection"},
        },
        "steps": [
            {"symbol": "x", "label": "static deflection", "expression": "F / kS", "unit": "m"},
        ],
    }
    solved = analysis_chain.solve(chain)
    assert analysis_chain.unsupported_attribution(
        "The mount performance is determined by increasing the static deflection under load.",
        solved,
    ) is None
    message = analysis_chain.unsupported_attribution(
        "The static deflection is determined by the maximum allowable static deflection.",
        solved,
    )
    assert message and "does not depend" in message


@pytest.mark.parametrize("sentence, expected", [
    ("The isolation period is 0.40 s with a transmitted force of 157 N, confirming that calibrated mount stiffness shifts the response.",
     "does not depend"),
    ("The isolation period is 0.40 s, confirming that calibrated mount stiffness changes the isolation period.",
     None),
    ("The calculation establishes the relationship between longer isolation periods and reduced transmitted force.",
     "independently"),
    ("The calculation establishes the relationship between platform mass and transmitted force.",
     None),
])
def test_confirmed_relationships_follow_the_verified_chain(sentence, expected):
    solved = analysis_chain.solve(SHAKER)
    message = (
        analysis_chain.unsupported_confirmation(sentence, solved)
        or analysis_chain.unsupported_relation(sentence, solved)
    )
    if expected is None:
        assert message is None
    else:
        assert expected in message


def test_unsupported_confirmation_is_a_major_review_finding():
    plan, _ = analysis_plan()
    plan["body"].append(("Conclusion", "", [("p", (
        "The acceleration is 5 m/s^2, confirming that the travel time changes the cart motion."
    ))]))
    analysis = analysis_chain.solve({
        "type": "chain",
        "assumptions": "Constant force on a straight track.",
        "inputs": {
            "F": {"value": 20, "unit": "N", "meaning": "applied force"},
            "m": {"value": 4, "unit": "kg", "meaning": "cart mass"},
            "t": {"value": 5, "unit": "s", "meaning": "travel time"},
        },
        "steps": [
            {"symbol": "a", "label": "acceleration", "expression": "F / m", "unit": "m/s^2"},
            {"symbol": "d", "label": "travelled distance", "expression": "0.5 * a * t * t", "unit": "m"},
        ],
    })
    review = dict(input="Cart motion", kind="caseStudy", notes="")
    found = independent_review.deterministic(plan, review, {}, analysis)
    assert any(
        f["category"] == "unsupported calculation" and f["severity"] == "major" and "does not depend" in f["message"]
        for f in found
    )
    plan["body"][-1][2][0] = ("p", (
        "The calculation establishes the relationship between acceleration and travelled distance."
    ))
    related = independent_review.deterministic(plan, review, {}, analysis)
    assert not any("calculated independently" in f["message"] for f in related)
    plan["body"][-1][2][0] = ("p", (
        "The calculation establishes the relationship between acceleration and cart mass."
    ))
    # Cart mass is an input, not a second calculated result, so the relation check stays silent.
    assert not any("calculated independently" in f["message"] for f in independent_review.deterministic(
        plan, review, {}, analysis,
    ))


def test_independent_results_are_a_major_review_finding():
    plan, _ = analysis_plan()
    plan["body"].append(("Conclusion", "", [("p", (
        "The calculation establishes the relationship between acceleration and the stopping distance."
    ))]))
    analysis = analysis_chain.solve({
        "type": "chain",
        "assumptions": "Separate illustrative measures on one track.",
        "inputs": {
            "F": {"value": 20, "unit": "N", "meaning": "applied force"},
            "m": {"value": 4, "unit": "kg", "meaning": "cart mass"},
            "v": {"value": 6, "unit": "m/s", "meaning": "approach speed"},
            "aBrake": {"value": 3, "unit": "m/s^2", "meaning": "braking deceleration"},
        },
        "steps": [
            {"symbol": "a", "label": "acceleration", "expression": "F / m", "unit": "m/s^2"},
            {"symbol": "s", "label": "stopping distance", "expression": "v * v / (2 * aBrake)", "unit": "m"},
        ],
    })
    found = independent_review.deterministic(
        plan, dict(input="Cart motion", kind="caseStudy", notes=""), {}, analysis,
    )
    assert any(
        f["category"] == "unsupported calculation" and f["severity"] == "major"
        and "calculated independently" in f["message"]
        for f in found
    )


def test_unsupported_attribution_is_a_major_review_finding():
    plan, _ = analysis_plan()
    plan["body"].append(("Conclusion", "", [("p", (
        "The travelled distance confirms the effectiveness of calibrating the travel time."
    ))]))
    analysis = analysis_chain.solve({
        "type": "chain",
        "assumptions": "Constant force on a straight track.",
        "inputs": {
            "F": {"value": 20, "unit": "N", "meaning": "applied force"},
            "m": {"value": 4, "unit": "kg", "meaning": "cart mass"},
            "t": {"value": 5, "unit": "s", "meaning": "travel time"},
        },
        "steps": [
            {"symbol": "a", "label": "acceleration", "expression": "F / m", "unit": "m/s^2"},
            {"symbol": "d", "label": "travelled distance", "expression": "0.5 * a * t * t", "unit": "m"},
        ],
    })
    review = dict(input="Cart motion", kind="caseStudy", notes="")
    consistent = independent_review.deterministic(plan, review, {}, analysis)
    assert not any("does not depend" in f["message"] for f in consistent)
    plan["body"][-1][2][0] = ("p", (
        "The acceleration confirms the effectiveness of calibrating the travel time."
    ))
    found = independent_review.deterministic(plan, review, {}, analysis)
    assert any(
        f["category"] == "unsupported calculation" and f["severity"] == "major" and "does not depend" in f["message"]
        for f in found
    )


def test_short_effect_claim_is_a_major_review_finding():
    plan, _ = analysis_plan()
    plan["body"].append(("Conclusion", "", [("p", "Higher speed increases the distance.")]))
    found = independent_review.deterministic(
        plan, dict(input="Uniform motion", kind="caseStudy", notes=""), {}, analysis_chain.solve({
            "type": "chain",
            "assumptions": "Constant velocity.",
            "inputs": {
                "v": {"value": 3, "unit": "m/s", "meaning": "velocity"},
                "t": {"value": 4, "unit": "s", "meaning": "time"},
            },
            "steps": [
                {"symbol": "d", "label": "distance", "expression": "v * t", "unit": "m"},
            ],
        }),
    )
    # Distance does depend on speed, so this short true claim is not a finding.
    assert not any("does not depend" in f["message"] or "opposite" in f["message"] for f in found)

    plan["body"][-1][2][0] = ("p", "Higher time increases the speed of the moving body.")
    found = independent_review.deterministic(
        plan, dict(input="Uniform motion", kind="caseStudy", notes=""), {}, analysis_chain.solve({
            "type": "chain",
            "assumptions": "Constant velocity.",
            "inputs": {
                "v": {"value": 3, "unit": "m/s", "meaning": "velocity"},
                "t": {"value": 4, "unit": "s", "meaning": "time"},
            },
            "steps": [
                {"symbol": "d", "label": "distance", "expression": "v * t", "unit": "m"},
                {"symbol": "vOut", "label": "speed", "expression": "v", "unit": "m/s"},
            ],
        }),
    )
    assert any(
        f["category"] == "unsupported calculation" and f["severity"] == "major" and "does not depend" in f["message"]
        for f in found
    )


def test_contradicted_effect_is_a_major_review_finding():
    plan, _ = analysis_plan()
    plan["body"].append(("Conclusion", "", [("p", (
        "Increasing the insulation thickness raises the heat flux through the wall, so thinner layers save energy."
    ))]))
    found = independent_review.deterministic(
        plan, dict(input="Plane wall conduction", kind="caseStudy", notes=""), {}, analysis_chain.solve(WALL),
    )
    assert any(
        f["category"] == "unsupported calculation" and f["severity"] == "major" and "opposite" in f["message"]
        for f in found
    )
