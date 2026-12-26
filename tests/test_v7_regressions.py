"""v7 regression suite integrated into the SRIT portal repository.

Covers prose preservation, exact Decimal + scientific arithmetic, cross-topic RL-in-DB guard,
readable-or-rejected diagram labels (no silent slicing), 2x2 ER diagrams, chart basis validation,
per-page plan order & sparse gate, duplicate table data, and multi-style API auditing.
"""
from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

os.environ.setdefault("ENABLE_STUDENT_TOOLS", "true")

import main as app_main
from portal import db as portal_db
from portal.pdf_engine.graphics import graphic
from portal.pdf_engine.planner import _parse_diagram, validate_chart_basis
from portal.pdf_engine.quality_gate import (
    audit_pdf_bytes,
    check_clean,
    check_inline_arithmetic,
    check_topic_relevance,
    validate_and_polish_plan,
)
from portal.pdf_engine.report import STYLES  # noqa: F401 (ensures Sans/Serif fonts registered)


class V7RegressionTests(unittest.TestCase):
    def test_prose_not_corrupted(self):
        original = "The title in the file is a table of times for an API."
        self.assertEqual(check_clean(original), original)
        # Supported arrows and numeric subscripts are preserved
        math_line = "State transition s₀ → s₁ gives V₁ ≈ 83.64."
        self.assertEqual(check_clean(math_line), math_line)

    def test_decimal_arithmetic(self):
        self.assertEqual(check_inline_arithmetic("12,000,000 - 2,780,000 = 9,220,000."), [])
        self.assertEqual(check_inline_arithmetic("(12,000,000 - 2,780,000) / 12,000,000 × 100 = 76.83%."), [])
        self.assertTrue(check_inline_arithmetic("100 + 10 = 109.99."))
        self.assertEqual(check_inline_arithmetic("10 / 3 = 3.33."), [])
        self.assertTrue(check_inline_arithmetic("10 / 3 = 3.35."))
        # Regression A scientific trig expressions
        self.assertEqual(check_inline_arithmetic("Rise = 50 × tan(30°) = 28.87 m."), [])
        self.assertEqual(check_inline_arithmetic("Total = 1.50 + 50 × tan(30°) = 30.37 m."), [])
        self.assertEqual(check_inline_arithmetic("Angle = arctan(28.87 / 40) = 35.82°."), [])
        self.assertTrue(check_inline_arithmetic("Total = 1.50 + 50 × tan(30°) = 31.10 m."))

    def test_cross_topic(self):
        with self.assertRaisesRegex(ValueError, "Unrelated"):
            check_topic_relevance(
                "Relational Database Normalization",
                "U(s, a) = R(s, a) - C(a) + γ Σ P(s'|s,a) U(s')",
            )
        with self.assertRaisesRegex(ValueError, "Unrelated"):
            check_topic_relevance(
                "E-Commerce Database Schema Design",
                "Applying Bellman optimality iteration updates each relational state.",
            )
        check_topic_relevance("Markov Decision Process", "U(s, a) = R(s, a)")

    def test_label_preserved_or_rejected(self):
        label = "Customer Identity Verification"
        fig, _ = _parse_diagram(
            dict(
                caption="An example.",
                diagram=dict(
                    type="bar",
                    title="Illustrative metric (ms)",
                    bars=[[label, 2], ["Other case", 3], ["Third case", 4]],
                ),
            ),
            "bar",
            "mini",
            0,
        )
        self.assertEqual(fig[3]["bars"][0][0], label)
        out = io.BytesIO()
        c = Canvas(out)
        graphic(c, "bar", 50, 50, 460, 176, fig[3])
        c.save()
        raw = " ".join((PdfReader(io.BytesIO(out.getvalue())).pages[0].extract_text() or "").split())
        self.assertIn(label, raw)

        out2 = io.BytesIO()
        c2 = Canvas(out2)
        with self.assertRaisesRegex(ValueError, "cannot fit"):
            graphic(c2, "bar", 50, 50, 460, 176, dict(title="Metric", bars=[["long " * 100, 1], ["B", 2], ["C", 3]]))

    def test_database_er_diagram(self):
        diagram = {
            "type": "er",
            "title": "Order schema",
            "entities": [
                {"name": "Customers", "keys": "PK: CustomerID"},
                {"name": "Orders", "keys": "PK: OrderID; FK: CustomerID"},
                {"name": "Products", "keys": "PK: ProductID"},
                {"name": "OrderLines", "keys": "PK: LineID; FK: OrderID, ProductID"},
            ],
            "relationships": [
                {"from": 0, "to": 1, "cardinality": "1:N"},
                {"from": 1, "to": 3, "cardinality": "1:N"},
                {"from": 2, "to": 3, "cardinality": "1:N"},
            ],
        }
        block, _ = _parse_diagram({"caption": "Schema relationships.", "diagram": diagram}, "er", "mini", 0)
        self.assertEqual(block[1], "er")
        out = io.BytesIO()
        c = Canvas(out)
        graphic(c, "er", 50, 50, 460, 176, block[3])
        c.save()
        txt = " ".join((PdfReader(io.BytesIO(out.getvalue())).pages[0].extract_text() or "").split())
        self.assertIn("Customers", txt)
        self.assertIn("OrderLines", txt)
        self.assertEqual(txt.count("1:N"), 3)
        self.assertNotIn("STAGE", txt)

    def test_unsubstantiated_chart(self):
        chart = {"bars": [["Storage", 76.8], ["Join overhead", 62.4], ["Cache rate", 89.1]]}
        with self.assertRaisesRegex(ValueError, "Chart requires"):
            validate_chart_basis({"diagram": {}, "sections": []}, chart)
        with self.assertRaisesRegex(ValueError, "absent"):
            validate_chart_basis(
                {
                    "diagram": {
                        "unit": "%",
                        "basis": "illustrative",
                        "dataExplanation": "An illustrative explanation for testing",
                    },
                    "sections": [{"paragraphs": ["Illustrative comparison: 76.8 percent."]}],
                },
                chart,
            )
        with self.assertRaisesRegex(ValueError, "illustrative"):
            validate_chart_basis(
                {
                    "diagram": {
                        "unit": "%",
                        "basis": "illustrative",
                        "dataExplanation": "Raw tuple size estimate across schemas",
                    },
                    "sections": [{"paragraphs": ["Values are 76.8, 62.4, and 89.1 percent."]}],
                },
                chart,
            )
        with self.assertRaisesRegex(ValueError, "source number"):
            validate_chart_basis(
                {
                    "diagram": {
                        "unit": "%",
                        "basis": "cited",
                        "dataExplanation": "Reported values from benchmark paper without index",
                    },
                    "sections": [{"paragraphs": ["Reported metrics are 76.8, 62.4, and 89.1 percent."]}],
                },
                chart,
            )

    def test_plan_order_and_sparse_gate(self):
        out = io.BytesIO()
        c = Canvas(out)
        for _ in range(2):
            c.drawString(70, 720, "Second paragraph.")
            c.drawString(70, 700, "First paragraph.")
            c.showPage()
        c.save()
        plan = {"body": [("Heading", "", [("p", "First paragraph."), ("p", "Second paragraph.")])]}
        audit = audit_pdf_bytes(out.getvalue(), 2, kind="caseStudy", style="modern", plan=plan, strict_fill=True)
        self.assertFalse(audit["ok"])
        self.assertTrue(any("out of order" in e for e in audit["errors"]), audit["errors"])
        self.assertTrue(any("sparse" in e for e in audit["errors"]), audit["errors"])

    def test_omitted_paragraph_caught_by_audit(self):
        out = io.BytesIO()
        c = Canvas(out)
        for _ in range(2):
            c.drawString(70, 720, "Only the first paragraph was rendered.")
            c.showPage()
        c.save()
        plan = {
            "body": [
                (
                    "Heading",
                    "",
                    [("p", "Only the first paragraph was rendered."), ("p", "Missing second paragraph.")],
                )
            ]
        }
        audit = audit_pdf_bytes(out.getvalue(), 2, kind="caseStudy", style="modern", plan=plan, strict_fill=True)
        self.assertFalse(audit["ok"])
        self.assertTrue(any("missing" in e.lower() for e in audit["errors"]), audit["errors"])

    def test_duplicate_table_data(self):
        rows = [["Name", "Value"], ["First", "One"]]
        plan = {"body": [("A", "", [("table", rows, [0.5, 0.5], "Table Alpha"), ("table", rows, [0.5, 0.5], "Table Beta")])]}
        with self.assertRaisesRegex(ValueError, "Duplicate table data"):
            validate_and_polish_plan("mini", plan)

    def test_every_style_audited_via_api(self):
        orig_db = portal_db.DB_PATH
        tmp = tempfile.TemporaryDirectory()
        try:
            portal_db.DB_PATH = Path(tmp.name) / "v7_api_test.db"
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

            checked: list[str] = []

            def fake_audit(pdf, **kwargs):
                st = kwargs["style"]
                checked.append(st)
                failed = st == "original"
                return {
                    "ok": not failed,
                    "pages": 9,
                    "style": st,
                    "errors": ["Deliberate regression on original style"] if failed else [],
                    "warnings": [],
                    "fill": {p: 90.0 for p in range(2, 9)},
                    "words": {},
                    "bodyPages": list(range(2, 9)),
                    "page_metrics": [],
                }

            with patch("portal.routes_assignments.audit_pdf_bytes", side_effect=fake_audit):
                resp = client.post(
                    f"/api/tools/assignments/drafts/{draft_id}/render-pdf",
                    json={"style": "modern", "includeAll": True, "action": "generate"},
                )
            self.assertEqual(resp.status_code, 422, resp.text)
            self.assertEqual(set(checked), {"modern", "classic", "original"})
            self.assertIn("original", resp.json()["detail"])
        finally:
            portal_db.DB_PATH = orig_db
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
