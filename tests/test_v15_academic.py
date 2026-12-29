"""Regression tests for academic planning, evidence verification and independent review."""

import asyncio
import copy
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from portal.claim_checks import claim_issues, duplicate_label
from portal.pdf_engine import academic_plan, analysis_chain, checkpoints, evidence
from portal.pdf_engine import independent_review, research_ledger


TRUSS = {
    "type": "truss",
    "joints": [
        {"id": "A", "x": 0, "y": 0, "support": "pin", "fx": 0, "fy": 0},
        {"id": "B", "x": 6, "y": 0, "support": "roller", "fx": 0, "fy": 0},
        {"id": "C", "x": 3, "y": 4, "support": "none", "fx": 0, "fy": -120},
    ],
    "members": [["A", "B"], ["A", "C"], ["B", "C"]],
}

TIDAL = {
    "type": "chain",
    "assumptions": "Steady flow and constant conversion efficiency.",
    "inputs": {
        "rho": {"value": 1025, "unit": "kg/m^3", "meaning": "water density"},
        "A": {"value": 20, "unit": "m^2", "meaning": "swept area"},
        "v": {"value": 2.5, "unit": "m/s", "meaning": "flow speed"},
        "eta": {"value": 0.4, "unit": "1", "meaning": "conversion efficiency"},
        "t": {"value": 3600, "unit": "s", "meaning": "operating time"},
    },
    "steps": [
        {"symbol": "P", "label": "Converted power", "expression": "0.5 * rho * A * v**3 * eta", "unit": "kW"},
        {"symbol": "E", "label": "Energy", "expression": "P * t", "unit": "kWh"},
    ],
}

SECTIONS = [
    {"id": "0.0", "page": 0, "chapter": "Introduction", "requirement": "Introduce the subject"},
    {"id": "1.0", "page": 1, "chapter": "Analysis", "requirement": "Analyze the subject"},
]
PASSAGE = "Printers in fifteenth-century Europe distributed Latin and vernacular books through regional markets."
ENTRIES = [{
    "citation": 1, "title": "Printing and readership", "url": "https://doi.org/10.1234/printing",
    "passage": PASSAGE, "metadataStatus": "verified", "evidenceScope": "abstract only",
}]


def planning_answer(analysis=None, code=None):
    return {
        "researchQuestion": "How does the subject operate under stated conditions?",
        "objectives": ["Explain the mechanism and its limitations."],
        "method": "Compare documented evidence with the stated assumptions.",
        "sections": [
            {"id": "0.0", "heading": "Foundations", "objective": "Define the central concepts and context.", "sources": [1]},
            {"id": "1.0", "heading": "Analysis", "objective": "Examine the mechanism and its limiting conditions.", "sources": [1]},
        ],
        "sourceUse": [{"citation": 1, "relevant": True, "use": "Distribution of books", "quote": PASSAGE}],
        "limitations": [],
        "analysis": copy.deepcopy(analysis),
        "code": copy.deepcopy(code),
    }


class AnalysisTests(unittest.TestCase):
    def test_truss_member_forces_and_equilibrium(self):
        result = analysis_chain.solve(TRUSS)
        forces = {m["member"]: m["force"] for m in result["members"]}
        self.assertAlmostEqual(forces["AB"], 45)
        self.assertAlmostEqual(forces["AC"], -75)
        self.assertAlmostEqual(forces["BC"], -75)
        self.assertAlmostEqual(result["reactions"]["RAy"], 60)
        self.assertAlmostEqual(result["reactions"]["RBy"], 60)
        self.assertLess(result["residual"], 1e-8)
        self.assertIn("do not establish structural safety", " ".join(result["paragraphs"]))

    def test_asymmetric_truss_preserves_global_equilibrium(self):
        spec = copy.deepcopy(TRUSS)
        spec["joints"][2].update(x=2, fx=15, fy=-80)
        result = analysis_chain.solve(spec)
        self.assertAlmostEqual(result["reactions"]["RAx"] + 15, 0)
        self.assertAlmostEqual(result["reactions"]["RAy"] + result["reactions"]["RBy"], 80)
        self.assertAlmostEqual(result["reactions"]["RBy"] * 6, 80 * 2 + 15 * 4)

    def test_unstable_or_duplicate_truss_is_rejected(self):
        spec = copy.deepcopy(TRUSS)
        spec["joints"][2]["y"] = 0
        with self.assertRaises(ValueError):
            analysis_chain.solve(spec)
        spec = copy.deepcopy(TRUSS)
        spec["members"][2] = ["A", "B"]
        with self.assertRaises(ValueError):
            analysis_chain.solve(spec)

    def test_energy_chain_converts_units_and_shows_substitution(self):
        result = analysis_chain.solve(TIDAL)
        self.assertAlmostEqual(result["steps"][0]["value"], 64.0625)
        self.assertAlmostEqual(result["steps"][1]["value"], 64.0625)
        self.assertIn("1025", result["steps"][0]["substitution"])
        self.assertEqual(result["table"]["rows"][1][2], "64.062 kW")

    def test_incompatible_units_and_false_checks_fail(self):
        spec = copy.deepcopy(TIDAL)
        spec["steps"][0]["unit"] = "m"
        with self.assertRaisesRegex(ValueError, "Incompatible units"):
            analysis_chain.solve(spec)
        spec = copy.deepcopy(TIDAL)
        spec["checks"] = [{"label": "Conservation", "left": "P", "right": "2 * P"}]
        with self.assertRaisesRegex(ValueError, "consistency check failed"):
            analysis_chain.solve(spec)

    def test_expression_rejects_arbitrary_code(self):
        spec = copy.deepcopy(TIDAL)
        spec["steps"][0]["expression"] = "__import__('os').system('echo unsafe')"
        with self.assertRaises(ValueError):
            analysis_chain.solve(spec)

    def test_bloom_probability_and_tradeoff(self):
        spec = {
            "type": "chain",
            "assumptions": "Independent uniform hash functions.",
            "inputs": {
                "m": {"value": 1000, "unit": "1", "meaning": "bit count"},
                "n": {"value": 100, "unit": "1", "meaning": "inserted items"},
                "k": {"value": 7, "unit": "1", "meaning": "hash functions"},
            },
            "steps": [
                {"symbol": "f", "label": "False-positive probability",
                 "expression": "(1 - exp(-k * n / m))**k", "unit": "1"},
                {"symbol": "g", "label": "Doubled storage probability",
                 "expression": "(1 - exp(-k * n / (2 * m)))**k", "unit": "1"},
            ],
        }
        result = analysis_chain.solve(spec)
        first, second = [s["value"] for s in result["steps"]]
        self.assertAlmostEqual(first, (1 - math.exp(-0.7)) ** 7)
        self.assertLess(second, first)

    def test_truss_figure_survives_sanitization(self):
        from portal.pdf_engine.planner import _clean_fig_payload
        from portal.pdf_engine.graphics import figure_height

        payload = _clean_fig_payload("truss", {"spec": TRUSS})
        self.assertEqual(payload["spec"], TRUSS)
        self.assertGreater(figure_height("truss", payload, width=480), 0)
        with self.assertRaises(ValueError):
            _clean_fig_payload("truss", {"spec": {"joints": []}})


class AnalysisNotationTests(unittest.TestCase):
    def test_subscript_symbols_and_inequality_checks(self):
        spec = copy.deepcopy(TIDAL)
        spec["steps"][0]["symbol"] = "P_out"
        spec["steps"][1]["expression"] = "P_out * t"
        spec["checks"] = [
            {"label": "Power conversion limit", "left": "P_out", "right": "0.5 * rho * A * v**3",
             "relation": "<="},
        ]
        result = analysis_chain.solve(spec)
        self.assertEqual(result["steps"][0]["symbol"], "Pout")
        self.assertAlmostEqual(result["steps"][0]["value"], 64.0625)
        self.assertIn("≤", result["checks"][0])
        spec["checks"][0]["relation"] = ">"
        with self.assertRaisesRegex(ValueError, "consistency check failed"):
            analysis_chain.solve(spec)

    def test_unsupported_code_reports_specific_reason(self):
        from portal.pdf_engine.code_evidence import check_code, diagnostic

        code = "class Item:\n    pass"
        self.assertEqual(check_code(code)["status"], "not-executed")
        self.assertEqual(diagnostic(code), "Classes are unsupported.")
        checked = check_code("bits = [0] * 8\nindex = sum(ord(c) for c in 'url') % 8\nbits[index] = 1\nassert sum(bits) == 1")
        self.assertEqual(checked["status"], "executed")


class ChartRecoveryTests(unittest.TestCase):
    def test_unsupported_chart_is_rebuilt_from_verified_analysis(self):
        from portal.pdf_engine import planner
        from portal.pdf_engine.provenance import check_chart

        analysis = analysis_chain.solve(TRUSS)
        page = {
            "sections": [{"paragraphs": ["The illustrative model transfers loads through its members."]}],
            "diagram": {
                "type": "bar", "title": "Forces (kN)", "unit": "kN", "basis": "illustrative",
                "dataExplanation": "An unsupported set of illustrative forces.",
                "bars": [["AB", 10], ["AC", 20], ["BC", 30]],
            },
            "caption": "Comparison of illustrative member forces.",
        }
        spec = {"pageId": 7, "diagramType": "bar", "diagramSubject": "Results"}

        async def unexpected(*args, **kwargs):
            raise AssertionError("Verified chart recovery should not require another AI call.")

        with patch.object(planner, "_cached_call", unexpected):
            fig = asyncio.run(planner._checked_figure(
                page, spec, "mini", 0, "Truss bridge", analysis_chain.evidence_text(analysis),
                set(), analysis=analysis, prewriting={"objectives": [], "limitations": []},
            ))
        self.assertEqual(fig[3]["bars"], [["AB", 45.0], ["AC", 75.0], ["BC", 75.0]])
        text = page["_recoveredChartText"]
        check_chart(fig[3], text, analysis_chain.evidence_text(analysis))


class TableProvenanceTests(unittest.TestCase):
    def test_verified_table_values_are_accepted_as_evidence(self):
        from portal.pdf_engine.provenance import verify_claims

        result = analysis_chain.solve(TRUSS)
        contract = {"analysisSpec": TRUSS}
        plan = {
            "abstract": [],
            "body": [["Analysis", "", [
                ["table", copy.deepcopy(result["table"]["rows"]), [0.25] * 4, result["table"]["title"]]
            ]]],
        }
        token = evidence.active.set(contract)
        try:
            verify_claims(plan, "", "")
            plan["body"][0][2][0][1][1][2] = "999"
            with self.assertRaises(ValueError):
                verify_claims(plan, "", "")
        finally:
            evidence.active.reset(token)

    def test_removing_unsupported_table_rows_preserves_columns(self):
        from portal.pdf_engine.claim_recovery import verify_generated
        from portal.pdf_engine.report import Report

        plan = {
            "abstract": [],
            "body": [["Analysis", "", [[
                "table",
                [["Item", "Length (m)", "Force (kN)", "State"], ["AB", "987", "654", "Tension"]],
                [0.25] * 4, "Unsupported table",
            ]]]],
        }
        plan["body"][0][2][0] = tuple(plan["body"][0][2][0])

        async def call(*args):
            return {"replacements": []}

        asyncio.run(verify_generated(plan, "", "", [], "", call))
        table = plan["body"][0][2][0]
        self.assertTrue(all(len(row) == len(table[2]) for row in table[1]))
        Report.table_widths(table[1], table[2])


class PlanningTests(unittest.TestCase):
    def test_pipeline_is_enabled_by_default(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SRIT_ACADEMIC_PIPELINE", None)
            self.assertTrue(academic_plan.enabled())

    def test_qualitative_plan_does_not_force_mathematics(self):
        answer = planning_answer(TRUSS)
        result = academic_plan.validate(
            answer, SECTIONS, ENTRIES, "History of printing", ["interpretive"]
        )
        self.assertIsNone(result["analysis"])
        self.assertEqual(result["sourceUse"][0]["quote"], PASSAGE)

    def test_invented_source_quote_is_not_recorded(self):
        answer = planning_answer()
        answer["sourceUse"][0]["quote"] = "Every printer produced one million books annually."
        result = academic_plan.validate(
            answer, SECTIONS, ENTRIES, "History of printing", ["interpretive"]
        )
        self.assertEqual(result["sourceUse"], [])

    def test_missing_and_duplicate_objectives_fail(self):
        answer = planning_answer()
        answer["sections"][1]["objective"] = answer["sections"][0]["objective"]
        with self.assertRaisesRegex(ValueError, "repeats"):
            academic_plan.validate(answer, SECTIONS, ENTRIES, "History", ["interpretive"])
        answer["sections"].pop()
        with self.assertRaisesRegex(ValueError, "Missing section"):
            academic_plan.validate(answer, SECTIONS, ENTRIES, "History", ["interpretive"])

    def test_software_requires_executable_correct_code(self):
        code = {"language": "Python", "source": "values = [3, 1, 2]\nassert sorted(values) == [1, 2, 3]\nprint(sorted(values))"}
        result = academic_plan.validate(
            planning_answer(code=code), SECTIONS, ENTRIES, "Sorting algorithm", ["software"]
        )
        self.assertEqual(result["code"]["status"], "executed")
        self.assertEqual(result["code"]["output"], ["[1, 2, 3]"])
        code["source"] = "assert 1 == 2"
        with self.assertRaisesRegex(ValueError, "could not be executed"):
            academic_plan.validate(
                planning_answer(code=code), SECTIONS, ENTRIES, "Sorting algorithm", ["software"]
            )

    def test_missing_analysis_repairs_only_analysis(self):
        calls = []
        initial = planning_answer()

        async def call(prompt, payload):
            calls.append(prompt)
            if len(calls) == 1:
                self.assertEqual(payload["requiredAnalysis"], "truss")
                return copy.deepcopy(initial)
            self.assertTrue(prompt.startswith("ACADEMIC ANALYSIS REPAIR"))
            return {"analysis": copy.deepcopy(TRUSS), "code": None}

        with patch.object(academic_plan, "outline", return_value=SECTIONS):
            result = asyncio.run(academic_plan.create(
                {"kind": "mini", "input": "Design of a truss bridge", "notes": ""},
                [], {"disciplines": ["quantitative"]}, {"entries": ENTRIES},
                call, [], [], [],
            ))
        self.assertEqual(len(calls), 2)
        self.assertEqual(result["analysis"]["type"], "truss")
        self.assertEqual(result["sections"][0]["objective"], initial["sections"][0]["objective"])

    def test_experimental_and_historical_guidance(self):
        experimental = academic_plan.GUIDANCE["experimental"]
        for term in ("sampling", "controls", "contamination", "proposed protocol"):
            self.assertIn(term, experimental)
        self.assertIn("primary documents", academic_plan.GUIDANCE["interpretive"])


class ResearchTests(unittest.TestCase):
    metadata = {
        "doi": "10.1234/printing", "title": "Printing and readership",
        "authors": ["Smith"], "year": 2020,
    }

    def test_metadata_mismatch_is_detected_even_with_same_doi(self):
        url = "https://doi.org/10.1234/printing"
        good = "Smith (2020). Printing and readership."
        self.assertEqual(research_ledger.compare_metadata(good, url, self.metadata), [])
        bad = "Jones (2018). Quantum optics experiments."
        issues = research_ledger.compare_metadata(bad, url, self.metadata)
        self.assertTrue(any("title" in i for i in issues))
        self.assertTrue(any("year" in i for i in issues))
        author = research_ledger.compare_metadata(
            "Jones (2020). Printing and readership.", url, self.metadata
        )
        self.assertTrue(any("author" in i for i in author))
        retracted = dict(self.metadata, retracted=True)
        self.assertIn(
            "The publication has been retracted.",
            research_ledger.compare_metadata(good, url, retracted),
        )

    def test_historical_period_mismatch(self):
        metadata = dict(
            self.metadata, type="journal-article", venue="Historical Studies", registry="Crossref",
            abstract="This study examines printing in China during the eighteenth century.",
        )

        async def lookup(client, doi):
            return metadata

        with patch.object(research_ledger, "_crossref", lookup):
            result = asyncio.run(research_ledger.verify_source(
                None, 1, "Printing and readership", "https://doi.org/10.1234/printing",
                {}, "Printing in fifteenth-century Europe", ["interpretive"],
            ))
        self.assertTrue(result.get("periodMismatch"))
        self.assertEqual(result["evidenceScope"], "abstract only")


class ClaimTests(unittest.TestCase):
    def test_absolute_claims_and_ranges(self):
        for text in (
            "Tidal turbines provide 100% predictability.",
            "The system is completely safe.",
            "This method eliminates all errors.",
            "Typical efficiencies range from 35% to 45%.",
            "The bridge is structurally safe.",
        ):
            with self.subTest(text=text):
                self.assertTrue(claim_issues(text))

    def test_qualified_and_supported_claims(self):
        self.assertEqual(claim_issues("This calculation does not show that the bridge is safe."), [])
        self.assertEqual(
            claim_issues("Efficiencies range from 35% to 45%.", "Measured efficiencies were 35% to 45%."),
            [],
        )
        self.assertEqual(claim_issues("Assume an illustrative range of 2 to 4 m/s."), [])

    def test_duplicate_diagram_labels(self):
        self.assertTrue(duplicate_label("Hash Hashing"))
        self.assertTrue(duplicate_label("Filter Filter"))
        self.assertFalse(duplicate_label("Insert item into filter"))

    def test_presentation_rejects_unsupported_claim(self):
        from portal import ppt_generation
        from portal.ppt_content import SlideContentError

        with patch.dict(os.environ, {"SRIT_ACADEMIC_PIPELINE": "1"}):
            with self.assertRaises(SlideContentError):
                ppt_generation.validate_generated(
                    {
                        "title": "Tidal energy", "layout": "content",
                        "bullets": ["Tidal energy offers 100% predictability."],
                        "speakerNotes": "Tides follow astronomical cycles.",
                    },
                    simplicity="Balanced", default_layout="content",
                    context={"sources": [], "evidence": []}, index=1, total=4,
                )


def report_plan():
    plan = {
        "title": "Printing and readership",
        "abstract": [],
        "body": [
            ["Distribution", "", [
                ["h", "Distribution"],
                ["p", "European printers distributed books through regional markets [1]."],
            ]],
            ["Readership", "", [
                ["h", "Readership"],
                ["p", "Readers encountered both Latin scholarship and vernacular religious writing in printed collections."],
            ]],
            ["Conclusion", "", [
                ["h", "Conclusion"],
                ["p", "The surviving evidence supports a varied account of readership across European regions."],
            ]],
        ],
        "refs": ["Smith (2020). Printing and readership. https://doi.org/10.1234/printing"],
    }
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15, "disciplines": ["interpretive"],
        "researchLedger": copy.deepcopy(ENTRIES),
    })
    return plan


D = {"kind": "caseStudy", "input": "Printing and readership", "notes": ""}


def passing_review(payload):
    if "statements" in payload:
        return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
    reviews = {}
    for sid, section in payload["sections"].items():
        claims = []
        for block, content in section["blocks"].items():
            if not isinstance(content, str):
                continue
            if "[1]" in content:
                claims.append(dict(
                    block=block, claim=content, basis="published", citation=1, quote=PASSAGE,
                ))
            else:
                claims.append(dict(block=block, claim=content, basis="foundational"))
        reviews[sid] = dict(
            verdict="pass", assessment="The section addresses its heading.",
            claims=claims, findings=[],
        )
    return {"reviews": reviews}


class ReviewTests(unittest.TestCase):
    def test_complete_review_passes_without_generator_scores(self):
        plan = report_plan()
        plan["scorecard"] = {"score": 10}

        async def call(prompt, payload):
            self.assertNotIn("scorecard", payload)
            if prompt not in (independent_review.TECHNICAL_PROMPT, independent_review.ABSOLUTE_PROMPT):
                self.assertIn("sources", payload)
            return passing_review(payload)

        result, review = asyncio.run(independent_review.enforce(plan, D, call))
        self.assertEqual(review["status"], "passed")
        self.assertEqual(review["reviewedSections"], 3)
        self.assertEqual(review["contentHash"], independent_review.content_digest(result))

    def test_incomplete_review_never_passes(self):
        calls = []

        async def call(prompt, payload):
            calls.append(1)
            answer = passing_review(payload)
            answer["reviews"].pop(next(iter(answer["reviews"])))
            if len(calls) > 1:
                return {"reviews": {}}
            return answer

        with self.assertRaises(academic_plan.RecoverableAcademicError):
            asyncio.run(independent_review.enforce(report_plan(), D, call))
        self.assertEqual(len(calls), 2)

    def test_resume_reuses_only_completed_section_reviews(self):
        plan = report_plan()
        seen = []

        async def interrupted(prompt, payload):
            answer = passing_review(payload)
            seen.append(list(payload["sections"]))
            if len(seen) == 1:
                answer["reviews"].pop("s2.0")
                return answer
            return {"reviews": {}}

        async def resumed(prompt, payload):
            seen.append(list(payload["sections"]))
            return passing_review(payload)

        with tempfile.TemporaryDirectory() as tmp:
            with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
                with checkpoints.scope("partial-review", {"topic": "printing"}):
                    with self.assertRaises(academic_plan.RecoverableAcademicError):
                        asyncio.run(independent_review.review_sections(plan, D, interrupted))
                    result = asyncio.run(
                        independent_review.review_sections(plan, D, resumed)
                    )
                    self.assertEqual(seen[-1], ["s2.0"])
                    self.assertEqual(len(result), 3)
                    plan["body"][0][2][1][1] += " Merchants carried printed editions between towns."
                    asyncio.run(independent_review.review_sections(plan, D, resumed))
                    self.assertEqual(len(seen[-1]), 3)

    def test_paraphrased_paragraph_is_detected(self):
        plan = report_plan()
        plan["body"][0][2][1][1] = (
            "Commercial printers transported Latin manuscripts and vernacular books across European cities. "
            "Merchants financed workshops, purchased paper and distributed editions to universities."
        )
        plan["body"][1][2][1][1] = (
            "Merchants financed workshops and purchased paper across European cities. "
            "Commercial printers transported vernacular books and Latin manuscripts, distributing editions to universities."
        )
        findings = independent_review.deterministic(plan, D, {"1": ENTRIES[0]}, None)
        self.assertTrue(any(
            f["category"] == "repetition" and f["block"] == "2.1" for f in findings
        ), findings)

    def test_missing_citation_review_is_incomplete(self):
        plan = report_plan()
        inventory = independent_review.sections(plan, "caseStudy")
        answer = passing_review({"sections": inventory})
        first = next(iter(answer["reviews"]))
        answer["reviews"][first]["claims"][0]["basis"] = "foundational"
        # A cited foundational statement still needs an exact supporting quotation.
        accepted, errors = independent_review._validate_reviews(
            answer, inventory, {"1": ENTRIES[0]}, D, None
        )
        self.assertEqual(accepted[first]["verdict"], "pass")
        answer["reviews"][first]["claims"][0]["quote"] = "An invented quotation that is absent from this source."
        accepted, errors = independent_review._validate_reviews(
            answer, inventory, {"1": ENTRIES[0]}, D, None
        )
        self.assertEqual(accepted[first]["verdict"], "pass")
        self.assertIn("regional markets", accepted[first]["claims"][0]["quote"])
        answer["reviews"][first]["claims"][0]["quote"] = ""
        accepted, errors = independent_review._validate_reviews(
            answer, inventory, {"1": ENTRIES[0]}, D, None
        )
        self.assertNotIn(first, accepted)
        self.assertTrue(any("citation review missing" in e for e in errors))
        answer["reviews"][first]["claims"] = []
        accepted, errors = independent_review._validate_reviews(
            answer, inventory, {"1": ENTRIES[0]}, D, None
        )
        self.assertNotIn(first, accepted)
        self.assertTrue(any("citation review missing" in e for e in errors))

    def test_abbreviated_quotes_require_exact_ordered_fragments(self):
        match = independent_review._quote_matches
        self.assertTrue(match(
            "Printers in fifteenth-century Europe ... distributed Latin and vernacular books", PASSAGE
        ))
        self.assertFalse(match(
            "distributed Latin and vernacular books ... Printers in fifteenth-century Europe", PASSAGE
        ))
        self.assertFalse(match(
            "Printers in fifteenth-century Europe ... guaranteed universal literacy", PASSAGE
        ))

    def test_proposed_study_cannot_report_projected_findings(self):
        plan = report_plan()
        plan["body"][1][2][0][1] = "7.1 Results"
        plan["body"][1][2][1][1] = (
            "The projections demonstrate that stratified sampling reduces measurement error."
        )
        proposed = dict(D, notes="No field measurements have been collected.")
        findings = independent_review.deterministic(plan, proposed, {"1": ENTRIES[0]}, None)
        self.assertTrue(any(f["category"] == "proposed work" for f in findings), findings)
        plan["body"][1][2][1][1] = (
            "If the hypothesis is correct, stratified sampling would reduce measurement error."
        )
        findings = independent_review.deterministic(plan, proposed, {"1": ENTRIES[0]}, None)
        self.assertFalse(any(f["category"] == "proposed work" for f in findings), findings)

    def test_invented_supporting_quote_blocks_claim(self):
        inventory = independent_review.sections(report_plan(), "caseStudy")
        answer = passing_review({"sections": inventory})
        first = next(iter(answer["reviews"]))
        answer["reviews"][first]["claims"][0]["quote"] = "This quotation does not occur in the source."
        accepted, _ = independent_review._validate_reviews(
            answer, inventory, {"1": ENTRIES[0]}, D, None
        )
        self.assertEqual(accepted[first]["verdict"], "pass")
        self.assertIn("regional markets", accepted[first]["claims"][0]["quote"])

    def test_duplicate_content_and_missing_conclusion(self):
        plan = report_plan()
        repeated = "Readers encountered both Latin scholarship and vernacular religious writing in printed collections."
        plan["body"][0][2][1][1] = repeated
        plan["body"][2][0] = "Further discussion"
        plan["body"][2][2][0][1] = "Further discussion"
        findings = independent_review.deterministic(plan, D, {"1": ENTRIES[0]}, None)
        categories = {f["category"] for f in findings}
        self.assertIn("repetition", categories)
        self.assertIn("missing conclusion", categories)
        duplicate = next(f for f in findings if f["category"] == "repetition")
        self.assertEqual(duplicate["section"], "Readership")
        self.assertEqual(duplicate["page"], 3)

    def test_targeted_repair_rechecks_dependencies(self):
        plan = report_plan()
        original = copy.deepcopy(plan)
        plan["body"][1][2][1][1] = "Printed books are completely safe for every reader."
        reviewed = []
        rendered = []

        async def call(prompt, payload):
            if prompt.startswith("TARGETED ACADEMIC REPAIR"):
                self.assertEqual(list(payload["blocks"]), ["2.1"])
                return {"changes": {"2.1": original["body"][1][2][1][1]}}
            if prompt not in (independent_review.TECHNICAL_PROMPT, independent_review.ABSOLUTE_PROMPT):
                reviewed.append(list(payload["sections"]))
            return passing_review(payload)

        async def rerender(candidate):
            rendered.append(copy.deepcopy(candidate))
            return candidate

        with patch.object(independent_review, "validate_content", side_effect=lambda p, d: p):
            result, review = asyncio.run(
                independent_review.enforce(plan, D, call, rerender=rerender)
            )
        self.assertEqual(review["status"], "passed")
        self.assertEqual(
            [[list(b) for b in page[2]] for page in result["body"]],
            [[list(b) for b in page[2]] for page in original["body"]],
        )
        self.assertEqual(reviewed[1], ["s2.0", "s3.0"])
        self.assertEqual(len(rendered), 1)

    def test_unresolved_findings_are_saved_and_rejected(self):
        plan = report_plan()
        plan["body"][1][2][1][1] = "Printed books are completely safe for every reader."

        async def call(prompt, payload):
            if prompt.startswith("TARGETED ACADEMIC REPAIR"):
                return {"changes": {}}
            return passing_review(payload)

        with tempfile.TemporaryDirectory() as tmp:
            with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
                with checkpoints.scope("test-review", {"topic": "printing"}):
                    job = checkpoints.current.get()
                    with self.assertRaises(academic_plan.RecoverableAcademicError):
                        asyncio.run(independent_review.enforce(plan, D, call))
                    saved = job.get("independent-review-unresolved-v15")
                    self.assertTrue(saved["findings"])
                    self.assertEqual(len(saved["history"]), 3)

    def test_tampered_evidence_is_rejected(self):
        plan = report_plan()
        plan["evidenceContract"]["researchLedger"][0]["passage"] = "Changed evidence."
        with self.assertRaises(academic_plan.RecoverableAcademicError):
            independent_review.source_evidence(plan, D)


class PaginationTests(unittest.TestCase):
    def test_seminar_exhibit_policy_is_explicit(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / "static" / "tools" / "assignments.js").read_text(encoding="utf-8")
        self.assertIn("additional photo exhibit page", script)
        self.assertIn("Each exhibit page holds up to two photos.", script)


if __name__ == "__main__":
    unittest.main()
