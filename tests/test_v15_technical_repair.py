"""A technical error must be repaired by changing the claim, not its attribution."""

import asyncio
import copy
import unittest
from unittest.mock import patch

from portal.pdf_engine import independent_review
from tests.test_v15_academic import D, passing_review, report_plan

WRONG = "Readers encountered printed books at a rate of one volume for every two hundred people in each region."


class TechnicalRepairTests(unittest.TestCase):
    def test_repair_is_told_to_change_or_remove_the_wrong_claim(self):
        plan = report_plan()
        original = copy.deepcopy(plan)
        plan["body"][1][2][1][1] = WRONG
        repairs = []

        async def call(prompt, payload):
            if prompt.startswith("TARGETED ACADEMIC REPAIR"):
                repairs.append((prompt, payload))
                return {"changes": {"2.1": original["body"][1][2][1][1]}}
            if prompt == independent_review.TECHNICAL_PROMPT:
                return {"results": [
                    dict(id=s["id"], correct=s["text"] != WRONG, evidence=s["text"], reason="The rate is unsupported.")
                    for s in payload["statements"]
                ]}
            return passing_review(payload)

        with patch.object(independent_review, "validate_content", side_effect=lambda p, d: p):
            _, review = asyncio.run(independent_review.enforce(plan, D, call))
        self.assertEqual(review["status"], "passed")
        self.assertEqual(len(repairs), 1)
        prompt, payload = repairs[0]
        self.assertIn("technical error", [f["category"] for f in payload["findings"]])
        self.assertIn("resolved only by changing what the statement asserts", prompt)
        self.assertIn("remove that formula or value", prompt)


if __name__ == "__main__":
    unittest.main()
