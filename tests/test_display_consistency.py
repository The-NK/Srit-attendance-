from unittest import TestCase

from portal.pdf_engine.display_consistency import (
    display_notation,
    normalize_generated_display,
)


class DisplayConsistencyTests(TestCase):
    def test_unit_notation(self):
        self.assertEqual(display_notation("1500 mm2 and 3 m3"), "1500 mm² and 3 m³")
        self.assertEqual(display_notation("cm^4"), "cm⁴")
        self.assertEqual(display_notation("mm2"), "mm²")
        self.assertEqual(display_notation("Area (mm2)"), "Area (mm²)")
        self.assertEqual(display_notation("Mass m2 and mass m3"), "Mass m2 and mass m3")
        url = "https://example.org/1500mm2/x^2"
        self.assertEqual(display_notation(url), url)

    def test_illustrative_result_does_not_establish_compliance(self):
        sentence = (
            "Comparing this result against allowable tensile stress limits "
            "confirms preliminary strength criteria under this static loading case."
        )
        code = ("code", "A = 1500 # mm2")

        def plan():
            return {
                "workedFormula": {"output": "stress"},
                "abstract": [("p", "The illustrative stress is 80 MPa. " + sentence)],
                "body": [("", "", [
                    ("p", "Engineers should compare stress with allowable limits."),
                    ("table", [["Unit"], ["mm2"]]),
                    code,
                ])],
                "units": [["I", "cm^4", "Second moment of area"]],
            }

        result = plan()
        normalize_generated_display(result)
        self.assertIn("80 MPa", result["abstract"][0][1])
        self.assertNotIn(sentence, result["abstract"][0][1])
        self.assertIn("documented acceptance limit", result["abstract"][0][1])
        self.assertEqual(result["units"][0][1], "cm⁴")
        self.assertEqual(result["body"][0][2][1][1][1][0], "mm²")
        self.assertEqual(result["body"][0][2][2], code)
        self.assertEqual(
            result["body"][0][2][0][1],
            "Engineers should compare stress with allowable limits.",
        )

        combined = plan()
        combined["abstract"] = [("p",
            "The calculation yields stress = F / A = 120000 N / 1500 mm² = 80 MPa, "
            "which is well within standard allowable structural steel limits [5]."
        )]
        normalize_generated_display(combined)
        self.assertTrue(combined["abstract"][0][1].startswith(
            "The calculation yields stress = F / A = 120000 N / 1500 mm² = 80 MPa."
        ))
        self.assertNotIn("well within", combined["abstract"][0][1])

        documented = plan()
        normalize_generated_display(documented, "Allowable tensile stress is 150 MPa.")
        self.assertIn(sentence, documented["abstract"][0][1])
