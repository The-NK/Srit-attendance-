"""A check against a bare number must say how to state the limit with its unit."""

import copy
import unittest

from portal.pdf_engine import analysis_chain

SPEC = {
    "type": "chain",
    "assumptions": "Linear isolator stiffness and a rigid superstructure.",
    "inputs": {
        "m": {"value": 500000, "unit": "kg", "meaning": "superstructure mass"},
        "kIso": {"value": 2000000, "unit": "N/m", "meaning": "isolator stiffness"},
    },
    "steps": [
        {"symbol": "omega", "label": "Natural frequency", "expression": "sqrt(kIso / m)", "unit": "rad/s"},
        {"symbol": "TIso", "label": "Isolated period", "expression": "2 * pi / omega", "unit": "s"},
    ],
    "checks": [{"label": "Period shift", "left": "TIso", "right": "2.0", "relation": ">="}],
}


class CheckUnitTests(unittest.TestCase):
    def test_bare_limit_names_the_input_to_add(self):
        with self.assertRaises(ValueError) as caught:
            analysis_chain.solve(copy.deepcopy(SPEC))
        message = str(caught.exception)
        self.assertIn("incompatible units", message)
        self.assertIn("TIsoLimit = 2.0 s", message)

    def test_following_the_hint_solves(self):
        spec = copy.deepcopy(SPEC)
        spec["inputs"]["TIsoLimit"] = {"value": 2.0, "unit": "s", "meaning": "target isolated period"}
        spec["checks"][0]["right"] = "TIsoLimit"
        result = analysis_chain.solve(spec)
        self.assertTrue(result["steps"])

    def test_numeric_limit_on_the_left_is_named(self):
        spec = copy.deepcopy(SPEC)
        spec["checks"][0].update(left=2.0, right="TIso", relation="<=")
        with self.assertRaisesRegex(ValueError, r"TIsoLimit = 2.0 s"):
            analysis_chain.solve(spec)

    def test_a_value_equal_to_its_limit_within_rounding_satisfies_inclusive_relations(self):
        spec = {
            "type": "chain",
            "assumptions": "Two load shares on one tie.",
            "inputs": {
                "a": {"value": 0.1, "unit": "MPa", "meaning": "first stress share"},
                "b": {"value": 0.2, "unit": "MPa", "meaning": "second stress share"},
                "lim": {"value": 300000, "unit": "Pa", "meaning": "allowable stress"},
            },
            "steps": [{"symbol": "s", "label": "Combined stress", "expression": "a + b", "unit": "MPa"}],
            "checks": [{"label": "Stress within the allowable limit", "left": "s", "right": "lim", "relation": "<="}],
        }
        self.assertTrue(analysis_chain.solve(copy.deepcopy(spec))["steps"])
        for relation in (">=", "="):
            spec["checks"][0]["relation"] = relation
            self.assertTrue(analysis_chain.solve(copy.deepcopy(spec))["steps"])
        for relation in ("<", ">"):
            spec["checks"][0]["relation"] = relation
            with self.assertRaisesRegex(ValueError, "consistency check failed"):
                analysis_chain.solve(copy.deepcopy(spec))

    def test_dimensionless_mismatch_keeps_plain_message(self):
        spec = copy.deepcopy(SPEC)
        spec["checks"][0].update(left="TIso", right="m")
        with self.assertRaisesRegex(ValueError, r"^Consistency check compares incompatible units$"):
            analysis_chain.solve(spec)


if __name__ == "__main__":
    unittest.main()
