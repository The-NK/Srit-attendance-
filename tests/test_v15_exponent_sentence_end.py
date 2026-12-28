"""A result in e-notation at the end of a sentence keeps its exponent."""

import unittest

from portal.pdf_engine.quality_gate import check_inline_arithmetic

LINE = (
    "Mining probability per reference time: pWin = 1.0 / (H × (t / tRef)) = 1.0 / (100000000 × (600 / 1)) = "
    "1.6667e-11. Expected effort: eEffort = 1.0 / pWin = 1.0 / 1.6667e-11 = 6e+10."
)


class ExponentSentenceEndTests(unittest.TestCase):
    def test_correct_results_pass(self):
        self.assertEqual(check_inline_arithmetic(LINE), [])

    def test_wrong_exponent_result_is_still_caught(self):
        errors = check_inline_arithmetic("p = 1.0 / (100000000 × (600 / 1)) = 2.6667e-11.")
        self.assertEqual(len(errors), 1)

    def test_exponent_inside_a_sentence_still_checks(self):
        self.assertEqual(check_inline_arithmetic("E = 2 × 3e+5 = 6e+5 joules in total."), [])


if __name__ == "__main__":
    unittest.main()
