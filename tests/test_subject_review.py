from unittest import TestCase, IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from portal.pdf_engine.subject_review import (
    assess,
    compute,
    illustration,
    validate_example,
    choose_figure,
    review,
)

SPEC = dict(
    output="F",
    expression="m * a",
    variables={"m": dict(value=2000, unit="g"), "a": dict(value=4, unit="m/s^2")},
    unit="N",
    assumption="Use a small rolling cart and neglect surface friction.",
)


class SubjectTests(TestCase):
    def test_units(self):
        self.assertEqual(compute(SPEC)["value"], 8)
        self.assertEqual(compute(dict(SPEC, unit="mN"))["value"], 8000)
        for expr in [
            "m + a",
            "m/a",
            "m**999*a",
            "m//a",
            "m(a)",
            "__import__('os')",
            "m * b",
            "m * a + 2",
        ]:
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                compute(dict(SPEC, expression=expr))
        with self.assertRaises(ValueError):
            compute(dict(SPEC, unit="Hz"))

    def test_visible(self):
        plan = dict(workedFormula=SPEC, body=[("", "", [("p", illustration(SPEC))])])
        self.assertIn("8 N", validate_example(plan))
        self.assertTrue(plan["workedSteps"])
        for bad in ["8 Hz", "18 N", "0.8 N"]:
            plan["body"][0][2][0] = ("p", illustration(SPEC).replace("8 N", bad))
            with self.assertRaises(ValueError):
                validate_example(plan)

    def test_visual(self):
        for label, expected in [
            ("State transitions", "state"),
            ("Data flow", "architecture"),
            ("Competing interpretations", "compare"),
            ("Protocol steps", "flow"),
            ("Foreign keys", "er"),
        ]:
            self.assertEqual(choose_figure(label, "architecture"), expected)

    def test_passage(self):
        quote = "The assessed population includes only adults."
        blocks = {"1.0": ["p", "Only adults participated [1]."]}
        refs = {"1": dict(abstract=quote)}
        row = dict(level=2, finding="Population is explicitly scoped.")
        response = dict(checks={"1.0": row})
        self.assertEqual(assess(blocks, refs, response)["1.0"]["level"], 1)
        row["support"] = [dict(ref="1", quote=quote)]
        self.assertEqual(assess(blocks, refs, response)["1.0"]["level"], 2)
        with self.assertRaises(ValueError):
            assess(blocks, {}, response)
        with self.assertRaises(ValueError):
            assess(blocks, refs, dict(checks={}))
        row["support"][0]["quote"] = "Invented passage about respondents."
        with self.assertRaises(ValueError):
            assess(blocks, refs, response)


class ReviewerTests(IsolatedAsyncioTestCase):
    async def test_no_layout_credit(self):
        sentence = "Proposed interviews could compare conflicting accounts across archives before attributing disputed recollections to individual community members."
        plan = dict(
            title="Oral history",
            body=[("", "", [("p", sentence), ("p", sentence + " [2]")])],
        )
        row = dict(level=2, finding="This is proposed evidence collection.")
        call = AsyncMock(side_effect=[{}, dict(checks={"1.0": row, "1.1": row})])
        verdict = await review(plan, call)
        self.assertEqual(call.await_count, 2)
        self.assertEqual(verdict["rubricScore"], 5)
        self.assertEqual(verdict["flagged"], 1)

    async def test_extra_context_findings_do_not_discard_complete_review(self):
        plan = dict(
            title="Oral history",
            body=[("", "", [
                ("p", "Proposed interviews could compare conflicting accounts."),
                ("p", "Archival records could establish the chronology of events."),
            ])],
        )
        row = dict(level=2, finding="This is proposed evidence collection.")
        call = AsyncMock(side_effect=[
            dict(checks={"1.0": row}),
            dict(checks={"1.0": row, "1.1": row}),
        ])
        verdict = await review(plan, call)
        self.assertEqual(verdict["status"], "automated")
        self.assertEqual(set(verdict["ledger"]), {"1.0", "1.1"})

        missing = AsyncMock(return_value=dict(checks={"1.0": row, "9.9": row}))
        with self.assertRaisesRegex(ValueError, "did not cover every block"):
            await review(plan, missing)

    async def test_planner_checks_example_with_no_draft_notes(self):
        from portal.pdf_engine import planner
        from tests.test_pdf_contracts import _mock_ai_provider

        spec = dict(
            output="D",
            expression="v * t",
            variables={"v": dict(value=5, unit="m/s"), "t": dict(value=10, unit="s")},
            unit="m",
            assumption="Illustrative uniform travel across a level surveying line.",
        )

        async def fake(instruction, payload, search=False):
            result = await _mock_ai_provider(instruction, payload, search)
            if not search and isinstance(result, dict):
                if "abstract" in result:
                    result["workedFormula"] = spec
                for page in result.get("pages", []):
                    for sec in page.get("sections", []):
                        sec.pop("equation", None)
                        sec["paragraphs"] = [
                            p.removeprefix(
                                "Computed rise equals 28.87 m above instrument level [1]. "
                            )
                            for p in sec["paragraphs"]
                        ]
                    if page["pageId"] == 4:
                        page["sections"][0]["paragraphs"][
                            0
                        ] += " Illustrative distance at 5 m/s for 10 s is 50 m."
                        page["sections"][0]["equation"] = "D = v * t"
            return result

        with patch.object(planner, "provider_call", fake):
            result = await planner.automatic_async(
                dict(
                    input="Trigonometry",
                    modeInput="topic",
                    pages=9,
                    kind="caseStudy",
                    notes="",
                )
            )
        self.assertEqual(result["workedFormula"], spec)
        self.assertTrue(result["workedSteps"])
