"""v8 release regression suite integrated into the SRIT portal repository.

Verifies:
- Strict 9-page Case Study audit (zero errors, zero warnings, >=76% vertical span,
  >=45% occupied vertical bands, <=100pt internal gap) across Modern, SRIT Classic & SRIT Original.
- Exact Regression A trigonometry calculations, expanded y-axis sensitivity plot, tower offset
  diagram, and NIST/USGS verified references.
- Atomic bounded multi-page density repair (`repair_density_async`) rejecting mutated numbers or
  off-topic leakage and expanding cleanly when facts/numbers/citations are preserved.
- Preview and download serve byte-for-byte identical immutable PDF bytes across all 3 styles.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import io
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from pypdf import PdfReader

os.environ.setdefault("ENABLE_STUDENT_TOOLS", "true")

import main as app_main
from portal import db as portal_db
from portal.pdf_engine.planner import build_offline_example, repair_density_async, section_plan
from portal.pdf_engine.quality_gate import audit_pdf_bytes
from portal.pdf_engine.report import STYLES, render
from tests.test_quality_gate import _make_render_input


class V8RegressionTests(unittest.TestCase):
    def test_case_all_styles_strict(self):
        for style in STYLES:
            with self.subTest(style=style):
                d = _make_render_input("caseStudy", style=style, totalPages=9)
                plan = build_offline_example(d)
                pdf = render(d, plan)
                qa = audit_pdf_bytes(pdf, 9, kind="caseStudy", style=style, plan=plan, strict_fill=True)
                self.assertTrue(qa["ok"], qa)
                self.assertFalse(qa["warnings"], qa["warnings"])
                for pm in qa["page_metrics"]:
                    if pm["body"]:
                        self.assertGreaterEqual(pm["vertical_fill_pct"], 76.0, pm)
                        self.assertGreaterEqual(pm["band_coverage_pct"], 45.0, pm)
                        self.assertLessEqual(pm["largest_internal_gap_pt"], 100.0, pm)
                pages = [(p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf)).pages]
                self.assertIn("1.50 m", pages[3])
                self.assertIn("30.37 m", pages[3])
                self.assertIn("expanded y-axis", pages[6])
                self.assertIn("30.04", pages[6])
                self.assertIn("NIST", pages[8])
                self.assertIn("U.S. Geological Survey", pages[8])

    def test_regression_a_trigonometry_deterministic_values(self):
        d_m, theta_deg, e_m = 50.0, 30.0, 1.50
        rise = d_m * math.tan(math.radians(theta_deg))
        total = rise + e_m
        self.assertAlmostEqual(rise, 28.8675134595, places=6)
        self.assertAlmostEqual(total, 30.3675134595, places=6)
        self.assertEqual(f"{total:.2f}", "30.37")
        self.assertAlmostEqual(d_m * math.tan(math.radians(29.5)) + e_m, 29.788638, places=5)
        self.assertAlmostEqual(d_m * math.tan(math.radians(30.5)) + e_m, 30.952250, places=5)
        rises = [f"{d_m * math.tan(math.radians(a)):.2f}" for a in (29.0, 29.5, 30.0, 30.5, 31.0)]
        self.assertEqual(rises, ["27.72", "28.29", "28.87", "29.45", "30.04"])
        self.assertAlmostEqual(0.10 * math.tan(math.radians(30.0)), 0.057735, places=5)
        self.assertAlmostEqual(math.degrees(math.atan(rise / 40.0)), 35.82, places=2)

    def test_density_repair_rejects_changed_number(self):
        plan = {
            "title": "Distance measurement",
            "body": [("Method", "", [("p", "The baseline is 50 m. The setup is illustrative.")])],
        }
        before = copy.deepcopy(plan)
        mock_reply = {
            "pages": [
                {
                    "page": 2,
                    "paragraphs": [
                        "The baseline is 55 m. The setup is illustrative and uses a horizontal reference."
                    ],
                }
            ]
        }
        with patch("portal.pdf_engine.planner.provider_call", new=AsyncMock(return_value=mock_reply)):
            ok = asyncio.run(repair_density_async("caseStudy", plan, [2], 9))
        self.assertFalse(ok)
        self.assertEqual(plan, before)

    def test_density_repair_rejects_cross_topic_leakage(self):
        plan = {
            "title": "Relational Database Normalization",
            "body": [("Schema", "", [("p", "The table stores 12,000,000 bytes in raw unnormalized rows [1].")])],
        }
        before = copy.deepcopy(plan)
        mock_reply = {
            "pages": [
                {
                    "page": 2,
                    "paragraphs": [
                        "The table stores 12,000,000 bytes in raw unnormalized rows [1]. "
                        "Applying Bellman equation iteration improves the schema."
                    ],
                }
            ]
        }
        with patch("portal.pdf_engine.planner.provider_call", new=AsyncMock(return_value=mock_reply)):
            ok = asyncio.run(repair_density_async("caseStudy", plan, [2], 9))
        self.assertFalse(ok)
        self.assertEqual(plan, before)

    def test_density_repair_expands_and_keeps_values(self):
        plan = {
            "title": "Distance measurement",
            "body": [("Method", "", [("p", "The baseline is 50 m. The setup is illustrative.")])],
        }
        mock_reply = {
            "pages": [
                {
                    "page": 2,
                    "paragraphs": [
                        "The baseline is 50 m. The setup is illustrative. Use a horizontal reference datum."
                    ],
                }
            ]
        }
        with patch("portal.pdf_engine.planner.provider_call", new=AsyncMock(return_value=mock_reply)):
            ok = asyncio.run(repair_density_async("caseStudy", plan, [2], 9))
        self.assertTrue(ok)
        self.assertIn("50 m", plan["body"][0][2][0][1])
        self.assertIn("horizontal reference datum", plan["body"][0][2][0][1])

    def test_supported_page_allocations_mini_case_seminar(self):
        for pages in range(12, 25):
            layout = section_plan("mini", pages)
            # 12p uses 7 front pages + body + 1 conclusion = 12; 13..24 uses 8 front + body + 1 conclusion
            expected_body = pages - (8 if pages == 12 else 9)
            self.assertEqual(len(layout), expected_body, f"mini {pages}p")
        for pages in range(6, 19):
            layout = section_plan("caseStudy", pages)
            self.assertEqual(len(layout), pages - 2, f"caseStudy {pages}p")
        self.assertEqual(len(section_plan("seminar", 9)), 7)

    def test_same_immutable_pdf_bytes_for_preview_and_download_all_styles(self):
        orig_db = portal_db.DB_PATH
        tmp = tempfile.TemporaryDirectory()
        try:
            portal_db.DB_PATH = Path(tmp.name) / "v8_bytes_test.db"
            portal_db.init_db()
            client = TestClient(app_main.app)
            created = client.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"})
            self.assertEqual(created.status_code, 201, created.text)
            draft_id = created.json()["id"]
            save_resp = client.put(
                f"/api/tools/assignments/drafts/{draft_id}",
                json={
                    "contentSource": "sample",
                    "inputMode": "topic",
                    "topicInput": "Trigonometry",
                    "branchCode": "ECE",
                    "academicYear": "2026-2027",
                    "studentName": "Test Student",
                    "rollNumber": "254G1A0401",
                    "guideName": "Dr. M. Ramesh",
                    "coordinatorName": "Dr. M. Ramesh",
                    "hodName": "Dr. K. Venkata Rao",
                    "place": "Ananthapuramu",
                    "totalPages": 9,
                    "courseTitle": "Engineering Mathematics",
                    "courseCode": "MATH101",
                    "courseType": "Theory",
                    "classLine": "II B.Tech, Semester I",
                    "regulation": "SRIT R23",
                },
            )
            self.assertEqual(save_resp.status_code, 200, save_resp.text)
            res = client.post(
                f"/api/tools/assignments/drafts/{draft_id}/render-pdf",
                json={"style": "modern", "includeAll": True, "action": "generate"},
            )
            self.assertEqual(res.status_code, 200, res.text)
            payload = res.json()
            self.assertTrue(payload["qa"]["strict_fill"])
            self.assertEqual(payload["qa"]["warnings"], [])
            for st in ("modern", "classic", "original"):
                v = payload["variants"][st]
                open_bytes = client.get(v["openUrl"]).content
                dl_bytes = client.get(v["downloadUrl"]).content
                self.assertEqual(hashlib.sha256(open_bytes).hexdigest(), hashlib.sha256(dl_bytes).hexdigest())
                self.assertEqual(len(PdfReader(io.BytesIO(open_bytes)).pages), 9)
                # Page 1 PNG preview endpoint returns valid PNG derived from the same immutable PDF
                png = client.get(v["pageUrls"][0])
                self.assertEqual(png.status_code, 200)
                self.assertTrue(png.content.startswith(b"\x89PNG"))
        finally:
            portal_db.DB_PATH = orig_db
            tmp.cleanup()

    def test_density_repair_allows_normal_form_tags_and_rejects_invented_numbers(self):
        plan = {
            "title": "Relational Database Normalization",
            "body": [("Literature survey", "", [("p", "Decomposing tables into 2NF removes partial dependencies [1].")])],
        }
        good_reply = {
            "pages": [
                {
                    "page": 2,
                    "paragraphs": [
                        "Decomposing tables into 2NF removes partial dependencies while 3NF eliminates transitive dependencies across non-key columns [1]."
                    ],
                }
            ]
        }
        with patch("portal.pdf_engine.planner.provider_call", new=AsyncMock(return_value=good_reply)):
            ok = asyncio.run(repair_density_async("caseStudy", plan, [2], 9))
        self.assertTrue(ok)
        self.assertIn("3NF", plan["body"][0][2][0][1])

        before = copy.deepcopy(plan)
        bad_reply = {
            "pages": [
                {
                    "page": 2,
                    "paragraphs": [
                        "Decomposing tables into 2NF removes partial dependencies while 3NF eliminates transitive dependencies across non-key columns and reduces query latency by 40 percent [1]."
                    ],
                }
            ]
        }
        with patch("portal.pdf_engine.planner.provider_call", new=AsyncMock(return_value=bad_reply)):
            ok_bad = asyncio.run(repair_density_async("caseStudy", plan, [2], 9))
        self.assertFalse(ok_bad)
        self.assertEqual(plan, before)

    def test_normalize_operator_subscripts_and_report_type_self_reference(self):
        from portal.pdf_engine.quality_gate import normalize_math_and_prose

        eq1 = normalize_math_and_prose("V*(s) = maxₐ Σ P(s'|s,a) [R + γV*(s')]", equation=True)
        eq2 = normalize_math_and_prose("V*(s) = max_a Σ P(s'|s,a) [R + γV*(s')]", equation=True)
        self.assertIn("max(a)", eq1)
        self.assertNotIn("maxa", eq1)
        self.assertIn("max(a)", eq2)

        eq3 = normalize_math_and_prose("T = C_access + C_join + I_overhead for order_item_id", equation=True)
        self.assertIn("C(access)", eq3)
        self.assertIn("I(overhead)", eq3)
        self.assertIn("order item id", eq3)
        self.assertNotIn("_", eq3)

        prose = normalize_math_and_prose(
            "This seminar report evaluates navigation while this mini project validates safety.",
            kind="caseStudy",
        )
        self.assertIn("This case study evaluates navigation", prose)
        self.assertIn("this case study validates safety", prose)
        self.assertNotIn("seminar report", prose.lower())
        self.assertNotIn("mini project", prose.lower())

    def test_database_and_logic_glyphs_supported_by_bundled_fonts(self):
        from portal.pdf_engine.quality_gate import normalize_math_and_prose
        from portal.pdf_engine.report import require_glyphs

        sample = "∀ X ⊆ R, ∃ Y ≠ ∅, R₁ ∪ R₂ = R, F ⊢ X → Y; R₁ ⋈ R₂; 𝔼[R] ≅ 10.5; x ∈ ℕ ∪ ℤ; A ↦ B ⟹ C ⟺ D; ⟨a,b⟩ ⌊x⌋ ✓ ✗"
        cleaned = normalize_math_and_prose(sample, equation=True)
        self.assertNotIn("∀", cleaned)
        self.assertNotIn("∪", cleaned)
        self.assertNotIn("∃", cleaned)
        self.assertNotIn("∅", cleaned)
        self.assertNotIn("⊆", cleaned)
        self.assertNotIn("⋈", cleaned)
        self.assertIn("→", cleaned)
        self.assertIn("for all", cleaned)
        self.assertIn("JOIN", cleaned)
        # Must pass every bundled Liberation font face without raising Unsupported character
        for face in ("Ser", "SerB", "It", "Sans", "SansB"):
            require_glyphs(cleaned, face)

    def test_arithmetic_precision_message_and_bounded_repair(self):
        from portal.pdf_engine.planner import repair_arithmetic_async
        from portal.pdf_engine.quality_gate import check_inline_arithmetic

        errs = check_inline_arithmetic("Computed rise: 0.500 × 1000 × tan(12°) = 106.284 m [1].")
        self.assertEqual(len(errs), 1)
        self.assertIn("106.278", errs[0])

        plan = {
            "title": "Applied Trigonometry in Surveying",
            "body": [("Methodology", "", [("p", "Computed rise: 0.500 × 1000 × tan(12°) = 106.284 m [1].")])],
            "refs": ["Ghilani and Wolf, Elementary Surveying, Pearson, 2015."],
        }
        bad_fix = {"fixes": [{"id": "b0:0", "text": "Computed rise: 0.500 × 1000 × tan(12°) = 106.500 m [1]."}]}
        with patch("portal.pdf_engine.planner.provider_call", new=AsyncMock(return_value=bad_fix)):
            self.assertFalse(asyncio.run(repair_arithmetic_async("caseStudy", plan)))
        self.assertIn("106.284", plan["body"][0][2][0][1])

        good_fix = {"fixes": [{"id": "b0:0", "text": "Computed rise: 0.500 × 1000 × tan(12°) = 106.278 m [1]."}]}
        with patch("portal.pdf_engine.planner.provider_call", new=AsyncMock(return_value=good_fix)):
            self.assertTrue(asyncio.run(repair_arithmetic_async("caseStudy", plan)))
        self.assertIn("106.278", plan["body"][0][2][0][1])
        self.assertEqual(check_inline_arithmetic(plan["body"][0][2][0][1]), [])


if __name__ == "__main__":
    unittest.main()
