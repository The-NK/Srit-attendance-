"""Offline reproductions of the three student-facing generation failures."""

import ast
import copy
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from portal import routes_assignments as routes
from portal.pdf_engine import academic_plan as planning, checkpoints, evidence, provenance
from portal.pdf_engine import semantic_v9 as semantics
from portal.pdf_engine.claim_recovery import verify_generated
from portal.pdf_engine.code_evidence import check_code
from portal.pdf_engine.performance_recovery import repair_performance
from portal.reliability import ReliabilityError
from tests.test_v15_academic import ENTRIES, SECTIONS, planning_answer

CODE = "values = [3, 2, 1]\nassert sorted(values) == [1, 2, 3]\nprint(sorted(values))"
VERBOSE = ("# Explain the implementation\n" * 18) + CODE
TOO_LONG = "\n".join(f"v{i} = {i}" for i in range(20)) + "\n" + CODE
BAD = "The query latency was 0.5 s."
CLAIM = "We observed a delay of 20 ms."
URL = "https://doi.org/10.1234/latency"


def report(text):
    return dict(abstract=[], body=[("Analysis", "", [("p", text)])], refs=["Study " + URL])


def body(plan):
    return plan["body"][0][2]


def answer(source):
    return planning_answer(code={"language": "Python", "source": source})


async def create(call, topic="Sorting algorithms", kind="mini"):
    with patch.object(planning, "outline", return_value=SECTIONS):
        return await planning.create(
            {"kind": kind, "input": topic, "notes": ""}, [], {"disciplines": ["software"]},
            {"entries": ENTRIES}, call, [], [], [],
        )


class CodeRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_long_code_is_compacted_locally_and_executed(self):
        model = AsyncMock(return_value=answer(VERBOSE))
        result = await create(model)
        self.assertEqual(model.await_count, 1)
        self.assertEqual(result["code"]["source"], CODE)
        self.assertEqual(result["code"]["output"], ["[1, 2, 3]"])
        self.assertEqual(result["code"]["status"], "executed")

    async def test_wrapping_preserves_the_entire_program(self):
        source = "values = " + repr(list(range(30))) + "\nassert sum(values) == 435\nprint(sum(values))"
        fitted = planning.fit_generated_code(source)
        self.assertNotEqual(source, fitted)
        self.assertEqual(ast.dump(ast.parse(fitted)), ast.dump(ast.parse(source)))
        self.assertEqual(check_code(fitted)["output"], ["435"])
        self.assertFalse(planning.code_size_issue(fitted))
        self.assertEqual(planning.fit_generated_code(fitted), fitted)

    async def test_exact_width_boundaries_and_literals(self):
        line = "x = '" + "a" * 69 + "'"
        self.assertEqual(len(line), 75)
        self.assertFalse(planning.code_size_issue(line))
        self.assertTrue(planning.code_size_issue(line + " "))
        text = "label = '" + "literal, " * 18 + "'\nassert label"
        self.assertEqual(planning.fit_generated_code(text), text)
        self.assertTrue(planning.code_size_issue(text))
        self.assertTrue(planning.code_size_issue("\n".join(["x = 1"] * 19)))
        self.assertTrue(planning.code_size_issue("\n".join(["# " + "a"*65] * 17)))

    async def test_no_truncation_or_skipping_execution(self):
        for source in (TOO_LONG, VERBOSE + "\nassert False", VERBOSE + "\nimport os"):
            with self.subTest(source=source[-18:]), self.assertRaises(planning.CodeIssue):
                planning.validate(answer(source), SECTIONS, ENTRIES, "Sorting", ["software"])
        self.assertEqual(planning.fit_generated_code(TOO_LONG), TOO_LONG)

    async def test_code_only_model_repair_has_specific_limits(self):
        model = AsyncMock(side_effect=[answer(TOO_LONG), {"code": {"source": CODE}}])
        result = await create(model)
        self.assertEqual(model.await_count, 2)
        prompt, payload = model.await_args.args
        self.assertTrue(prompt.startswith("ACADEMIC CODE REPAIR"))
        self.assertEqual(payload["limits"]["maximumColumns"], 75)
        self.assertGreater(payload["limits"]["previousLines"], 18)
        self.assertEqual(result["code"]["source"], CODE)
        self.assertEqual(result["objectives"], answer(TOO_LONG)["objectives"])

    async def test_resume_revalidates_pending_outline_without_regenerating_it(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            checkpoints.db, "get_db_path", return_value=folder + "/test.db"
        ):
            with checkpoints.scope("test", "same"):
                job = checkpoints.current.get()
                job.put("verified-research-v15:fixture", {"ok": True})
                model = AsyncMock(return_value=answer(TOO_LONG))
                with self.assertRaises(planning.CodeRepairIncomplete) as exc:
                    await create(model)
                self.assertNotIn("76", str(exc.exception))
                self.assertEqual(model.await_count, 3)
                self.assertIsNone(job.get("validated_plan"))
                pending = next(k for k in job.data if k.startswith("pending-code-v1:"))
                self.assertIsNotNone(job.get(pending))
            with checkpoints.scope("test", "same"):
                model = AsyncMock(return_value={"code": {"source": CODE}})
                plan = await create(model)
                self.assertEqual(model.await_count, 1)
                self.assertTrue(model.await_args.args[0].startswith("ACADEMIC CODE REPAIR"))
                self.assertEqual(plan["code"]["output"], ["[1, 2, 3]"])
                job = checkpoints.current.get()
                self.assertIsNone(job.get(pending))
                self.assertEqual(job.get("verified-research-v15:fixture"), {"ok": True})

    async def test_saved_code_uses_the_same_execution_checks(self):
        saved = {"code": {"source": VERBOSE}, "analysis": None}
        model = AsyncMock()
        fixed = await planning.repair_saved_code(saved, {"input": "Sorting"}, model, planning.CODE_LIMIT_MESSAGE)
        self.assertEqual(fixed["code"]["source"], CODE)
        self.assertEqual(saved["code"]["source"], VERBOSE)
        model.assert_not_awaited()


class MetricRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_later_check_catches_time_even_after_provenance_passes(self):
        plan = report(BAD)
        provenance.verify_claims(plan, "", "Illustration: 0.5 s.")
        with self.assertRaisesRegex(semantics.PerformanceEvidenceError, "Unsupported performance quantity 0.5 s"):
            semantics.validate_semantics(plan)
        await verify_generated(plan, "", "Illustration: 0.5 s.", [], "", AsyncMock())
        self.assertIn("measure latency", body(plan)[0][1])
        self.assertNotIn("0.5 s", body(plan)[0][1])
        self.assertFalse(plan["quantitySources"])
        semantics.validate_semantics(plan)

    async def test_three_failures_in_one_generation_without_optional_input(self):
        for kind in ("mini", "caseStudy", "seminar"):
            with self.subTest(kind=kind):
                model = AsyncMock(return_value=answer(VERBOSE))
                checked = await create(model, kind=kind)
                plan = report(CLAIM + " " + BAD)
                plan["generatedFor"] = {"kind": kind}
                body(plan).append(("code", checked["code"]["source"]))
                await verify_generated(plan, "", "", [], "", model)
                self.assertEqual(model.await_count, 1)
                self.assertNotIn(CLAIM, body(plan)[0][1])
                self.assertNotIn(BAD, body(plan)[0][1])
                self.assertEqual(body(plan)[1], ("code", CODE))
                self.assertEqual(evidence.integrity_issues(plan, {}), [])
                provenance.verify_claims(plan, "")
                semantics.validate_semantics(plan)
                before = copy.deepcopy(plan)
                await verify_generated(plan, "", "", [], "", model)
                self.assertEqual(plan, before)
                self.assertEqual(model.await_count, 1)

    async def test_table_cells_citations_and_units(self):
        token = evidence.active.set({"researchLedger": [{
            "citation": 1, "url": URL, "metadataStatus": "verified",
            "passage": "The study reports a latency of 500 ms.",
        }]})
        self.addCleanup(evidence.active.reset, token)
        cited = "The study reports a latency of 0.5 s [1]."
        plan = report(cited + " " + BAD)
        plan["abstract"] = [("table", [
            ["Platform", "Latency (s)"], ["Study", "0.5 [1]"], ["Prototype", "0.5"],
        ], [0.5, 0.5], "Comparison")]
        await verify_generated(plan, "", "", [], "", AsyncMock())
        self.assertTrue(body(plan)[0][1].startswith(cited))
        self.assertEqual(plan["abstract"][0][1][1], ["Study", "0.5 [1]"])
        self.assertEqual(plan["abstract"][0][1][2], ["Prototype", "Test required"])
        self.assertFalse(semantics.performance_claim_issues(plan))

    async def test_verified_or_irrelevant_values_are_unchanged(self):
        original = report("Set the sampling interval to 0.5 s. Latency varies with load.")
        self.assertFalse(repair_performance(original, ""))
        plan = report("An illustrative model calculates latency of 0.5 s.")
        plan["numericEvidence"] = [dict(
            basis="computed", value="0.5", unit="s",
            inputs="Two durations of 0.25 s", derivation="0.25 + 0.25 = 0.5",
        )]
        before = copy.deepcopy(plan)
        await verify_generated(plan, "Two intervals of 0.25 s.", "", [], "", AsyncMock())
        self.assertEqual(body(plan), body(before))
        self.assertFalse(semantics.performance_claim_issues(plan))

    async def test_exact_recomputed_step_protects_only_that_calculation(self):
        step = "Response time: t = d / v = 1 / 2 = 0.5 s."
        plan = report(step)
        plan["academicPlan"] = {"analysis": {"paragraphs": ["Inputs.", step]}}
        self.assertTrue(semantics.performance_claim_issues(plan))
        token = evidence.active.set({"analysisSpec": {"type": "chain"}})
        self.addCleanup(evidence.active.reset, token)
        solved = {"type": "chain", "paragraphs": ["Inputs.", step]}
        with patch("portal.pdf_engine.analysis_chain.solve", return_value=solved) as solver:
            self.assertFalse(semantics.performance_claim_issues(plan))
            solver.assert_called_once()
            self.assertTrue(semantics.performance_claim_issues(report("We measured a response time of 0.5 s.")))
            self.assertTrue(semantics.performance_claim_issues(report(step.replace("0.5 s", "0.4 s"))))

    async def test_citation_in_the_next_sentence_does_not_support_a_timing_claim(self):
        plan = report(BAD + " A paper describes query evaluation [1].")
        plan["numericEvidence"] = [{"basis": "cited", "value": "0.5", "unit": "s",
                                    "citation": "[1]", "url": URL}]
        self.assertTrue(semantics.performance_claim_issues(plan))
        with self.assertRaises(semantics.PerformanceEvidenceError):
            semantics.validate_semantics(plan)

    async def test_mixed_or_user_supplied_content_is_not_overwritten(self):
        for text, notes in (
            ("The response time target is 0.5 s.", "Target 0.5 s."),
            ("The query latency was 0.5 s for 100 records.", ""),
            (BAD + " Therefore this is faster.", ""),
        ):
            plan = report(text)
            before = copy.deepcopy(plan)
            with self.assertRaises(semantics.PerformanceEvidenceError):
                repair_performance(plan, notes)
            self.assertEqual(plan, before)

    async def test_edited_or_unresolved_claims_get_safe_job_response(self):
        for error, code, status in (
            (planning.CodeRepairIncomplete("The example needs repair."), "GENERATED_CODE_REPAIR_INCOMPLETE", 503),
            (semantics.PerformanceEvidenceError("Private figure", {(1, 0, 0, None): set()}),
             "PERFORMANCE_EVIDENCE_REQUIRED", 422),
        ):
            d = dict(kind="mini", input="Sorting", pages=24, modeInput="topic", source="ai", style="modern")
            req = SimpleNamespace(style="modern", action="generate")
            with patch.object(routes, "_prepare_render_input", return_value=d), patch.object(
                routes, "build_plan_async", side_effect=error
            ), self.assertRaises(ReliabilityError) as ctx:
                await routes._render_impl("owner", "draft", req, None, {"draft": {}, "pinnedTemplate": {}})
            msg, details = routes._safe_job_error(ctx.exception)
            self.assertEqual(ctx.exception.status_code, status)
            self.assertEqual(details["code"], code)
            self.assertNotIn("Private figure", msg)
            self.assertNotIn("Shorten the code", msg)
            self.assertNotIn("Retry to continue", msg)
            self.assertNotIn("Supporting facts", msg)
            self.assertNotIn("Verified References", msg)
