"""A calculation whose last operand reads like an article is not a truncated phrase."""

import unittest

from portal.pdf_engine import planner
from portal.pdf_engine.quality_gate import phrase_problem

TABLE = {
    "title": "Illustrative Calculated Results",
    "rows": [
        ["Quantity", "Calculation", "Result"],
        ["Time period", "T = 2 × 3.14159 × sqrt(m / k)", "0.88858 s"],
        ["Base shear", "Fs = m × a", "4900000 N"],
        ["Isolator displacement", "delta = Fs / k", "0.098 m"],
    ],
}


class FormulaCellTests(unittest.TestCase):
    def test_operand_after_operator_is_complete(self):
        for cell in ("Fs = m × a", "v = u + a", "x = a", "F / a"):
            self.assertIsNone(phrase_problem(cell, "table cell"), cell)

    def test_prose_ending_on_an_article_is_still_flagged(self):
        self.assertIsNotNone(phrase_problem("Isolators provide a", "table cell"))
        self.assertIsNotNone(phrase_problem("Shear depends on the", "table cell"))

    def test_verified_table_with_acceleration_symbol_parses(self):
        block = planner._parse_optional_table(TABLE)
        self.assertEqual(block[3], "Illustrative Calculated Results")
        self.assertEqual(len(block[1]), 4)


if __name__ == "__main__":
    unittest.main()
