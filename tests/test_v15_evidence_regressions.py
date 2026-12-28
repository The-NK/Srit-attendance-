import asyncio
import copy
import unittest
from unittest.mock import patch

import httpx

from portal.pdf_engine import evidence, independent_review, planner, provenance, quality_gate, research_ledger


class PublishedQuantityTests(unittest.TestCase):
    def setUp(self):
        self.url = "https://doi.org/10.1234/turbine"
        self.contract = {
            "researchLedger": [{
                "citation": 1, "url": self.url, "metadataStatus": "verified",
                "passage": "The recorded angular velocity typically varies by 2.5% during testing.",
            }],
        }

    def verify(self, blocks):
        plan = {
            "abstract": [],
            "body": [("Analysis", "", blocks)],
            "refs": ["Published turbine study. " + self.url],
        }
        token = evidence.active.set(self.contract)
        try:
            provenance.verify_claims(plan, "", "")
        finally:
            evidence.active.reset(token)
        return plan

    def test_cited_published_measurement_is_accepted(self):
        plan = self.verify([("p", "The published study recorded a variation of 2.5% [1].")])
        self.assertEqual(plan["quantitySources"][0]["source"], self.url)

    def test_uncited_changed_and_first_person_measurements_fail(self):
        for text in (
            "The recorded variation was 2.5%.",
            "The published study recorded a variation of 3.5% [1].",
            "We recorded a variation of 2.5% [1].",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.verify([("p", text)])
        with self.assertRaises(ValueError):
            self.verify([
                ("p", "The published study reported a variation of 2.5% [1]."),
                ("p", "Every turbine varies by 2.5%."),
            ])


class ProgramListCitationTests(unittest.TestCase):
    def test_code_lists_are_distinct_from_citations(self):
        code = "b, ss = [0]*100, [3, 7]\nassert len(ss) == 2"
        pages = [
            {"text": "Cover"},
            {"text": "The algorithm stores values [1]. " + code.replace("\n", " ")},
            {"text": "References\n[1] A published source."},
        ]

        def split(page, kind):
            if page["text"].startswith("References"):
                return "", [(1, "A published source.")]
            return page["text"], []

        with patch.object(quality_gate, "_split_references", side_effect=split):
            errors, warnings = [], []
            quality_gate._audit_references(pages, "caseStudy", errors, warnings, {2: [code]})
            self.assertEqual(errors, [])
            pages[1]["text"] += " Another statement cites a missing source [7]."
            quality_gate._audit_references(pages, "caseStudy", errors, warnings, {2: [code]})
            self.assertTrue(any("[7]" in e for e in errors), errors)

    def test_inline_program_lists_survive_citation_cleaning(self):
        text = "Testing confirms that add('a', [3, 7]) inserts two values [1]."
        self.assertEqual(planner._sanitize_citations(text, 3), text)
        with self.assertRaises(ValueError):
            planner._sanitize_citations("This statement cites an absent source [7].", 3)
        plan = {
            "abstract": [],
            "body": [("Code", "", [("code", "values = [3, 7]\nassert values[0] == 3")])],
        }
        section = next(iter(independent_review.sections(plan, "caseStudy").values()))
        self.assertEqual(section["codeBlocks"], ["1.0"])


class ArchiveRelevanceTests(unittest.TestCase):
    def test_archive_matching_only_location_is_rejected(self):
        requested = []

        def handler(request):
            requested.append(str(request.url))
            return httpx.Response(200, json={"response": {"docs": [{
                "identifier": "museum",
                "title": "Museums of Europe",
                "year": 1500,
            }]}})

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await research_ledger.archival_sources(
                    client, "The spread of movable type printing in fifteenth-century Europe"
                )

        self.assertEqual(asyncio.run(run()), [])
        self.assertEqual(len(requested), 1)

    def test_archive_excerpt_must_address_subject_and_period(self):
        cases = [
            (
                "The Salt March and civil disobedience in India in 1930",
                "India on the march", 1930,
                "We invited you to visit the villages of India and meet the people who live there. "
                "The visitors travelled through the country and wrote about the landscape and the customs of the villages.",
                False,
            ),
            (
                "The Salt March and civil disobedience in India in 1930",
                "The Salt March in India", 1930,
                "The Salt March brought together participants who opposed the tax on salt. "
                "The participants described their journey and explained why they joined the campaign of civil disobedience.",
                True,
            ),
            (
                "The spread of movable type printing in fifteenth-century Europe",
                "Specimens of printing type", 1891,
                "Movable type printing allows a workshop to reproduce the same text in many copies. "
                "The workshop arranges the letters and prepares each page before operating the press.",
                False,
            ),
            (
                "The spread of movable type printing in fifteenth-century Europe",
                "History of printing type", 1891,
                "Movable type printing spread through Europe during the fifteenth century. "
                "Printers established workshops in several cities and sold books to readers, merchants and religious institutions.",
                True,
            ),
            (
                "The Industrial Revolution in Lancashire",
                "Industrial towns of Lancashire before the revolution", 1890,
                "The industrial towns of Lancashire grew slowly before the revolution of 1688. "
                "After the revolution, merchants in the towns of Lancashire traded wool and built new industrial halls.",
                False,
            ),
            (
                "The Industrial Revolution in Lancashire",
                "The Industrial Revolution in Lancashire", 1890,
                "The Industrial Revolution transformed Lancashire as cotton mills replaced domestic spinning. "
                "Mill towns in Lancashire grew rapidly, and the industrial workforce moved from farms into the towns.",
                True,
            ),
        ]
        for topic, title, year, passage, accepted in cases:
            with self.subTest(title=title):
                def handler(request):
                    if request.url.path.endswith("advancedsearch.php"):
                        return httpx.Response(200, json={"response": {"docs": [{
                            "identifier": "sample", "title": title, "year": year,
                        }]}})
                    if request.url.path.startswith("/metadata/"):
                        return httpx.Response(200, json={"files": [{"name": "sample_djvu.txt"}]})
                    return httpx.Response(200, text=passage)

                async def run():
                    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                        return await research_ledger.archival_sources(client, topic)

                self.assertEqual(bool(asyncio.run(run())), accepted)

    def test_saved_research_with_an_archive_from_an_older_rule_is_rebuilt(self):
        archive = {"type": "archival text", "title": "Industrial towns of Lancashire"}
        article = {"type": "article", "title": "Cotton mills of Lancashire"}
        self.assertIn("archival text", research_ledger.saved_research_issue({"entries": [article, archive]}))
        current = {"entries": [article, archive], "archiveCheck": research_ledger.ARCHIVE_CHECK}
        self.assertEqual(research_ledger.saved_research_issue(current), "")
        self.assertEqual(research_ledger.saved_research_issue({"entries": [article]}), "")


class CalculationDisplayTests(unittest.TestCase):
    def test_correct_rounding_of_calculated_values(self):
        from tests.test_v15_academic import TIDAL

        spec = copy.deepcopy(TIDAL)
        spec["steps"][0]["unit"] = "W"
        token = evidence.active.set({"analysisSpec": spec})
        try:
            def verify(text):
                provenance.verify_claims(
                    {"abstract": [], "body": [("Analysis", "", [("p", text)])]}, "", ""
                )
            verify("The illustrative turbine converts 64.1 kW.")
            verify("The illustrative turbine converts 64063 W.")
            with self.assertRaises(ValueError):
                verify("The illustrative turbine converts 64.2 kW.")
        finally:
            evidence.active.reset(token)

    def test_displayed_substitution_preserves_intermediate_precision(self):
        from portal.pdf_engine import analysis_chain

        spec = {
            "type": "chain",
            "assumptions": "Independent uniform hash functions.",
            "inputs": {
                "m": {"value": 1000000, "unit": "1", "meaning": "bit count"},
                "n": {"value": 100000, "unit": "1", "meaning": "inserted items"},
                "k": {"value": 7, "unit": "1", "meaning": "hash functions"},
            },
            "steps": [
                {"symbol": "f", "label": "fill ratio", "expression": "1 - exp(-k * n / m)", "unit": "1"},
                {"symbol": "p", "label": "false positive probability", "expression": "f ** k", "unit": "1"},
            ],
        }
        result = analysis_chain.solve(spec)
        text = " ".join(result["paragraphs"])
        self.assertEqual(quality_gate.check_inline_arithmetic(text), [])
        self.assertIn("1000000", text)
        self.assertEqual(result["table"]["rows"][2][2], "0.0081937")

    def test_latex_functions_and_greek_symbols_are_preserved(self):
        equation = r"v(t) = V_{mean} + \sum A_i \cos(\omega_i t - \phi_i)"
        cleaned = planner.clean(equation, is_equation=True, kind="mini")
        self.assertIn("cos(", cleaned)
        self.assertIn("φ", cleaned)

    def test_verified_analysis_equations_and_unsupported_extras(self):
        from tests.test_v15_academic import TIDAL
        from portal.pdf_engine.equation_check import verified_display

        contract = {"analysisSpec": copy.deepcopy(TIDAL)}
        self.assertTrue(verified_display("E = P * t", contract))
        self.assertFalse(verified_display("E = P / t", contract))
        plan = {"abstract": [], "body": [("Analysis", "", [
            ("p", "The illustrative analysis uses the stated assumptions."),
            ("eq", "E = P * t"),
            ("eq", "E = P / t"),
        ])]}
        token = evidence.active.set(contract)
        try:
            planner._remove_unsupported_extra_equations(plan, "", "")
        finally:
            evidence.active.reset(token)
        self.assertEqual(
            [b[1] for b in plan["body"][0][2] if b[0] == "eq"], ["E = P * t"]
        )


if __name__ == "__main__":
    unittest.main()
