"""Comprehensive V10 unit and integration tests covering typography, variable ER,
line/state vector diagrams, monospaced code blocks, border-clearance auditing,
adjacent-page balancing, honest 7-category scoring, and portal stress cases."""

from __future__ import annotations

import copy
import io
import unittest
from unittest.mock import AsyncMock, patch

import pymupdf
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas as rl_canvas

from main import app
from portal.pdf_engine import graphics, planner
from portal.pdf_engine.database_example import build as build_db
from portal.pdf_engine.quality_gate import (
    audit_pdf_bytes,
    score_pdf_v10,
    validate_and_polish_plan,
)
from portal.pdf_engine.report import render, seed
from portal.pdf_engine.worked_examples import maintenance, oral_history
from tests.test_pdf_contracts import _create_and_fill
from tests.test_quality_gate import _make_render_input


def _make_sample_jpg(color: tuple[int, int, int] = (30, 80, 120)) -> bytes:
    from PIL import Image

    img = Image.new("RGB", (640, 420), color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


class TestV10Upgrades(unittest.TestCase):
    def test_nice_axis_ticks_and_uniform_bar_formatting(self) -> None:
        lo, hi, ticks = graphics.nice_axis_ticks(0.0, 1.2, intervals=4)
        self.assertEqual(lo, 0.0)
        self.assertGreaterEqual(hi, 1.2)
        for tv in ticks:
            self.assertNotIn("0.375", f"{tv:.4g}")
            self.assertNotIn("1.125", f"{tv:.4g}")
        self.assertEqual(graphics.format_bar_values([1.0, 0.18, 0.4, 1.2]), ["1.00", "0.18", "0.40", "1.20"])
        self.assertEqual(graphics.format_bar_values([10.0, 20.0, 35.0]), ["10", "20", "35"])

    def test_variable_entity_er_diagrams_2_3_5_6_with_attributes_and_labels(self) -> None:
        configs = {
            2: (
                [
                    {"name": "Departments", "keys": "PK: DeptID", "attributes": ["DeptName", "Building"]},
                    {"name": "Faculty", "keys": "PK: EmpID; FK: DeptID", "attributes": ["FullName", "Rank"]},
                ],
                [{"from": 0, "to": 1, "cardinality": "1:N", "label": "employs"}],
            ),
            3: (
                [
                    {"name": "Patients", "keys": "PK: PatientID", "attributes": ["FullName"]},
                    {"name": "Visits", "keys": "PK: VisitID; FK: PatientID, DoctorID", "attributes": ["VisitDate"]},
                    {"name": "Doctors", "keys": "PK: DoctorID", "attributes": ["Specialty"]},
                ],
                [
                    {"from": 0, "to": 1, "cardinality": "1:N", "label": "books"},
                    {"from": 2, "to": 1, "cardinality": "1:N", "label": "conducts"},
                ],
            ),
            5: (
                [
                    {"name": "Readers", "keys": "PK: ReaderID", "attributes": ["ReaderName"]},
                    {"name": "Loans", "keys": "PK: LoanID; FK: ReaderID", "attributes": ["DueDate"]},
                    {"name": "LoanItems", "keys": "PK: LoanID, CopyID; FK: LoanID, CopyID", "attributes": ["ReturnDate"]},
                    {"name": "Books", "keys": "PK: BookID", "attributes": ["Title", "ISBN"]},
                    {"name": "Copies", "keys": "PK: CopyID; FK: BookID", "attributes": ["ShelfCode"]},
                ],
                [
                    {"from": 0, "to": 1, "cardinality": "1:N", "label": "opens"},
                    {"from": 1, "to": 2, "cardinality": "1:N", "label": "includes"},
                    {"from": 3, "to": 4, "cardinality": "1:N", "label": "stocks"},
                    {"from": 4, "to": 2, "cardinality": "1:N", "label": "tracks"},
                ],
            ),
            6: (
                [
                    {"name": "Courses", "keys": "PK: CourseID", "attributes": ["Title"]},
                    {"name": "Offerings", "keys": "PK: OfferID; FK: CourseID, RoomID", "attributes": ["Term"]},
                    {"name": "Rooms", "keys": "PK: RoomID", "attributes": ["Capacity"]},
                    {"name": "Students", "keys": "PK: RollNo", "attributes": ["FullName"]},
                    {"name": "Enrollments", "keys": "PK: OfferID, RollNo; FK: OfferID, RollNo", "attributes": ["Grade"]},
                    {"name": "Advisors", "keys": "PK: StaffID; FK: CourseID", "attributes": ["Office"]},
                ],
                [
                    {"from": 0, "to": 1, "cardinality": "1:N", "label": "schedules"},
                    {"from": 2, "to": 1, "cardinality": "1:N", "label": "hosts"},
                    {"from": 1, "to": 4, "cardinality": "1:N", "label": "enrolls"},
                    {"from": 3, "to": 4, "cardinality": "1:N", "label": "registers"},
                    {"from": 0, "to": 5, "cardinality": "1:N", "label": "assigns"},
                ],
            ),
        }
        base_case = maintenance("Maintenance Entity Model Verification", seed["caseStudy"]["sections"])
        for n_ent, (entities, rels) in configs.items():
            er_data = {"type": "er", "title": f"{n_ent}-entity conceptual schema", "entities": entities, "relationships": rels}
            fig_blk, _ = planner._parse_diagram(
                {"caption": f"Complete {n_ent}-entity ER model with attributes and cardinalities.", "diagram": er_data},
                "er",
                "caseStudy",
                1,
            )
            plan = copy.deepcopy(base_case)
            body_p3 = [b for b in plan["body"][1][2] if b[0] != "fig"]
            body_p3.insert(1, fig_blk)
            plan["body"][1] = (plan["body"][1][0], plan["body"][1][1], body_p3)
            plan = validate_and_polish_plan("caseStudy", plan)
            d = _make_render_input("caseStudy", style="modern")
            d["pages"] = 9
            d["title"] = plan["title"]
            pdf = render(d, plan)
            aud = audit_pdf_bytes(pdf, expected_pages=9, kind="caseStudy", style="modern", plan=plan, strict_fill=True)
            self.assertTrue(aud["ok"], f"{n_ent}-entity ER failed audit: {aud['errors']}")

        for bad_n in (1, 7):
            bad_ents = [{"name": f"Entity{i}", "keys": f"PK: ID{i}; FK: Ref{i}"} for i in range(bad_n)]
            bad_rels = [{"from": i, "to": i + 1, "cardinality": "1:N"} for i in range(max(0, bad_n - 1))]
            with self.assertRaises(ValueError):
                planner._parse_diagram(
                    {"caption": "Invalid entity count.", "diagram": {"type": "er", "title": "Bad ER", "entities": bad_ents, "relationships": bad_rels}},
                    "er",
                    "mini",
                    0,
                )

    def test_line_and_state_vector_diagrams_render_and_validate(self) -> None:
        line_page = {
            "caption": "Illustrative thermal rise across load levels.",
            "sections": [
                {
                    "paragraphs": [
                        "Illustrative junction temperatures at 25%, 50%, 75%, and 100% load are 38.0, 49.5, 62.0, and 76.5 degrees C."
                    ]
                }
            ],
            "diagram": {
                "type": "line",
                "title": "Thermal rise vs load (deg C)",
                "xLabel": "Load fraction",
                "unit": "deg C",
                "basis": "illustrative",
                "dataExplanation": "Illustrative steady-state temperatures across four load points.",
                "points": [["25%", 38.0], ["50%", 49.5], ["75%", 62.0], ["100%", 76.5]],
                "highlight": 2,
            },
        }
        line_blk, _ = planner._parse_diagram(line_page, "line", "caseStudy", 6)
        planner.validate_chart_basis(line_page, line_blk[3])

        bad_line = copy.deepcopy(line_page)
        bad_line["diagram"]["points"][0][1] = 999.0
        with self.assertRaises(ValueError):
            planner.validate_chart_basis(bad_line, bad_line["diagram"])

        state_page = {
            "caption": "Three-state inverter protection transition model.",
            "diagram": {
                "type": "state",
                "title": "Inverter protection FSM",
                "states": [
                    {"name": "s₀ (Normal)", "detail": "grid-tied"},
                    {"name": "s₁ (Ride-Thru)", "detail": "voltage sag"},
                    {"name": "s₂ (Trip)", "detail": "isolated"},
                ],
                "transitions": [
                    {"from": 0, "to": 1, "label": "sag detected"},
                    {"from": 1, "to": 0, "label": "recovered"},
                    {"from": 1, "to": 2, "label": "timeout"},
                    {"from": 2, "to": 0, "label": "manual reset"},
                ],
            },
        }
        state_blk, _ = planner._parse_diagram(state_page, "state", "caseStudy", 1)

        plan = copy.deepcopy(maintenance("Thermal and Inverter State Case Study", seed["caseStudy"]["sections"]))
        p3 = [b for b in plan["body"][1][2] if b[0] != "fig"]
        p3.insert(1, state_blk)
        plan["body"][1] = (plan["body"][1][0], plan["body"][1][1], p3)
        p7 = [
            ("h", "Results"),
            (
                "p",
                "Illustrative thermal monitoring records steady-state temperatures of 38.0 deg C at 25% load, "
                "49.5 deg C at 50% load, 62.0 deg C at 75% load, and 76.5 deg C at 100% load. "
                "The curve connects assumed operating points. No test rig was used. Compare steady readings only after the enclosure has reached thermal equilibrium.",
            ),
            line_blk,
            ("h", "Benefits"),
            (
                "p",
                "Pairing state-transition rules with a clear thermal-response trend lets engineers verify operating "
                "margins visually before commissioning hardware. Separating assumed illustrative points from live sensor "
                "telemetry keeps design calculations transparent and directly reproducible [2, 3]. A technician could repeat the sequence in descending load order to check whether heat retained in the enclosure affects the result. Keep the fan setting and ambient temperature constant across both runs. A difference at the same load would justify checking the settling time before fitting a thermal model.",
            ),
        ]
        plan["body"][5] = (plan["body"][5][0], plan["body"][5][1], p7)
        with self.assertRaisesRegex(ValueError, "Line chart requires evidence"):
            validate_and_polish_plan("caseStudy", copy.deepcopy(plan))
        plan["numericEvidence"] = [
            dict(value=t, unit="deg C", basis="illustrative", inputs=f"Load {load}%",
                 derivation="Assumed junction temperature for this load point.")
            for load, t in [(25, 38), (50, 49.5), (75, 62), (100, 76.5)]
        ]
        plan = validate_and_polish_plan("caseStudy", plan)

        for style in ("modern", "classic", "original"):
            d = _make_render_input("caseStudy", style=style)
            d["pages"] = 9
            d["title"] = plan["title"]
            pdf = render(d, plan)
            aud = audit_pdf_bytes(pdf, expected_pages=9, kind="caseStudy", style=style, plan=plan, strict_fill=True)
            self.assertTrue(aud["ok"], f"line+state failed on {style}: {aud['errors']}")

    def test_monospaced_code_blocks_and_rich_math_sub_sup_all_styles(self) -> None:
        plan = copy.deepcopy(maintenance("Deterministic Solver and Code Formatting Case Study", seed["caseStudy"]["sections"]))
        code_src = (
            "def policy_eval(gamma=0.80):\n"
            "    weights = {'ready': 6, 'worn': 2}\n"
            "    denom = 1 - 0.40 - 0.40 * gamma\n"
            "    return round((weights['ready'] + 0.40 * weights['worn']) / denom, 2)"
        )
        p4_blks = list(plan["body"][2][2])
        p4_blks.append(("code", code_src, "Python · Deterministic Bellman Solver"))
        p4_blks.append(
            (
                "p",
                "Exact closure notation (s₀, a₀)⁺ and tolerance 10⁻¹ with reference baseline x⁰ verify that both native subscripts and markup superscripts render cleanly.",
            )
        )
        p4_blks = [b for idx, b in enumerate(p4_blks) if idx != 3]
        plan["body"][2] = (plan["body"][2][0], plan["body"][2][1], p4_blks)
        plan = validate_and_polish_plan("caseStudy", plan)

        for style in ("modern", "classic", "original"):
            d = _make_render_input("caseStudy", style=style)
            d["pages"] = 9
            d["title"] = plan["title"]
            pdf = render(d, plan)
            aud = audit_pdf_bytes(pdf, expected_pages=9, kind="caseStudy", style=style, plan=plan, strict_fill=True)
            self.assertTrue(aud["ok"], f"code+rich math failed on {style}: {aud['errors']}")
            with pymupdf.open(stream=pdf, filetype="pdf") as doc:
                fonts_p4 = {f[3] for f in doc[3].get_fonts()}
                self.assertTrue(any("LiberationMono" in fn for fn in fonts_p4), f"Mono font missing on {style}: {fonts_p4}")

        with self.assertRaises(ValueError):
            planner._clean_code_snippet("x = {{PLACEHOLDER}}", "Bad Code")
        bad_plan = copy.deepcopy(plan)
        bad_plan["body"][2][2].append(("code", r"x = \frac{1}{2}", "Latex Code"))
        with self.assertRaises(ValueError):
            planner.validate_plan_v4_guards(bad_plan, "caseStudy")

    def test_figure_border_clearance_detector_catches_collision(self) -> None:
        buf = io.BytesIO()
        c = rl_canvas.Canvas(buf, pagesize=A4)
        # Draw a full-width SRIT figure frame (460 x 170) and place text colliding with its top border
        c.setFillColorRGB(0.95, 0.96, 0.97)
        c.setStrokeColorRGB(0.2, 0.2, 0.2)
        c.rect(63, 400, 460, 170, fill=1, stroke=1)
        c.setFillColorRGB(0.0, 0.0, 0.0)
        c.setFont("Helvetica-Bold", 11)
        # Baseline at 563 -> ascender hits y=571+, colliding with top border y=570!
        c.drawString(75, 563, "Colliding Figure Title")
        c.showPage()
        c.save()
        aud = audit_pdf_bytes(buf.getvalue())
        self.assertTrue(
            any("collides with diagram frame" in e.lower() for e in aud["errors"]),
            f"Expected border collision error, got: {aud['errors']}",
        )
        sc = score_pdf_v10(buf.getvalue(), audit=aud)
        self.assertLess(sc["scores"]["diagrams_and_charts"], 10.0)
        self.assertLess(sc["scores"]["typography_and_alignment"], 10.0)

    def test_score_pdf_v10_honest_deductions_and_baseline(self) -> None:
        plan = validate_and_polish_plan("mini", build_db())
        d = _make_render_input("mini", style="modern")
        d["pages"] = 24
        d["title"] = plan["title"]
        pdf = render(d, plan)
        aud = audit_pdf_bytes(pdf, expected_pages=24, kind="mini", style="modern", plan=plan, strict_fill=True)
        sc = score_pdf_v10(pdf, kind="mini", style="modern", plan=plan, audit=aud)
        self.assertTrue(sc["ok"])
        self.assertEqual(len(sc["scores"]), 7)
        self.assertEqual(sc["average"], 10.0)
        self.assertEqual(sc["metrics"]["ordinary_body_below_85"], [])

        degraded = copy.deepcopy(aud)
        degraded["warnings"].append("Reference [3] is never cited in the body.")
        degraded["page_metrics"][10]["vertical_fill_pct"] = 80.0
        sc_bad = score_pdf_v10(pdf, kind="mini", style="modern", plan=plan, audit=degraded)
        self.assertLess(sc_bad["scores"]["research_and_references"], 10.0)
        self.assertLess(sc_bad["scores"]["page_utilization"], 10.0)
        self.assertLess(sc_bad["average"], 10.0)

    def test_rebalance_adjacent_pages_preserves_headings_and_visuals(self) -> None:
        p_long = " ".join(["analysis"] * 120) + "."
        p_mid = " ".join(["methodology"] * 115) + "."
        p_move = " ".join(["verification"] * 115) + "."
        p_short = " ".join(["summary"] * 80) + "."

        plan = {
            "body": [
                ("Literature Review", "Chapter 2", [("h", "2.1 Survey"), ("p", p_long), ("p", p_mid), ("p", p_move)]),
                ("Literature Review", "Chapter 2 / continued", [("p", p_short), ("p", p_short)]),
                ("System Design", "Chapter 3", [("h", "3.1 Model"), ("p", p_short)]),
                ("Conclusion", "", [("p", p_short)]),
            ]
        }
        moved = planner.rebalance_adjacent_pages(plan, "mini")
        self.assertEqual(moved, 1)
        self.assertEqual(len(plan["body"][0][2]), 3)
        self.assertEqual(plan["body"][1][2][0], ("p", p_move))
        self.assertEqual(len(plan["body"][2][2]), 2)

        plan_fig = {
            "body": [
                (
                    "Literature Review",
                    "Chapter 2",
                    [
                        ("h", "2.1 Survey"),
                        ("p", p_long),
                        ("fig", "flow", "Workflow.", ["A", "B", "C", "D"]),
                        ("p", "Figure 1 summarizes the workflow across every stage. " + p_move),
                    ],
                ),
                ("Literature Review", "Chapter 2 / continued", [("p", p_short)]),
                ("Conclusion", "", [("p", p_short)]),
            ]
        }
        self.assertEqual(planner.rebalance_adjacent_pages(plan_fig, "mini"), 0)

    def test_long_titles_complex_tables_and_seminar_photo_counts(self) -> None:
        long_title = (
            "Adaptive Sequential Decision Policy Verification and Discounted Utility "
            "Stability Framework for Industrial Equipment Maintenance"
        )
        self.assertGreater(len(long_title), 100)
        self.assertLessEqual(len(long_title), 135)
        plan = copy.deepcopy(maintenance(long_title, seed["caseStudy"]["sections"]))
        plan = validate_and_polish_plan("caseStudy", plan)
        for style in ("modern", "classic", "original"):
            d = _make_render_input("caseStudy", style=style)
            d["pages"] = 9
            d["title"] = long_title
            pdf = render(d, plan)
            aud = audit_pdf_bytes(pdf, expected_pages=9, kind="caseStudy", style=style, plan=plan, strict_fill=True)
            self.assertTrue(aud["ok"], f"Long title failed on {style}: {aud['errors']}")

        sem_plan = validate_and_polish_plan(
            "seminar",
            oral_history("Consent and Access in Oral History Archives", seed["seminar"]["sections"]),
        )
        photo = _make_sample_jpg()
        for count, expected_pages in [(0, 9), (1, 10), (2, 10), (3, 11)]:
            d = _make_render_input("seminar", style="original")
            d["pages"] = 9
            d["title"] = sem_plan["title"]
            d["photos"] = [photo] * count
            pdf = render(d, sem_plan)
            aud = audit_pdf_bytes(
                pdf,
                expected_pages=expected_pages,
                kind="seminar",
                style="original",
                plan=sem_plan,
                photo_pages=(count + 1) // 2,
                strict_fill=True,
            )
            self.assertTrue(aud["ok"], f"Seminar with {count} photos failed: {aud['errors']}")

    def test_portal_validation_and_mock_ai_unfamiliar_topic_with_state_and_code(self) -> None:
        with TestClient(app, base_url="http://localhost:8000") as client:
            did_bad = _create_and_fill(client, "caseStudy", studentName="123456")
            r_bad = client.post(
                f"/api/tools/assignments/drafts/{did_bad}/render-pdf",
                json={"action": "generate", "style": "modern", "includeAll": True},
            )
            self.assertEqual(r_bad.status_code, 422)
            self.assertIn("student name", r_bad.text.lower())

            did_yr = _create_and_fill(client, "caseStudy", date="1990-05-01")
            r_yr = client.post(
                f"/api/tools/assignments/drafts/{did_yr}/render-pdf",
                json={"action": "generate", "style": "modern", "includeAll": True},
            )
            self.assertEqual(r_yr.status_code, 422)
            self.assertIn("year", r_yr.text.lower())

            did_sem = _create_and_fill(
                client,
                "seminar",
                topicInput="Consent and Access in Oral History Archives",
                totalPages=9,
                academicYear="2026-2027",
                presentationDate="2024-03-10",
                sdgs=["11"],
            )
            r_sem = client.post(
                f"/api/tools/assignments/drafts/{did_sem}/render-pdf",
                json={"action": "generate", "style": "modern", "includeAll": True},
            )
            self.assertEqual(r_sem.status_code, 200, r_sem.text[:300])
            sem_json = r_sem.json()
            self.assertTrue(
                any("Presentation date" in w for w in sem_json["qa"]["warnings"]),
                f"Expected presentationDate warning, got: {sem_json['qa']['warnings']}",
            )
            self.assertIn("scorecard", sem_json["qa"])
            card = sem_json["qa"]["scorecard"]
            self.assertEqual(len(card["scores"]), 7)
            self.assertLess(card["average"], 10.0)
            self.assertIsNone(card["academicPass"])

            topic = "Fault-Tolerant Finite State Protocol for Microgrid Inverter Control"
            did_ai = _create_and_fill(
                client,
                "caseStudy",
                contentSource="ai",
                topicInput=topic,
                totalPages=9,
                courseTitle="Power Electronics",
                courseCode="23A02501",
                notes="Qualitative finite-state control protocol covering Normal, Ride-Through, and Trip transitions.",
            )

            page_prose_bank = {
                0: [
                    [
                        "Distributed solar and battery inverters synchronize with local distribution feeders while guarding power switches against severe voltage disturbances [1]. "
                        "When a transient feeder sag occurs, shutting down immediately destabilizes nearby loads, whereas staying connected during a hard short circuit damages semiconductor bridges.",
                        "This case study examines a qualitative finite-state protocol separating normal synchronized injection, temporary disturbance ride-through, and protective trip lockout. "
                        "Clear state boundaries allow commissioning engineers to audit every switching decision without relying on unverified empirical bench claims.",
                        "Every operating state declares explicit entry triggers, permitted actions, and safe recovery criteria before energization begins [2]. "
                        "Distinguishing temporary voltage dips from sustained grid faults protects community microgrids against cascading outages during storm events.",
                        "The review follows each logical transition from initial grid sensing through operator reset documentation so protection relays and firmware teams share one consistent control specification. "
                        "An operator reviewing a restart needs the original alarm and the condition that cleared it. A display showing only the present voltage conceals the sequence that prompted the shutdown.",
                    ]
                ],
                1: [
                    [
                        "Modern grid interconnection codes formalize inverter behavior through discrete protection states rather than ad hoc threshold flags [1]. "
                        "Figure 1 shows the three-state transition graph linking normal synchronized service, temporary sag ride-through, and safe trip isolation.",
                        "Separating ride-through from permanent lockout ensures momentary voltage depressions do not trigger needless blackouts across hospital or campus microgrids [2]. "
                        "Once a disturbance clears cleanly, the inverter resumes normal synchronization while retaining a logged disturbance record.",
                        "If a fault persists beyond the allowed ride-through window, the controller latches into trip isolation and requires deliberate manual verification before reclosing. "
                        "This qualitative architecture establishes logical safety invariants prior to hardware-in-the-loop timing calibration. Consider a feeder that recovers just as a trip is latched. The event log must retain the trip cause even after the voltage returns to normal. A reviewer can replay both event orders and compare the final mode, the stored cause and the operator acknowledgement required to leave isolation. "
                        "A loss of telemetry also matters. An absent reading must remain distinguishable from a healthy signal so a communication failure cannot be interpreted as recovery. "
                        "To make the distinction visible, the display can show the last valid sample alongside a separate validity indicator. The operator then has a reason to request a fresh observation before accepting the reported condition.",
                    ]
                ],
                2: [
                    [
                        "Legacy single-threshold inverter trips confuse brief motor-start dips with sustained line faults, forcing repeated feeder restarts across distribution circuits [1]. "
                        "Table 1 catalogs the three operational states, their electrical responsibilities, and the exact conditions that drive exit transitions.",
                        "Without explicit lockout discipline, automatic reclosing after a persistent phase fault can stress transformers and endanger maintenance personnel inspecting downed conductors. "
                        "Formalizing guard predicates removes hidden race conditions between phase-locked loops and overcurrent relays.",
                        "A qualitative state specification cannot replace laboratory fault-current testing, yet it eliminates ambiguous transition paths early in firmware review [2]. "
                        "Clear state naming also simplifies incident logs when operators reconstruct feeder trips after severe weather. "
                        "Consider a campus feeder where a large pump starts while the protection relay is awaiting confirmation from an upstream breaker. A dip alone can justify temporary support. A separate fault indication changes the decision even when the voltage trace looks identical. Keep both inputs in the event record so reviewers can distinguish these cases. A technician should also be able to identify who cleared a trip and which inspection supported the decision. Recording only the last mode would lose that history. The table therefore describes permitted exits as well as entry conditions. "
                        "Use the exit column to construct a negative test for each mode. Withhold the required signal and observe whether the mode persists. An unexpected exit indicates a missing guard even if every intended path succeeds during normal operation.",
                    ]
                ],
                3: [
                    [
                        "The primary objective is to define a deterministic transition function mapping every sensed feeder condition to exactly one valid operating mode [1]. "
                        "The secondary objective is to prove that fault isolation strictly overrides ride-through whenever simultaneous flags arrive. "
                        "A useful acceptance check begins in normal service and presents a sag and a confirmed fault together. The controller should select trip immediately. Removing the fault on the next scan should leave the recorded state unchanged until clearance is authorized. This second observation tests memory across scans. A rule based solely on current inputs would incorrectly restore service. Repeat the exercise with the controller initially supporting a dip to check whether the same priority applies during recovery.",
                    ],
                    [
                        "The scope covers logical mode transitions, guard precedence, and operator lockout rules for a single grid-following inverter node [2]. "
                        "Thermal heatsink sizing, pulse-width modulation switching losses, and utility protection coordination studies lie outside this qualitative model and require dedicated hardware validation. "
                        "The example assumes a separate supervisor checks synchronization and operator clearance. Its reset signal denotes a completed review. The transition routine sees a snapshot of the signals at the start of each scan. Changes during that scan are queued for the following decision. This convention lets a reviewer reproduce the sequence using a paper trace before evaluating the implementation. "
                        "The reviewer should mark a discrepancy at the first divergent scan. Later transitions depend on the stored state and may simply propagate that earlier mistake. Preserve the input snapshot with the expected output to create a repeatable regression case. A separate review must determine whether the physical sensors provide those inputs quickly enough. These logical checks establish no timing guarantee.",
                    ],
                ],
                4: [
                    [
                        "Design verification begins by enumerating sensed binary indicators for grid synchronization, voltage sag, and confirmed fault status [1]. "
                        "Figure 2 traces the four-stage verification sequence from signal sampling through guard evaluation, state selection, and immutable event logging.",
                        "Each candidate input combination is checked against the state table to confirm total coverage and zero conflicting outgoing transitions [2]. "
                        "Priority ordering ensures confirmed fault flags always dominate momentary sag indicators regardless of polling order.",
                        "Finally, structured walkthroughs review manual reset preconditions so maintenance crews verify feeder clearance before clearing a latched trip condition. "
                        "For each walkthrough, write the initial mode and the expected destination before running the controller. Swap the order in which the test harness presents the sag and fault inputs while preserving their sampled values. Compare the resulting log entries with the prediction. If the destinations differ, inspect the sampling boundary for an update that occurred mid-scan. This procedure distinguishes an ordering defect from a change in the input itself. "
                        "Test reset independently by requesting clearance while a fault is still present. The acceptance record should show why that request was refused. Repeat after clearance to verify that the implementation also permits a valid exit.",
                    ]
                ],
                5: [
                    [
                        "Evaluating every input combination confirms deterministic reachability: normal operation enters ride-through on a sag, returns cleanly upon recovery, and latches into trip on any confirmed fault [1]. "
                        "Figure 3 contrasts continuous ride-through support against immediate protective isolation across stability and safety dimensions.",
                        "Operational benefits include fewer nuisance feeder dropouts during brief voltage dips, transparent audit logs for utility inspectors, and simpler firmware testing across protection states [2]. "
                        "Engineers can trace every logged state change directly back to a single documented guard rule.",
                        "Because logical soundness is proven independently of feeder impedance, the same finite-state core transfers cleanly across residential and campus microgrid controllers once site-specific relay thresholds are calibrated in the laboratory. "
                        "The comparison highlights a tradeoff for the operator. Support preserves continuity during a brief disturbance but requires reliable detection of recovery. Isolation gives a clear boundary for inspection while delaying restoration. The event record should explain which consideration determined the selected response. "
                        "For example, a record that lists the fault input alongside a pending recovery request explains why the operator saw a shutdown despite voltage recovery. This makes the priority rule visible during later review.",
                    ]
                ],
                6: [
                    [
                        "Field deployment faces noisy voltage sensors, contact bounce, and ambiguous operator handoffs across shifts [1]. "
                        "Table 2 pairs each practical obstacle with an engineering safeguard that preserves deterministic switching behavior.",
                        "Debounce filters and hysteresis bands stop borderline feeder fluctuations from causing rapid oscillation between normal and ride-through modes [2]. "
                        "A shift change creates a different risk. A relief operator may see an inactive alarm without knowing that a physical inspection remains outstanding. Keep the trip identifier on the handover form until the authorized reviewer signs the clearance. The incoming operator can then trace any pending request to the relevant inspection. "
                        "As a final check, ask the next shift to reconstruct the sequence from the handover record alone. Missing timestamps or uncertain equipment identifiers should prompt a correction before the record is archived.",
                    ],
                    [
                        "In conclusion, modeling microgrid inverter protection as an explicit three-state protocol eliminates ambiguous fault responses while keeping ride-through and trip isolation cleanly separated [1, 2]. "
                        "Every logical transition obeys documented guard precedence and requires deliberate operator verification before clearing a latched lockout.",
                        "Future engineering work should couple this qualitative state machine with calibrated hardware-in-the-loop grid simulators and utility protection engineers before authorizing live feeder interconnection.",
                    ],
                ],
            }

            async def fake_provider(instruction: str, payload, search: bool = False, timeout: float = 60.0):
                if search:
                    return [
                        {
                            "text": "IEEE Std 1547 defines interconnection ride-through states and isolation rules for distributed inverters.",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "url": "https://standards.ieee.org/ieee/1547/5915/",
                                    "title": "IEEE Std 1547 Interconnection Standard",
                                },
                                {
                                    "type": "url_citation",
                                    "url": "https://www.nrel.gov/grid/ieee-standard-1547/",
                                    "title": "NREL Guide to Distributed Inverter Ride-Through",
                                },
                            ],
                        }
                    ]
                if "pages" not in payload:
                    return {
                        "title": topic,
                        "spellingSuggestion": "",
                        "chapter3": "Inverter State Protocol",
                        "abstract": [
                            "This case study specifies a qualitative finite-state control protocol for microgrid inverter fault ride-through.",
                            "The design separates normal grid-tied operation, temporary sag ride-through, and protective trip isolation.",
                        ],
                        "conclusion": [
                            "Explicit state guards prevent nuisance tripping while enforcing deterministic isolation during sustained faults [1].",
                            "Hardware-in-the-loop testing remains necessary before field deployment on live distribution feeders [2].",
                        ],
                    }
                out_pages = []
                for sp in payload["pages"]:
                    pid = sp["pageId"]
                    reqs = sp["requirements"]
                    bank = page_prose_bank[pid]
                    secs = []
                    for ri, req_name in enumerate(reqs):
                        paras = list(bank[ri]) if ri < len(bank) else list(bank[-1])
                        sec_obj = {"heading": req_name, "paragraphs": paras, "equation": ""}
                        if pid == 3 and ri == 0:
                            sec_obj["code"] = (
                                "def next_state(state, sag, fault, reset):\n"
                                "    if fault or (state == 'TRIP' and not reset):\n"
                                "        return 'TRIP'\n"
                                "    return 'RIDE_THRU' if sag else 'NORMAL'"
                            )
                            sec_obj["codeLabel"] = "Python · Inverter Transition Guard"
                        secs.append(sec_obj)
                    pg_obj = {"pageId": pid, "sections": secs}
                    if sp.get("draw"):
                        dtype = sp["diagramType"]
                        if dtype == "state":
                            pg_obj["caption"] = "Finite-state transition protocol for microgrid inverter control."
                            pg_obj["diagram"] = {
                                "type": "state",
                                "title": "Microgrid inverter FSM",
                                "states": [
                                    {"name": "Normal", "detail": "grid-tied"},
                                    {"name": "Ride-Thru", "detail": "sag support"},
                                    {"name": "Trip", "detail": "isolated"},
                                ],
                                "transitions": [
                                    {"from": 0, "to": 1, "label": "sag event"},
                                    {"from": 1, "to": 0, "label": "cleared"},
                                    {"from": 1, "to": 2, "label": "sustained fault"},
                                    {"from": 2, "to": 0, "label": "manual reset"},
                                ],
                            }
                        elif dtype == "flow":
                            pg_obj["caption"] = "Methodology flow for verifying inverter protection transitions."
                            pg_obj["nodes"] = ["Sense grid", "Check guards", "Select state", "Log event"]
                            pg_obj["diagram"] = {"type": "flow", "nodes": pg_obj["nodes"]}
                        elif dtype == "compare":
                            pg_obj["caption"] = "Comparison of ride-through support against immediate trip isolation."
                            pg_obj["diagram"] = {
                                "type": "compare",
                                "leftTitle": "Ride-through mode",
                                "rightTitle": "Trip isolation",
                                "leftPoints": ["Maintains voltage", "Handles brief sags", "Avoids nuisance outage"],
                                "rightPoints": ["Disconnects feeder", "Protects hardware", "Requires manual reset"],
                            }
                    if sp.get("includeTable"):
                        if pid == 2:
                            pg_obj["table"] = {
                                "title": "Protocol state definitions and guard scope",
                                "rows": [
                                    ["State", "Operating role", "Exit condition"],
                                    ["Normal", "Synchronized power delivery", "Voltage sag or fault"],
                                    ["Ride-Thru", "Temporary disturbance support", "Recovery or timeout"],
                                    ["Trip", "Safe feeder disconnection", "Verified manual reset"],
                                ],
                            }
                        else:
                            pg_obj["table"] = {
                                "title": "Operational challenges and mitigation actions",
                                "rows": [
                                    ["Challenge", "Mitigation strategy"],
                                    ["Sensor noise", "Apply digital debounce before state switch."],
                                    ["Chattering", "Enforce recovery hysteresis band."],
                                    ["Unsafe reclose", "Require operator inspection after trip."],
                                ],
                            }
                    out_pages.append(pg_obj)
                return {"pages": out_pages}

            with patch.object(planner, "provider_call", new=AsyncMock(side_effect=fake_provider)):
                r_ai = client.post(
                    f"/api/tools/assignments/drafts/{did_ai}/render-pdf",
                    json={"action": "generate", "style": "modern", "includeAll": True},
                )
            self.assertEqual(r_ai.status_code, 200, r_ai.text[:500])
            res_ai = r_ai.json()
            self.assertEqual(res_ai["totalPages"], 9)
            self.assertIn("scorecard", res_ai["qa"])
            all_blks = [b for _, _, blks in res_ai["reportPlan"]["body"] for b in blks]
            self.assertTrue(any(b[0] == "fig" and b[1] == "state" for b in all_blks))
            self.assertTrue(any(b[0] == "code" for b in all_blks))
            for st in ("modern", "classic", "original"):
                v = res_ai["variants"][st]
                b_open = client.get(v["openUrl"]).content
                b_dl = client.get(v["downloadUrl"]).content
                self.assertEqual(b_open, b_dl)
                self.assertTrue(b_open.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
