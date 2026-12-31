"""An analysis repair must not discard verified code for an invalid replacement."""

import asyncio
import copy
import unittest
from unittest.mock import patch

from portal.pdf_engine import academic_plan
from tests.test_v15_academic import ENTRIES, SECTIONS, TIDAL, planning_answer

VALID = "values = [3, 1, 2]\nassert sorted(values) == [1, 2, 3]\nprint(sorted(values))"
OVERLONG = "\n".join(f"x{i} = {i}" for i in range(academic_plan.CODE_LINES + 1)) + "\nassert x0 == 0"


class RepairKeepsCodeTests(unittest.TestCase):
    def plan(self, repair_code):
        calls = []

        async def call(prompt, payload):
            calls.append(prompt)
            if len(calls) == 1:
                return planning_answer(code={"language": "Python", "source": VALID})
            self.assertTrue(prompt.startswith("ACADEMIC ANALYSIS REPAIR"))
            return {"analysis": copy.deepcopy(TIDAL), "code": {"language": "Python", "source": repair_code}}

        with patch.object(academic_plan, "outline", return_value=SECTIONS):
            result = asyncio.run(academic_plan.create(
                {"kind": "mini", "input": "Tidal energy yield calculator", "notes": ""},
                [], {"disciplines": ["quantitative", "software"]}, {"entries": ENTRIES},
                call, [], [], [],
            ))
        return result, calls

    def test_verified_code_survives_an_overlong_replacement(self):
        result, calls = self.plan(OVERLONG)
        self.assertEqual(len(calls), 2)
        self.assertEqual(result["code"]["source"], VALID)
        self.assertEqual(result["analysis"]["type"], "chain")

    def test_code_only_failure_requests_only_code(self):
        calls = []

        async def call(prompt, payload):
            calls.append((prompt, payload))
            if len(calls) == 1:
                return planning_answer(copy.deepcopy(TIDAL), code={"language": "Python", "source": OVERLONG})
            return {"code": {"language": "Python", "source": VALID}}

        with patch.object(academic_plan, "outline", return_value=SECTIONS):
            result = asyncio.run(academic_plan.create(
                {"kind": "mini", "input": "Tidal energy yield calculator", "notes": ""},
                [], {"disciplines": ["quantitative", "software"]}, {"entries": ENTRIES},
                call, [], [], [],
            ))
        self.assertEqual(len(calls), 2)
        prompt, payload = calls[1]
        self.assertTrue(prompt.startswith("ACADEMIC CODE REPAIR"))
        self.assertIn(academic_plan.CODE_LIMIT_MESSAGE, prompt)
        self.assertEqual(payload["verifiedAnalysis"], TIDAL)
        self.assertEqual(result["code"]["source"], VALID)
        self.assertEqual(len(result["analysis"]["steps"]), 2)

    def test_valid_replacement_code_is_accepted(self):
        replacement = "values = [2, 1]\nassert sorted(values) == [1, 2]\nprint(sorted(values))"
        result, _ = self.plan(replacement)
        self.assertEqual(result["code"]["source"], replacement)


if __name__ == "__main__":
    unittest.main()
