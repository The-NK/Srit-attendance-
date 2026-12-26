"""Integration checks at planner, route, SQL and rendered-document boundaries."""

import asyncio
import copy
import math
import unittest
from unittest.mock import AsyncMock, patch

from portal.pdf_engine import planner
from portal.pdf_engine.database_demo import run_demo, DDL
from portal.pdf_engine.database_example import build
from portal.pdf_engine.worked_examples import policy_values, TOPICS
from portal.pdf_engine.provenance import chart_available, verify_claims
from portal.pdf_engine.quality_gate import (
    validate_and_polish_plan,
    check_inline_arithmetic,
    audit_pdf_bytes,
)
from portal.pdf_engine.report import render
from portal.pdf_engine.semantic_v9 import validate_semantics
from tests.test_quality_gate import _make_render_input
from tests.test_pdf_contracts import _create_and_fill


def section(s):
    return {"title": "Example", "body": [("Evidence", "", [("p", s)])]}


def fixture_chart():
    return {
        "caption": "Bar chart of time by station.",
        "sections": [
            {
                "paragraphs": [
                    "Illustrative duration at North 12 ms, East 18 ms and West 23 ms."
                ]
            }
        ],
        "diagram": {
            "type": "bar",
            "title": "Duration (ms)",
            "unit": "ms",
            "basis": "illustrative",
            "dataExplanation": "Assumed durations for three stations.",
            "bars": [["North", 12], ["East", 18], ["West", 23]],
        },
    }


class TestPortalV9(unittest.TestCase):
    def test_example_db_and_math(self):
        result = run_demo()
        self.assertEqual(
            result["totals_cents"], [(101, 5500), (102, 5500), (103, 11000)]
        )
        self.assertEqual(result["reconstructed_lines"], 6)
        self.assertEqual([v for _, v in result["negative_checks"]], ["rejected"] * 3)
        self.assertEqual(result["illustrative_storage"]["saved"], 9220000)
        self.assertAlmostEqual(result["illustrative_storage"]["percent"], 76.8333333333)
        x = y = 0
        for _ in range(200):
            x, y = 6 + 0.4 * (x + y), 2 + 0.8 * x
        for actual, expected in zip(policy_values(), [x, y, 4 + 0.8 * x, 1 + 0.8 * y]):
            self.assertAlmostEqual(actual, expected)
        self.assertTrue(check_inline_arithmetic("50 tan(30°) = 35.22"))
        self.assertAlmostEqual(50 * math.tan(math.pi / 6) + 1.5, 30.36751346)

    def test_exact_export_defects(self):
        for text in [
            "Key (OrderID, ProductID). ProductID determines SupplierCity, a transitive dependency.",
            "Reducing 1,000 copies to one removes 1,000 duplicates.",
            "The new design saves 4,000 bytes.",
            "Query latency dropped from 140 ms to 45 ms.",
            "Latency fell by 40%.",
            "The policy is globally optimal without any transition data.",
        ]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                validate_semantics(section(text))
        validate_semantics(
            section("Reducing 1,000 copies to one removes 999 duplicates.")
        )
        plan = build()
        plan["abstract"][-1][1][-1][-1] = "76.38% reduction"
        with self.assertRaisesRegex(ValueError, "Storage reduction"):
            validate_semantics(plan)

    def test_unsupported_figures(self):
        for label in ("Partial Rem", "Transitive Rem", "x" * 150):
            with self.assertRaises(ValueError):
                planner._parse_diagram(
                    {
                        "caption": "Decomposition.",
                        "nodes": ["Define key", label, "Split relation", "Check join"],
                    },
                    "flow",
                    "mini",
                    1,
                )
        with self.assertRaises(ValueError):
            planner._parse_diagram(
                {
                    "caption": "An entity relationship diagram.",
                    "nodes": ["a", "b", "c", "d"],
                },
                "er",
                "mini",
                1,
            )
        for key in ("entities", "relationships"):
            er = next(
                b
                for _, _, group in build()["body"]
                for b in group
                if b[:2] == ("fig", "er")
            )
            er[3][key].append(er[3][key][0])
            with self.assertRaises(ValueError):
                planner._parse_diagram(
                    {"caption": er[2], "diagram": er[3]}, "er", "mini", 0
                )

    def test_bounded_figure_repair_preserves_the_whole_series(self):
        page = fixture_chart()
        request = {"diagramType": "bar", "pageId": 1, "diagramSubject": "Duration"}
        notes = "North 12 ms, East 18 ms, West 23 ms."
        self.assertTrue(chart_available(notes))
        self.assertFalse(
            chart_available("The baseline is 50 m and the offset is 1.50 m.")
        )
        bad = copy.deepcopy(page)
        bad["diagram"]["bars"].append(["Invented", 90])
        run = lambda pg: asyncio.run(
            planner._checked_figure(
                pg, request, "mini", 0, "Station timing", notes, set()
            )
        )
        with patch.object(
            planner, "provider_call", new=AsyncMock(return_value=page)
        ) as provider:
            with self.assertRaisesRegex(ValueError, "cannot drop"):
                run(bad)
            provider.assert_awaited_once()
            self.assertEqual(len(bad["diagram"]["bars"]), 4)
            broken = copy.deepcopy(page)
            broken["caption"] = "Entity relationship diagram."
            self.assertEqual(run(broken)[3]["bars"], page["diagram"]["bars"])
            self.assertEqual(provider.await_count, 2)
        missing = copy.deepcopy(page)
        missing["diagram"]["bars"][1][1] = "N/A"
        with self.assertRaises(ValueError):
            planner._parse_diagram(missing, "bar", "mini", 1)
        fig, _ = planner._parse_diagram(page, "bar", "mini", 0)
        original = [("p", "No quantities were supplied.")]
        with self.assertRaises(ValueError):
            planner._ground_bar_chart_to_prose(fig, original)
        self.assertEqual(original, [("p", "No quantities were supplied.")])

    def test_computation_and_notes_are_independent(self):
        sample = section("The total is 40 ms.")
        sample["numericEvidence"] = [
            dict(
                value=40,
                unit="ms",
                inputs="20 ms per step",
                basis="computed",
                derivation="20 * 2",
            )
        ]
        verify_claims(sample, "Assume 2 operations taking 20 ms each.")
        sample["numericEvidence"][0]["derivation"] = "20 * 3"
        with self.assertRaises(ValueError):
            verify_claims(sample, "Assume 3 operations taking 20 ms each.")
        with self.assertRaises(ValueError):
            verify_claims(
                section("Throughput improved 30%."), "Data collection pending."
            )
        with self.assertRaises(ValueError):
            planner.project_table({})
        with self.assertRaises(ValueError):
            planner._sanitize_citations("Study [9].", 2)

    def test_changed_cell_and_wrong_figures_block_download(self):
        d = _make_render_input(
            "mini", "modern", topicInput=TOPICS["mini"][0], totalPages=24
        )
        plan = validate_and_polish_plan("mini", build())
        binary = render(d, plan)
        self.assertIn(DDL[0], str(plan))
        fig = next(
            b
            for _, _, blocks in plan["body"]
            for b in blocks
            if b[:2] == ("fig", "bar")
        )
        fig[3]["bars"][0][1] = 1.01
        plan["abstract"][-1][1][-1][-1] = "76.38% reduction"
        qa = audit_pdf_bytes(
            binary, 24, kind="mini", style="modern", plan=plan, strict_fill=True
        )
        self.assertFalse(qa["ok"])
        self.assertTrue(any("cell" in msg for msg in qa["errors"]))
        self.assertTrue(any("printed bar values" in msg for msg in qa["errors"]))
        plan = validate_and_polish_plan("mini", build())
        er = next(
            b for _, _, blocks in plan["body"] for b in blocks if b[:2] == ("fig", "er")
        )
        er[3]["relationships"][0]["cardinality"] = "1:1"
        qa = audit_pdf_bytes(
            binary, 24, kind="mini", style="modern", plan=plan, strict_fill=True
        )
        self.assertFalse(qa["ok"])
        self.assertTrue(any("printed ER cardinalities" in msg for msg in qa["errors"]))

    def test_sample_rerender_cannot_invent_numeric_proof(self):
        from portal.pdf_engine.provenance import verify_example_edits
        import json

        for kind, (topic, count) in TOPICS.items():
            d = _make_render_input(kind, "original", topicInput=topic, totalPages=count)
            original = planner.build_offline_example(d)
            plan = json.loads(json.dumps(original))
            p = next(b for _, _, blocks in plan["body"] for b in blocks if b[0] == "p")
            p[1] += " Review this assumption."
            verify_example_edits(planner.sanitize_edited_plan(kind, plan), original)
            p[1] += " Latency fell to 45 ms."
            plan.setdefault("numericEvidence", []).append(
                dict(
                    value=45,
                    unit="ms",
                    basis="measured",
                    dataset="invented",
                    method="fabricated method",
                    result_artifact="fabricated log",
                )
            )
            with self.assertRaisesRegex(ValueError, "Unsupported quantity"):
                verify_example_edits(planner.sanitize_edited_plan(kind, plan), original)

    def test_provenance_decades_section_labels_and_plural_units(self):
        from decimal import Decimal
        from portal.pdf_engine.provenance import check_chart, quantities, unit

        # Decades and glued lowercase section/clause labels must never look like seconds/bytes/volts.
        self.assertEqual(quantities("Codd introduced the relational model in the 1970s and 1980s [5]."), set())
        self.assertEqual(quantities("See Section 2b, Clause 4b, and Part 3v for policy definitions."), set())
        # Real measurements (with or without space) must still be captured cleanly.
        self.assertEqual(
            quantities("Measured 140ms, 45 ms, 40%, 12 MB, 240 B, 5 V, 30°, and 10s."),
            {
                (Decimal("140"), "ms"),
                (Decimal("45"), "ms"),
                (Decimal("40"), "%"),
                (Decimal("12"), "mb"),
                (Decimal("240"), "b"),
                (Decimal("5"), "v"),
                (Decimal("30"), "°"),
                (Decimal("10"), "s"),
            },
        )
        # Singular/plural units normalize consistently across notes, prose, tables, and charts.
        self.assertEqual(unit("point"), unit("points"))
        self.assertEqual(unit("iteration"), unit("iterations"))
        self.assertEqual(unit("milliseconds"), unit("ms"))
        verify_claims(
            section("Waiting earns 1.0 points whereas running earns 6 points."),
            "Worn wait earns 1 point then worn. Ready run yields 6 points.",
        )
        # Chart title with full unit name ("milliseconds") matches canonical unit ("ms") in evidence.
        plan = {
            "title": "Station timing",
            "body": [
                (
                    "Results",
                    "",
                    [
                        ("p", "Illustrative timing: North 12 ms, East 18 ms, West 23 ms."),
                        (
                            "fig",
                            "bar",
                            "Bar chart of illustrative timing by station.",
                            {
                                "title": "Execution Duration (milliseconds)",
                                "unit": "milliseconds",
                                "basis": "illustrative",
                                "dataExplanation": "Assumed durations supplied in draft notes.",
                                "bars": [["North", 12], ["East", 18], ["West", 23]],
                                "highlight": 1,
                            },
                        ),
                    ],
                )
            ],
            "quantitySources": [
                {"value": "12", "unit": "ms", "source": "draft notes"},
                {"value": "18", "unit": "ms", "source": "draft notes"},
                {"value": "23", "unit": "ms", "source": "draft notes"},
            ],
        }
        check_chart(plan["body"][0][2][1][3], plan["body"][0][2][0][1], "North 12 ms, East 18 ms, West 23 ms.")
        validate_semantics(plan)

    def test_step2_and_step3_bounded_qualitative_retry_on_unsupported_claims(self):
        d = _make_render_input(
            "caseStudy",
            "modern",
            contentSource="ai",
            topicInput="Access Control Governance in Campus Portals",
            totalPages=6,
            notes="",
        )
        sources = [
            {
                "text": "Role-based access control principles.",
                "annotations": [
                    {
                        "type": "url_citation",
                        "url": "https://csrc.nist.gov/projects/role-based-access-control",
                        "title": "NIST RBAC Project",
                    },
                    {
                        "type": "url_citation",
                        "url": "https://owasp.org/www-project-top-ten/",
                        "title": "OWASP Access Control Guidance",
                    },
                ],
            }
        ]
        bad_outline = {
            "title": "Access Control Governance in Campus Portals",
            "spellingSuggestion": "",
            "abstract": [
                "Campus portals enforce role separation and audit trails.",
                "The authentication filter reduced login latency by 45 ms.",
            ],
            "conclusion": ["Role separation prevents privilege escalation [1]."],
        }
        good_outline = {
            "title": "Access Control Governance in Campus Portals",
            "spellingSuggestion": "",
            "abstract": [
                "Campus portals require clear authorization rules separating students, faculty, and administrators.",
                "This case study examines role-based access control governance without unverified runtime claims.",
            ],
            "conclusion": [
                "Least-privilege policies reduce administrative risk across shared academic portals [1].",
                "Regular permission audits keep role assignments aligned with semester staffing changes [2].",
            ],
        }

        def make_pages(pages_spec, bad=False):
            out = []
            for sp in pages_spec:
                pid = sp["pageId"]
                secs = []
                for idx_r, req in enumerate(sp["requirements"]):
                    body_txt = (
                        f"Qualitative governance analysis for {req} demonstrating explicit role boundaries and audit accountability [1]."
                        if not bad
                        else f"Measured throughput improved by 40% during {req} [1]."
                    )
                    secs.append({"heading": req, "paragraphs": [body_txt, f"Second distinct operational implication for {req} covering review logs and revocation controls [2]."]})
                page_obj = {"pageId": pid, "sections": secs}
                if sp.get("draw"):
                    if sp["diagramType"] == "architecture":
                        page_obj["diagram"] = {
                            "type": "architecture",
                            "title": "Portal Access Layers",
                            "blocks": [
                                ["Identity", "Session check"],
                                ["Role Map", "Scope rules"],
                                ["Policy Gate", "Route guard"],
                                ["Audit Log", "Trace review"],
                            ],
                            "feedback": "Periodic privilege audit",
                        }
                        page_obj["caption"] = "Layered portal access governance architecture."
                    elif sp["diagramType"] == "flow":
                        page_obj["diagram"] = {
                            "type": "flow",
                            "nodes": ["Verify user", "Resolve role", "Check route", "Record audit"],
                        }
                        page_obj["caption"] = "Methodology flow. Sequential authorization decision path."
                    elif sp["diagramType"] == "compare":
                        page_obj["diagram"] = {
                            "type": "compare",
                            "leftTitle": "Ad-hoc Checks",
                            "rightTitle": "Role Governance",
                            "leftPoints": ["Scattered rules", "Harder audits"],
                            "rightPoints": ["Central policy", "Clear revocation"],
                        }
                        page_obj["caption"] = "Comparison of ad-hoc route checks and role-based governance."
                if sp.get("includeTable"):
                    page_obj["table"] = {
                        "title": f"Governance Controls for Page {pid}",
                        "rows": [
                            ["Control", "Governance Effect"],
                            [f"Scope {pid} A", f"Separates student and staff routes on stage {pid}"],
                            [f"Scope {pid} B", f"Logs rejected elevation attempts for review {pid}"],
                        ],
                    }
                out.append(page_obj)
            return {"pages": out}

        state = {"step2": 0, "batch_calls": 0}

        async def fake_provider(instruction, payload, search=False, timeout=60.0):
            if search:
                return sources
            if isinstance(payload, dict) and "pages" not in payload:
                state["step2"] += 1
                return bad_outline if state["step2"] == 1 else good_outline
            state["batch_calls"] += 1
            pages_req = payload["pages"]
            is_repair = any("repairNote" in sp for sp in pages_req)
            # First batch emits an unsupported 40% claim; repair pass fixes it cleanly.
            return make_pages(pages_req, bad=(not is_repair and pages_req[0]["pageId"] == 0))

        with patch.object(planner, "provider_call", side_effect=fake_provider):
            plan = asyncio.run(planner.automatic_async(d))
        self.assertEqual(state["step2"], 2)
        self.assertGreaterEqual(state["batch_calls"], 3)
        self.assertEqual(plan["title"], "Access Control Governance in Campus Portals")
        verify_claims(plan, "")
        validate_semantics(plan)


def test_single_style_request_audits_every_variant_and_rejects_stale_plan(client):
    did = _create_and_fill(client, "caseStudy", totalPages=9)
    base = f"/api/tools/assignments/drafts/{did}"
    response = client.post(
        base + "/render-pdf", json={"action": "generate", "includeAll": False}
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert set(data["qa"]["styles"]) == {"classic", "original", "modern"}
    assert data["qa"]["strict_fill"] and len(data["variants"]) == 1
    assert (
        client.put(
            base,
            json={
                "topicInput": "Trigonometric signal",
                "reportPlan": data["reportPlan"],
            },
        ).status_code
        == 200
    )
    assert (
        client.post(base + "/render-pdf", json={"action": "rerender"}).status_code
        == 422
    )
