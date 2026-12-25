"""Comprehensive automated tests for the SRIT v6 universal quality gate & PDF engine.

Run with either:
  python -m unittest discover -v
  pytest -v tests/test_quality_gate.py
"""
import io
import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

# Ensure tests run cleanly even when invoked via standalone `python -m unittest discover -v`
if "PORTAL_DB_PATH" not in os.environ:
    _tmp = Path(tempfile.mkdtemp(prefix="srit_qg_unittest_"))
    os.environ["PORTAL_DB_PATH"] = str(_tmp / "portal.db")

from portal.pdf_engine.graphics import graphic
from portal.pdf_engine.planner import build_offline_example
from portal.pdf_engine.quality_gate import (
    audit_pdf_bytes,
    check_clean,
    check_complete_phrase,
    check_consistency,
    check_inline_arithmetic,
    normalize_math_and_prose,
    validate_and_polish_plan,
)
from portal.pdf_engine.report import STYLES, render, seed
from portal.routes_assignments import _prepare_render_input


def _make_render_input(kind: str = "mini", style: str = "original", **draft_overrides):
    draft = {
        "contentSource": "sample",
        "inputMode": "topic",
        "topicInput": "Trigonometry",
        "branchCode": "ECE",
        "academicYear": "2026-2027",
        "studentName": "Test Student",
        "rollNumber": "254G1A0401",
        "guideName": "Dr. M. Ramesh",
        "guideDesignation": "Assistant Professor",
        "hodName": "Dr. K. Venkata Rao",
        "coordinatorName": "Dr. M. Ramesh",
        "assessmentLabel": "CAA",
        "place": "Ananthapuramu",
        "date": "",
        "totalPages": 17 if kind == "mini" else 9,
        "courseTitle": "Engineering Mathematics",
        "courseCode": "MATH101",
        "courseType": "Theory",
        "classLine": "II B.Tech, Semester I",
        "regulation": "SRIT R23",
        "presentationDate": "2026-12-25",
        "durationValue": "20",
        "duration": "20 minutes",
        "mode": "Offline",
        "sdgs": ["9"],
        **draft_overrides,
    }
    return _prepare_render_input({"reportType": kind, "pinnedTemplate": seed, "draft": draft}, style)


def _single_page_pdf(draw_fn) -> bytes:
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=A4)
    draw_fn(c)
    c.showPage()
    c.save()
    return buf.getvalue()


class QualityGateTests(unittest.TestCase):
    def test_math_and_punctuation_normalization(self):
        raw = (
            "V^*(s) = max_{a ∈ A} [ R(s,a) + γ \\sum_{s' ∈ S} P(s'|s,a) V^*(s') ] "
            "for s_t, a_t, Q_f, θ_m, E_clear, R_line, theta_v, ET_c [1], [3],. Tolerance ε = 10^-4,."
        )
        out = check_clean(raw, kind="mini")
        self.assertNotIn("∈", out)
        self.assertNotIn("^*", out)
        self.assertNotIn("s_t", out)
        self.assertNotIn("Q_f", out)
        self.assertNotIn("θ_m", out)
        self.assertNotIn("E_clear", out)
        self.assertNotIn("R_line", out)
        self.assertNotIn("theta_v", out)
        self.assertNotIn("ET_c", out)
        self.assertNotIn("],.", out)
        self.assertNotIn(",.", out)
        self.assertIn("[1, 3].", out)
        self.assertIn("max(a in A)", out)
        self.assertIn("Σ(s' in S)", out)
        self.assertIn("10^(-4)", out)
        self.assertIn("Q(f)", out)
        self.assertIn("θ(m)", out)
        self.assertIn("E(clear)", out)
        self.assertIn("R(line)", out)
        self.assertIn("θ(v)", out)
        self.assertIn("ET(c)", out)

    def test_normalization_preserves_ordinary_english_words(self):
        # Regression test: v6 reference regexes used optional backslash (\\?in\\b, \\?le\\b, \\?ge\\b, \\?ne\\b, \\?times\\b)
        # which corrupted ordinary English words like "begin", "example", "usage", "one", "sometimes".
        prose = (
            "Students begin by studying a real-world example of resource usage where one subsystem "
            "sometimes runs within a bounded domain to sustain gain across an online timeline."
        )
        self.assertEqual(normalize_math_and_prose(prose, kind="mini"), prose)

    def test_genre_pleonasm_and_abstract_citation_cleanup(self):
        out = check_clean(
            "This paper uses bounded error bounds to dynamic update dynamic policies [1], [3].",
            kind="mini",
            strip_abstract_cits=True,
        )
        self.assertIn("This mini project", out)
        self.assertIn("strict error bounds", out)
        self.assertIn("to dynamically update", out)
        self.assertNotIn("dynamic dynamic", out.lower())
        self.assertNotIn("[1", out)
        self.assertIn("This case study", check_clean("This paper examines fault isolation.", kind="caseStudy"))
        self.assertIn("This seminar report", check_clean("This paper surveys edge AI.", kind="seminar"))

    def test_truncation_blockers_and_heading_exemption(self):
        with self.assertRaises(ValueError):
            check_complete_phrase("Comparison between classical agents and stochastic multi-agent", "figure caption")
        with self.assertRaises(ValueError):
            check_complete_phrase("Y. Shoham, Multiagent Systems, Cambridge Univ. Press, 20", "reference")
        with self.assertRaises(ValueError):
            check_complete_phrase("High sensitivity to transition", "table cell")
        self.assertEqual(
            check_complete_phrase("Cambridge Univ. Press, 2009.", "reference"),
            "Cambridge Univ. Press, 2009.",
        )
        # Valid IEEE reference with trailing-slash URL must not trip dangling-slash truncation guard
        url_ref = (
            "IEEE Std 946-2020, IEEE Recommended Practice for the Design of DC Power Systems, "
            "pp. 1–78, 2020. https://standards.ieee.org/ieee/946/7164/"
        )
        self.assertEqual(check_complete_phrase(url_ref, "reference"), url_ref)
        # Standalone 1-word engineering category labels must not trigger false-positive truncation errors
        for label in ("Adaptive", "Optimal", "Dynamic"):
            self.assertEqual(check_complete_phrase(label, "bar label"), label)
        # Valid engineering heading ending in 'Matrix' must not trigger a false positive
        self.assertEqual(
            check_complete_phrase("Markov Transition Matrix", "section heading"),
            "Markov Transition Matrix",
        )

    def test_inline_arithmetic_exact_verifier(self):
        self.assertEqual(check_inline_arithmetic("Net utility U1 = 8.40 - 2.10 + 0.95 × 12.50 = 18.175 utils."), [])
        self.assertEqual(check_inline_arithmetic("Height H = 1.50 + 50 × tan 30° = 30.37 m."), [])
        # Exact rounding mismatch (18.175 != 18.21) must be caught even though difference is only 0.035
        self.assertEqual(len(check_inline_arithmetic("Net utility = 8.40 - 2.10 + 0.95 × 12.50 = 18.21 utils.")), 1)
        self.assertEqual(len(check_inline_arithmetic("Wrong result = 10.0 + 0.90 * 80.0 = 72.41 utils.")), 1)

    def test_cross_page_consistency_guards(self):
        bad_sym_plan = {
            "abstract": [("p", "The solver terminates at convergence tolerance ε = 0.001.")],
            "body": [("Ch", "Chapter 1", [("p", "Later iterations test convergence tolerance θ = 0.001.")])],
            "units": [["ε", "Tolerance", "Convergence threshold"]],
        }
        errs, _ = check_consistency(bad_sym_plan)
        self.assertTrue(any("tolerance symbol" in e.lower() for e in errs), errs)

        bad_iter_plan = {
            "abstract": [],
            "body": [("Ch", "Chapter 4", [("p", "The solver finished after 14.6 iterations.")])],
        }
        errs2, _ = check_consistency(bad_iter_plan)
        self.assertTrue(any("decimal iteration" in e.lower() for e in errs2), errs2)

        ok_iter_plan = {
            "abstract": [],
            "body": [("Ch", "Chapter 4", [("p", "Across ten runs the solver took a mean 14.6 iterations.")])],
        }
        errs3, _ = check_consistency(ok_iter_plan)
        self.assertEqual(errs3, [])

    def test_hod_guards_cross_branch_and_truncated(self):
        # Cross-branch CAD HOD rejected under ECE
        with self.assertRaises(ValueError):
            _make_render_input("mini", branchCode="ECE", hodName="Dr. C. Sasikala")
        # Truncated HOD rejected
        with self.assertRaises(ValueError):
            _make_render_input("mini", branchCode="ECE", hodName="Dr. C. Sas")
        # Complete HOD with valid short surname accepted
        ok = _make_render_input("mini", branchCode="ECE", hodName="Dr. K. Venkata Rao")
        self.assertEqual(ok["hod"], "Dr. K. Venkata Rao")

    def test_bar_chart_wraps_long_labels_without_clipping(self):
        pdf = _single_page_pdf(
            lambda c: graphic(
                c,
                "bar",
                63,
                400,
                469,
                174,
                {
                    "title": "Observability Comparison Across Agents",
                    "bars": [
                        ["Full Observability", 93.4],
                        ["Partial Belief State", 86.2],
                        ["Noisy Telemetry Only", 74.8],
                    ],
                    "highlight": 0,
                },
            )
        )
        qa = audit_pdf_bytes(pdf, expected_pages=1, body_pages=[])
        # Only expected error on a bare 1-page figure fixture is missing reference list
        non_ref_errs = [e for e in qa["errors"] if "reference list" not in e.lower()]
        self.assertEqual(non_ref_errs, [], qa)

    def test_post_render_pdf_audit_custom_and_all_styles(self):
        for kind, pages in (("mini", 17), ("caseStudy", 9), ("seminar", 9)):
            for style in STYLES:
                d = _make_render_input(
                    kind,
                    style=style,
                    branchCode="CUSTOM",
                    customBranch="Robotics and Automation",
                    customDepartment="Department of Robotics and Automation",
                    hodName="Dr. P. Narayana",
                    guideName="Dr. R. Kumar",
                    totalPages=pages,
                )
                pdf_bytes = render(d, build_offline_example(d))
                qa = audit_pdf_bytes(pdf_bytes, expected_pages=pages, kind=kind)
                self.assertTrue(qa["ok"], f"{kind}/{style}: {qa}")
                self.assertEqual(qa["pages"], pages)
                self.assertTrue(all(v >= 76.0 for v in qa["fill"].values()), f"{kind}/{style} fill: {qa['fill']}")

    def test_audit_catches_negative_defects(self):
        # 1. Overlapping text
        overlap_pdf = _single_page_pdf(
            lambda c: (
                c.setFont("Ser", 12),
                c.drawString(80, 500, "First overlapping engineering paragraph"),
                c.drawString(82, 501, "Second colliding line right on top"),
            )
        )
        qa_ov = audit_pdf_bytes(overlap_pdf, expected_pages=1, body_pages=[])
        self.assertFalse(qa_ov["ok"])
        self.assertTrue(any("overlapping text" in e.lower() for e in qa_ov["errors"]), qa_ov["errors"])

        # 2. Off-page text
        off_pdf = _single_page_pdf(
            lambda c: (
                c.setFont("Ser", 12),
                c.drawString(5, 500, "Clipped margin text outside printable box"),
            )
        )
        qa_off = audit_pdf_bytes(off_pdf, expected_pages=1, body_pages=[])
        self.assertFalse(qa_off["ok"])
        self.assertTrue(any("outside the printable area" in e.lower() for e in qa_off["errors"]), qa_off["errors"])

        # 3. Underfilled body page (<76%)
        sparse_pdf = _single_page_pdf(
            lambda c: (
                c.setFont("Ser", 12),
                c.drawString(65, 760, "Short sparse heading with very little body text below it."),
            )
        )
        qa_sp = audit_pdf_bytes(sparse_pdf, expected_pages=1, body_pages=[1])
        self.assertFalse(qa_sp["ok"])
        self.assertTrue(any("content fill" in e.lower() for e in qa_sp["errors"]), qa_sp["errors"])

        # 4. Raw LaTeX + wrong arithmetic + broken punctuation
        bad_math_pdf = _single_page_pdf(
            lambda c: (
                c.setFont("Ser", 12),
                c.drawString(65, 700, "Raw sum_{i} with result 10.0 + 0.90 * 80.0 = 72.41 [1],."),
            )
        )
        qa_bm = audit_pdf_bytes(bad_math_pdf, expected_pages=1, body_pages=[])
        self.assertFalse(qa_bm["ok"])
        joined = " | ".join(qa_bm["errors"]).lower()
        self.assertIn("raw latex", joined)
        self.assertIn("broken punctuation", joined)
        self.assertIn("arithmetic mismatch", joined)

    def test_validate_and_polish_plan_rejects_duplicate_tables_and_bad_arithmetic(self):
        plan_dup = {
            "title": "Control Study",
            "abstract": [
                ("p", "This paper studies a controller [1]."),
                ("table", [["A", "B"], ["1", "2"], ["3", "4"]], [0.5, 0.5], "Summary Metrics"),
            ],
            "body": [
                (
                    "Introduction",
                    "Chapter 1",
                    [
                        ("h", "1.1 Overview"),
                        ("p", "Body paragraph [1]."),
                        ("table", [["A", "B"], ["1", "2"], ["3", "4"]], [0.5, 0.5], "Summary Metrics"),
                    ],
                )
            ],
            "units": [["V", "Volt", "Electrical potential difference"]],
        }
        with self.assertRaises(ValueError):
            validate_and_polish_plan("mini", plan_dup)

        plan_bad_arith = {
            "title": "Control Study",
            "abstract": [("p", "Computed energy is 5.0 + 3.0 * 4.0 = 20.0 J.")],
            "body": [("Introduction", "Chapter 1", [("h", "1.1 Overview"), ("p", "Reference text [1].")])],
            "units": [["J", "Joule", "Work or energy unit"]],
        }
        with self.assertRaises(ValueError):
            validate_and_polish_plan("mini", plan_bad_arith)

    def test_all_seven_branches_render_and_pass_audit(self):
        for code in seed["branches"]:
            hod = seed["mini"]["referenceHods"].get(code) or "Dr. P. Narayana"
            d = _make_render_input("mini", style="original", branchCode=code, hodName=hod, totalPages=16)
            pdf_bytes = render(d, build_offline_example(d))
            qa = audit_pdf_bytes(pdf_bytes, expected_pages=16, kind="mini")
            self.assertTrue(qa["ok"], f"Branch {code} failed audit: {qa}")

    def test_sentence_safe_overflow_fallback_preserves_worked_equations(self):
        import asyncio
        from portal.pdf_engine.planner import repair_length_async

        plan = {
            "bodyStart": 9,
            "body": [
                (
                    "Results",
                    "Chapter 4",
                    [
                        (
                            "p",
                            "Calculated clearing energy is 40.0 + 7.81 = 47.81 J across the bus [1]. "
                            "Thermal margins remain stable under normal operating loads [1]. "
                            "Routine visual inspection further confirms enclosure integrity.",
                        )
                    ],
                )
            ],
        }
        repaired = asyncio.run(
            repair_length_async(
                "mini",
                plan,
                "Content on page 9 is too long. Shorten it and regenerate.",
                allow_sentence_fallback=True,
                allow_ai=False,
            )
        )
        self.assertTrue(repaired)
        trimmed = plan["body"][0][2][0][1]
        self.assertIn("40.0 + 7.81 = 47.81 J", trimmed)
        self.assertNotIn("Routine visual inspection", trimmed)
        self.assertTrue(trimmed.endswith("[1]."))


if __name__ == "__main__":
    unittest.main()
