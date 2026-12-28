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
