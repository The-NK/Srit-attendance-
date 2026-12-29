"""V11 regression tests for stable named-ID architecture graphs, coordinate-independent routing,
bounded local figure recovery, JSON/table/ER/state recovery, and end-to-end induction motor rendering."""

from __future__ import annotations

import copy
import json
import unittest
from unittest.mock import AsyncMock, patch

from portal import ai_provider
from portal.pdf_engine import planner
from portal.pdf_engine.academic import audit as academic_audit, graph
from portal.pdf_engine.graphics import (
    architecture_legend_label, architecture_route_conflicts, architecture_routes,
)
from portal.pdf_engine.quality_gate import audit_pdf_bytes, figure_fit_problem
from portal.pdf_engine.report import STYLES, render as render_pdf_bytes


def _valid_named_motor_graph(*, with_nonadjacent: bool = True) -> dict:
    edges = [
        {"from": "supply", "to": "inverter", "type": "power"},
        {"from": "inverter", "to": "motor", "type": "power"},
        {"from": "motor", "to": "sensor", "type": "data"},
        {"from": "sensor", "to": "controller", "type": "data"},
        {"from": "command", "to": "controller", "type": "data"},
        {"from": "controller", "to": "inverter", "type": "feedback"},
    ]
    if with_nonadjacent:
        # Legitimate nonadjacent bypass (power feed monitor & direct command feedforward)
        edges.append({"from": "supply", "to": "motor", "type": "data"})
        edges.append({"from": "command", "to": "inverter", "type": "data"})
    return {
        "title": "Closed-Loop VFD Induction Motor Drive",
        "nodes": [
            {"id": "supply", "label": "3-Phase Supply"},
            {"id": "inverter", "label": "VFD Inverter"},
            {"id": "motor", "label": "Induction Motor"},
            {"id": "command", "label": "Speed Reference"},
            {"id": "controller", "label": "PI Controller"},
            {"id": "sensor", "label": "Speed Sensor"},
        ],
        "edges": edges,
    }


class TestV11ArchitectureGraphContract(unittest.TestCase):
    def test_named_id_graphs_3_to_8_nodes_and_idempotence(self):
        for count in range(3, 9):
            nodes = [{"id": f"stage_{i}", "label": f"Stage {i + 1}"} for i in range(count)]
            edges = [
                {"from": f"stage_{i}", "to": f"stage_{i + 1}", "type": "power" if i < 2 else "data"}
                for i in range(count - 1)
            ]
            # Add a nonadjacent feedback loop from last node back to first node
            edges.append({"from": f"stage_{count - 1}", "to": "stage_0", "type": "feedback"})
            raw = {"title": f"{count}-Stage Control Architecture", "nodes": nodes, "edges": edges}
            g1 = graph(raw)
            g2 = graph(g1)
            self.assertEqual(g1, g2)
            self.assertEqual(len(g1["nodes"]), count)
            self.assertEqual(len(g1["edges"]), count)
            self.assertIsNone(figure_fit_problem("architecture", g1))

    def test_legacy_zero_based_normalizes_deterministically_without_data_loss(self):
        legacy = {
            "nodes": ["Supply", "Inverter", "Motor", "Command", "Controller", "Sensor"],
            "edges": [
                [0, 1, "power"],
                [1, 2, "power"],
                [2, 5, "data"],
                [5, 4, "data"],
                [4, 1, "feedback"],
                [3, 4, "data"],
                [0, 2, "data"],  # nonadjacent same-row bypass
                [0, 5, "data"],  # nonadjacent cross-row diagonal
            ],
        }
        normalized = graph(legacy)
        self.assertEqual(
            [n["id"] for n in normalized["nodes"]],
            ["supply", "inverter", "motor", "command", "controller", "sensor"],
        )
        self.assertEqual(len(normalized["edges"]), 8)
        self.assertEqual(normalized, graph(normalized))
        self.assertIsNone(figure_fit_problem("architecture", normalized))

    def test_antiparallel_power_and_feedback_allowed_and_routed(self):
        data = {
            "title": "Regenerative Converter Loop",
            "nodes": [
                {"id": "grid", "label": "AC Grid"},
                {"id": "conv", "label": "PWM Converter"},
                {"id": "motor", "label": "Stator Winding"},
            ],
            "edges": [
                {"from": "grid", "to": "conv", "type": "power"},
                {"from": "conv", "to": "motor", "type": "power"},
                {"from": "motor", "to": "conv", "type": "feedback"},
            ],
        }
        g = graph(data)
        self.assertEqual(len(g["edges"]), 3)
        self.assertIsNone(figure_fit_problem("architecture", g))
        self.assertEqual(architecture_route_conflicts(g), [])

    def test_complex_architecture_routes_avoid_unrelated_boxes(self):
        nodes = [{"id": f"stage_{i}", "label": f"Stage {i + 1}"} for i in range(8)]
        edges = [
            {"from": f"stage_{i}", "to": f"stage_{i + 1}", "type": "power" if i < 2 else "data"}
            for i in range(7)
        ]
        edges.extend(
            [
                {"from": "stage_7", "to": "stage_0", "type": "feedback"},
                {"from": "stage_0", "to": "stage_5", "type": "data"},
                {"from": "stage_2", "to": "stage_6", "type": "data"},
            ]
        )
        g = graph({"title": "8-Stage Control Architecture", "nodes": nodes, "edges": edges})
        self.assertEqual(architecture_route_conflicts(g), [])
        routes = {(r["from"], r["to"]): r["points"] for r in architecture_routes(g)}
        stage1_to_6 = routes[("stage_0", "stage_5")]
        stage3_to_7 = routes[("stage_2", "stage_6")]
        vertical_xs = {
            round(stage1_to_6[0][0], 1),
            round(stage1_to_6[-1][0], 1),
            round(stage3_to_7[0][0], 1),
            round(stage3_to_7[-1][0], 1),
        }
        self.assertEqual(len(vertical_xs), 4)
        self.assertFalse(
            any("crosses" in item or "overlaps" in item for item in architecture_route_conflicts(g))
        )
        motor = graph(_valid_named_motor_graph(with_nonadjacent=True))
        self.assertEqual(architecture_route_conflicts(motor), [])

    def test_rejects_one_based_indices_without_silent_subtraction(self):
        # Exact failure class from production ("Page group 7: Invalid node index")
        one_based = {
            "nodes": ["Supply", "Inverter", "Motor", "Command", "Controller", "Sensor"],
            "edges": [
                [1, 2, "power"],
                [2, 3, "power"],
                [3, 6, "data"],
                [6, 5, "data"],
                [5, 2, "feedback"],
                [4, 5, "data"],
            ],
        }
        with self.assertRaisesRegex(ValueError, r"Invalid node index 6.*1-based"):
            graph(one_based)

    def test_rejects_malformed_endpoints_without_clamping_or_dropping(self):
        base_strs = ["Supply", "Inverter", "Motor"]
        base_dicts = [
            {"id": "supply", "label": "Supply"},
            {"id": "inverter", "label": "Inverter"},
            {"id": "motor", "label": "Motor"},
        ]
        bad_cases = [
            # Negative index
            ({"nodes": base_strs, "edges": [[-1, 1, "power"], [1, 2, "power"]]}, r"Invalid node index -1"),
            # Out-of-range index
            ({"nodes": base_strs, "edges": [[0, 1, "power"], [1, 7, "power"]]}, r"Invalid node index 7"),
            # Float index
            ({"nodes": base_strs, "edges": [[0, 1.5, "power"], [1, 2, "power"]]}, r"Invalid node index 1\.5"),
            # Boolean endpoint
            ({"nodes": base_strs, "edges": [[True, 1, "power"], [1, 2, "power"]]}, r"missing endpoint"),
            # Missing / None endpoint
            (
                {"nodes": base_dicts, "edges": [{"from": "supply", "to": None, "type": "power"}]},
                r"missing endpoint",
            ),
            # Stringified numeric index
            (
                {"nodes": base_strs, "edges": [["0", "1", "power"], ["1", "2", "power"]]},
                r"stringified numeric index",
            ),
            # Positional int against named dict nodes
            (
                {"nodes": base_dicts, "edges": [[0, 1, "power"], [1, 2, "power"]]},
                r"named nodes require string IDs",
            ),
            # Mixed int and string endpoints in one graph
            (
                {"nodes": base_strs, "edges": [[0, 1, "power"], ["Inverter", "Motor", "power"]]},
                r"cannot mix integer indices and string node IDs",
            ),
            # Unknown node reference
            (
                {
                    "nodes": base_dicts,
                    "edges": [
                        {"from": "supply", "to": "inverter", "type": "power"},
                        {"from": "inverter", "to": "ghost_box", "type": "power"},
                    ],
                },
                r"unknown endpoint",
            ),
            # Ambiguous ID vs label collision across distinct nodes
            (
                {
                    "nodes": [
                        {"id": "bus", "label": "DC Link"},
                        {"id": "stage", "label": "Bus"},
                        {"id": "load", "label": "Motor"},
                    ],
                    "edges": [
                        {"from": "bus", "to": "load", "type": "power"},
                        {"from": "stage", "to": "load", "type": "data"},
                    ],
                },
                r"Ambiguous endpoint 'bus'",
            ),
            # Mixed dict and string node definitions
            (
                {"nodes": [{"id": "a", "label": "A"}, "B", "C"], "edges": [["a", "B", "power"]]},
                r"consistently be \{id, label\} objects or plain labels",
            ),
            # Numeric node ID
            (
                {
                    "nodes": [
                        {"id": "1", "label": "Supply"},
                        {"id": "inv", "label": "Inverter"},
                        {"id": "mot", "label": "Motor"},
                    ],
                    "edges": [{"from": "1", "to": "inv", "type": "power"}],
                },
                r"non-numeric identifier",
            ),
            # Self-loop
            (
                {
                    "nodes": base_dicts,
                    "edges": [
                        {"from": "supply", "to": "inverter", "type": "power"},
                        {"from": "inverter", "to": "inverter", "type": "data"},
                        {"from": "inverter", "to": "motor", "type": "power"},
                    ],
                },
                r"self-loop",
            ),
            # Duplicate edge
            (
                {
                    "nodes": base_dicts,
                    "edges": [
                        {"from": "supply", "to": "inverter", "type": "power"},
                        {"from": "supply", "to": "inverter", "type": "data"},
                        {"from": "inverter", "to": "motor", "type": "power"},
                    ],
                },
                r"duplicate edge",
            ),
            # Overlapping reverse non-feedback edge
            (
                {
                    "nodes": base_dicts,
                    "edges": [
                        {"from": "supply", "to": "inverter", "type": "power"},
                        {"from": "inverter", "to": "supply", "type": "power"},
                        {"from": "inverter", "to": "motor", "type": "power"},
                    ],
                },
                r"overlapping reverse",
            ),
            # Disconnected component
            (
                {
                    "nodes": [
                        {"id": "a", "label": "Supply"},
                        {"id": "b", "label": "Inverter"},
                        {"id": "c", "label": "Motor"},
                        {"id": "d", "label": "Isolated Box"},
                    ],
                    "edges": [
                        {"from": "a", "to": "b", "type": "power"},
                        {"from": "b", "to": "c", "type": "power"},
                    ],
                },
                r"Disconnected architecture: unreachable node\(s\) d",
            ),
            # Open feedback edge
            (
                {
                    "nodes": base_dicts,
                    "edges": [
                        {"from": "supply", "to": "inverter", "type": "power"},
                        {"from": "inverter", "to": "motor", "type": "feedback"},
                    ],
                },
                r"must close a directed forward loop",
            ),
            # Feedback-only 2-cycle rejected as overlapping reverse feedback edge
            (
                {
                    "nodes": base_dicts,
                    "edges": [
                        {"from": "supply", "to": "inverter", "type": "feedback"},
                        {"from": "inverter", "to": "supply", "type": "feedback"},
                        {"from": "inverter", "to": "motor", "type": "power"},
                    ],
                },
                r"overlapping reverse 'feedback' edge",
            ),
            # Feedback-only 3-cycle without any forward power/data edge
            (
                {
                    "nodes": base_dicts,
                    "edges": [
                        {"from": "supply", "to": "inverter", "type": "feedback"},
                        {"from": "inverter", "to": "motor", "type": "feedback"},
                        {"from": "motor", "to": "supply", "type": "feedback"},
                    ],
                },
                r"must close a directed forward loop",
            ),
            # Invalid edge type
            (
                {
                    "nodes": base_dicts,
                    "edges": [
                        {"from": "supply", "to": "inverter", "type": "signal"},
                        {"from": "inverter", "to": "motor", "type": "power"},
                    ],
                },
                r"invalid edge type",
            ),
        ]
        for payload, pattern in bad_cases:
            with self.subTest(pattern=pattern):
                with self.assertRaisesRegex(ValueError, pattern):
                    graph(payload)

    def test_snake_case_sum_and_prod_node_ids_pass_v4_latex_guard(self):
        plan = {
            "title": "Closed-Loop Speed Regulation of Three-Phase Induction Motor",
            "units": [
                ["Symbol", "Quantity", "Unit"],
                ["Ns", "Synchronous speed", "rpm"],
                ["s", "Per-unit slip", "%"],
                ["T", "Electromagnetic torque", "Nm"],
            ],
            "abstract": [("p", "This report studies induction motor speed regulation.")],
            "body": [
                (
                    "System Design",
                    "Chapter 3",
                    [
                        (
                            "fig",
                            "architecture",
                            "Closed-loop induction motor architecture with summing junction.",
                            {
                                "title": "Drive Loop",
                                "nodes": [
                                    {"id": "sum_junction", "label": "Error Summing"},
                                    {"id": "prod_stage", "label": "PWM Inverter"},
                                    {"id": "motor_load", "label": "Induction Motor"},
                                ],
                                "edges": [
                                    {"from": "sum_junction", "to": "prod_stage", "type": "data"},
                                    {"from": "prod_stage", "to": "motor_load", "type": "power"},
                                    {"from": "motor_load", "to": "sum_junction", "type": "feedback"},
                                ],
                            },
                        ),
                        ("ref", "[1]", "Chapman, S. J., Electric Machinery Fundamentals, 5th ed., McGraw-Hill.", ""),
                        ("ref", "[2]", "Krause, P. C., Analysis of Electric Machinery and Drive Systems, Wiley.", ""),
                        ("ref", "[3]", "Fitzgerald, A. E., Electric Machinery, 6th ed., McGraw-Hill.", ""),
                    ],
                )
            ],
        }
        planner.validate_plan_v4_guards(plan, "mini")


class TestV11BoundedFigureAndJsonRecovery(unittest.IsolatedAsyncioTestCase):
    async def test_page_group_7_invalid_node_index_recovers_locally_preserving_prose(self):
        prose_text = (
            "In this illustrative induction motor drive, the 50 Hz three-phase supply feeds a VFD inverter "
            "driving a 4-pole motor at 1450 rpm with 1500 rpm synchronous speed and 3.33% slip."
        )
        malformed_page = {
            "pageId": 7,
            "sections": [{"heading": "Drive Architecture", "paragraphs": [prose_text]}],
            "caption": "Closed-loop three-phase induction motor drive architecture.",
            "diagram": {
                "type": "architecture",
                "nodes": ["Supply", "Inverter", "Motor", "Command", "Controller", "Sensor"],
                "edges": [
                    [1, 2, "power"],
                    [2, 3, "power"],
                    [3, 6, "data"],
                    [6, 5, "data"],
                    [5, 2, "feedback"],
                    [4, 5, "data"],
                ],
            },
        }
        spec = {"pageId": 7, "diagramType": "architecture", "diagramSubject": "Model or architecture"}
        repaired_diagram = {
            "type": "architecture",
            **_valid_named_motor_graph(with_nonadjacent=True),
        }
        mock_call = AsyncMock(
            return_value={
                "diagram": repaired_diagram,
                "caption": "Closed-loop three-phase induction motor drive architecture.",
            }
        )
        with patch.object(planner, "_cached_call", mock_call):
            fig = await planner._checked_figure(
                malformed_page, spec, "mini", 0, "Three-Phase Induction Motor Speed Control", "", set()
            )
        mock_call.assert_awaited_once()
        repair_payload = mock_call.await_args.args[1]
        self.assertIn("Invalid node index 6", repair_payload["problem"])
        self.assertIn("stable named node IDs", repair_payload["expectedSchema"])
        self.assertEqual(repair_payload["attemptNumber"], 1)
        self.assertTrue(repair_payload["existingComponents"])
        # Original page prose untouched
        self.assertEqual(malformed_page["sections"][0]["paragraphs"][0], prose_text)
        self.assertEqual(fig[0], "fig")
        self.assertEqual(fig[1], "architecture")
        self.assertEqual(len(fig[3]["nodes"]), 6)
        self.assertEqual(len(fig[3]["edges"]), 8)
        self.assertIsNone(figure_fit_problem("architecture", fig[3]))

    async def test_bounded_two_attempt_recovery_and_clean_exhaustion(self):
        malformed_page = {
            "pageId": 7,
            "sections": [{"heading": "Drive Architecture", "paragraphs": ["Architecture overview."]}],
            "caption": "Closed-loop drive architecture.",
            "diagram": {
                "type": "architecture",
                "nodes": ["Supply", "Inverter", "Motor"],
                "edges": [[1, 2, "power"], [2, 3, "power"]],
            },
        }
        spec = {"pageId": 7, "diagramType": "architecture", "diagramSubject": "Model or architecture"}
        # Attempt 1 returns a disconnected graph; Attempt 2 succeeds with valid named IDs
        attempt_1_bad = {
            "diagram": {
                "type": "architecture",
                "nodes": [
                    {"id": "supply", "label": "Supply"},
                    {"id": "inverter", "label": "Inverter"},
                    {"id": "motor", "label": "Motor"},
                    {"id": "orphan", "label": "Unused Box"},
                ],
                "edges": [
                    {"from": "supply", "to": "inverter", "type": "power"},
                    {"from": "inverter", "to": "motor", "type": "power"},
                ],
            },
            "caption": "Closed-loop drive architecture.",
        }
        attempt_2_good = {
            "diagram": {"type": "architecture", **_valid_named_motor_graph(with_nonadjacent=False)},
            "caption": "Closed-loop drive architecture.",
        }
        mock_call = AsyncMock(side_effect=[attempt_1_bad, attempt_2_good])
        with patch.object(planner, "_cached_call", mock_call):
            fig = await planner._checked_figure(malformed_page, spec, "mini", 0, "Induction Motor", "", set())
        self.assertEqual(mock_call.await_count, 2)
        second_payload = mock_call.await_args_list[1].args[1]
        self.assertEqual(second_payload["attemptNumber"], 2)
        self.assertEqual(len(second_payload["previousErrors"]), 2)
        self.assertIn("Disconnected architecture", second_payload["problem"])
        self.assertEqual(fig[1], "architecture")

        # Exhaustion: both repair attempts still fail -> fails closed with exact Page group 7 diagnostic
        mock_exhaust = AsyncMock(side_effect=[attempt_1_bad, attempt_1_bad])
        with patch.object(planner, "_cached_call", mock_exhaust):
            with self.assertRaisesRegex(ValueError, r"^Page group 7: Disconnected architecture"):
                await planner._checked_figure(malformed_page, spec, "mini", 0, "Induction Motor", "", set())
        self.assertEqual(mock_exhaust.await_count, 2)

    async def test_truncated_architecture_label_caught_and_repaired_inside_checked_figure(self):
        bad_label_page = {
            "pageId": 7,
            "sections": [{"heading": "Architecture", "paragraphs": ["Drive architecture."]}],
            "caption": "Motor drive architecture.",
            "diagram": {
                "type": "architecture",
                "nodes": [
                    {"id": "supply", "label": "Supply of"},
                    {"id": "inverter", "label": "Inverter"},
                    {"id": "motor", "label": "Motor"},
                ],
                "edges": [
                    {"from": "supply", "to": "inverter", "type": "power"},
                    {"from": "inverter", "to": "motor", "type": "power"},
                ],
            },
        }
        spec = {"pageId": 7, "diagramType": "architecture", "diagramSubject": "Model or architecture"}
        good_resp = {
            "diagram": {"type": "architecture", **_valid_named_motor_graph(with_nonadjacent=False)},
            "caption": "Motor drive architecture.",
        }
        mock_call = AsyncMock(return_value=good_resp)
        with patch.object(planner, "_cached_call", mock_call):
            fig = await planner._checked_figure(bad_label_page, spec, "mini", 0, "Induction Motor", "", set())
        mock_call.assert_awaited_once()
        self.assertEqual(fig[3]["nodes"][0]["label"], "3-Phase Supply")

    def test_related_recoverable_tables_er_state_and_json_parsing(self):
        # 1. Split headers + rows table recovery
        tbl = planner._parse_optional_table(
            {
                "title": "Induction Motor Operating Summary",
                "headers": ["Parameter", "Value"],
                "rows": [
                    ["Supply Frequency", "50 Hz"],
                    ["Synchronous Speed", "1500 rpm"],
                    ["Full-Load Slip", "3.33%"],
                ],
            }
        )
        self.assertIsNotNone(tbl)
        self.assertEqual(tbl[1][0], ["Parameter", "Value"])
        self.assertEqual(len(tbl[1]), 4)

        # 2. ER named-endpoint resolution + cardinality normalization + invalid index rejection
        er_page = {
            "caption": "Normalized relational database schema for student courses.",
            "diagram": {
                "type": "er",
                "title": "Academic Enrollment ER Model",
                "entities": [
                    {"name": "Student", "keys": "PK: student_id", "attributes": ["full_name", "branch"]},
                    {"name": "Enrollment", "keys": "PK: enroll_id; FK: student_id", "attributes": ["grade"]},
                ],
                "relationships": [
                    {"from": "Student", "to": "Enrollment", "cardinality": "1:M", "label": "registers"}
                ],
            },
        }
        er_fig, _ = planner._parse_diagram(er_page, "er", "mini", 0)
        self.assertEqual(er_fig[3]["relationships"][0]["from"], 0)
        self.assertEqual(er_fig[3]["relationships"][0]["to"], 1)
        self.assertEqual(er_fig[3]["relationships"][0]["cardinality"], "1:N")

        er_bad = copy.deepcopy(er_page)
        er_bad["diagram"]["relationships"][0]["to"] = 2  # 1-based / out-of-range
        with self.assertRaisesRegex(ValueError, r"Invalid er node index 2"):
            planner._parse_diagram(er_bad, "er", "mini", 0)

        # 3. State named-endpoint resolution + stringified-index rejection
        st_page = {
            "caption": "Motor operating state transitions.",
            "diagram": {
                "type": "state",
                "title": "Drive States",
                "states": [
                    {"name": "Idle", "detail": "0 rpm"},
                    {"name": "Running", "detail": "1450 rpm"},
                ],
                "transitions": [
                    {"from": "Idle", "to": "Running", "label": "start"},
                    {"from": "Running", "to": "Idle", "label": "stop"},
                ],
            },
        }
        st_fig, _ = planner._parse_diagram(st_page, "state", "mini", 0)
        self.assertEqual(st_fig[3]["transitions"][0]["from"], 0)
        self.assertEqual(st_fig[3]["transitions"][0]["to"], 1)

        st_bad = copy.deepcopy(st_page)
        st_bad["diagram"]["transitions"][0]["from"] = "0"
        with self.assertRaisesRegex(ValueError, r"Invalid state endpoint '0'"):
            planner._parse_diagram(st_bad, "state", "mini", 0)

        # 4. Lenient JSON recovery: BOM + string-array missing commas + 6 missing object/field commas
        bom_and_array = '\ufeff{"nodes":["Supply" "Inverter" "Motor"],"a":1\n"b":2\n"c":3\n"d":4\n"e":5\n"f":6}'
        parsed = ai_provider._parse_llm_json_lenient(bom_and_array)
        self.assertEqual(parsed["nodes"], ["Supply", "Inverter", "Motor"])
        self.assertEqual(parsed["f"], 6)
        # Still rejects truncated JSON strictly
        with self.assertRaises(json.JSONDecodeError):
            ai_provider._parse_llm_json_lenient('{"nodes":["Supply", "Inverter"')

        # 5. sanitize_edited_plan preserves canonical named-ID architecture payload
        sample_plan = {
            "title": "Closed-Loop VFD Induction Motor Speed Control",
            "body": [
                [
                    "System Design",
                    "",
                    [
                        ["p", "This report reviews closed-loop VFD induction motor speed regulation [1]."],
                        [
                            "fig",
                            "architecture",
                            "Closed-loop induction motor drive architecture.",
                            _valid_named_motor_graph(with_nonadjacent=True),
                        ],
                    ],
                ]
            ],
            "refs": ["Chapman, S. J., Electric Machinery Fundamentals, 5th ed., McGraw-Hill."],
        }
        sanitized = planner.sanitize_edited_plan("caseStudy", sample_plan)
        fig_payload = sanitized["body"][0][2][1][3]
        self.assertEqual(fig_payload["title"], "Closed-Loop VFD Induction Motor Drive")
        self.assertEqual(len(fig_payload["nodes"]), 6)
        self.assertEqual(len(fig_payload["edges"]), 8)


class TestV11EndToEndInductionMotorRendering(unittest.TestCase):
    def _build_induction_motor_mini_plan(self) -> dict:
        from portal.pdf_engine.database_example import build as build_db_mini

        # Start from a structurally valid 24-page Mini Project scaffold and replace Chapter 3
        # with an Induction Motor closed-loop architecture (with nonadjacent edges) + verified V11 motor math.
        plan = build_db_mini()
        plan = copy.deepcopy(plan)
        plan["title"] = "Closed-Loop Speed Control of Three-Phase Induction Motors"
        motor_para = (
            "In this illustrative three-phase induction motor analysis, a 50 Hz fixed frequency four-pole machine "
            "develops a synchronous speed of 1500 rpm and operates at 1450 rpm under rated mechanical load, "
            "corresponding to a slip of 3.33% and a rotor induced frequency of 1.67 Hz [1]. "
            "Reducing stator voltage to 70% through a soft starter lowers locked-rotor starting torque to 49% "
            "of full-voltage torque, whereas a variable-frequency inverter preserves air-gap flux and delivers "
            "a shaft torque of 49.39 Nm at 7500 W mechanical power [2]."
        )
        # Put the motor equation + prose + named-ID architecture figure cleanly on Chapter 3 page 1
        replaced_fig = False
        for pg_idx, (title_s, ch_s, blocks) in enumerate(plan["body"]):
            if pg_idx == 0:
                blocks.insert(1, ("p", motor_para))
            for bi, blk in enumerate(blocks):
                if blk[0] == "fig" and not replaced_fig:
                    blocks[bi] = (
                        "fig",
                        "architecture",
                        "Closed-loop three-phase induction motor drive architecture with nonadjacent bypass links.",
                        graph(_valid_named_motor_graph(with_nonadjacent=True)),
                    )
                    replaced_fig = True
                    break
            if replaced_fig and pg_idx > 0:
                break
        self.assertTrue(replaced_fig)
        return plan

    def test_induction_motor_architecture_renders_and_audits_all_three_styles(self):
        plan = self._build_induction_motor_mini_plan()
        # Verify V11 induction motor audit passes on the plan!
        academic_audit("Three-Phase Induction Motor Speed Control", plan)

        base_d = {
            "kind": "mini",
            "source": "sample",
            "modeInput": "title",
            "input": plan["title"],
            "branch": "EEE",
            "year": "2026-2027",
            "student": "K. Sai Kiran",
            "studentName": "K. Sai Kiran",
            "roll": "234G1A0201",
            "rollNumber": "234G1A0201",
            "guide": "Dr. R. Subba Rao",
            "designation": "Associate Professor",
            "coordinator": "Dr. R. Subba Rao",
            "hod": "Dr. M. Narendra Kumar",
            "hodDesignation": "Professor & Head",
            "assessment": "CAA",
            "place": "Ananthapuramu",
            "date": "26-12-2026",
            "pages": 24,
            "photos": [],
        }

        for style in STYLES:
            with self.subTest(style=style):
                pdf_bytes = render_pdf_bytes({**base_d, "style": style}, plan)
                self.assertTrue(pdf_bytes.startswith(b"%PDF"))
                qa = audit_pdf_bytes(
                    pdf_bytes,
                    expected_pages=24,
                    kind="mini",
                    style=style,
                    plan=plan,
                    strict_fill=True,
                )
                self.assertTrue(qa["ok"], f"{style} failed strict audit: {qa.get('errors')}")
                self.assertEqual(qa["errors"], [])

    def test_case_study_and_seminar_with_named_id_architecture_all_styles(self):
        from portal.pdf_engine.worked_examples import maintenance, oral_history
        from portal.pdf_engine.report import seed

        cs_plan = copy.deepcopy(maintenance("Industrial Drive Control Case Study", seed["caseStudy"]["sections"]))
        # Inject our named-ID architecture diagram with nonadjacent edges into page 2 of Case Study
        injected = False
        for _t, _c, blocks in cs_plan["body"]:
            for bi, blk in enumerate(blocks):
                if blk[0] == "fig" and not injected:
                    blocks[bi] = (
                        "fig",
                        "architecture",
                        "Closed-loop VFD induction motor architecture showing power, data, and feedback paths.",
                        graph(_valid_named_motor_graph(with_nonadjacent=True)),
                    )
                    injected = True
                    break
            if injected:
                break
        self.assertTrue(injected)

        cs_d = {
            "kind": "caseStudy",
            "source": "sample",
            "modeInput": "title",
            "input": cs_plan["title"],
            "branch": "EEE",
            "year": "2026-2027",
            "student": "K. Sai Kiran",
            "studentName": "K. Sai Kiran",
            "roll": "234G1A0201",
            "rollNumber": "234G1A0201",
            "course": "Electrical Drives",
            "courseTitle": "Electrical Drives",
            "courseCode": "234G1A0201",
            "courseType": "Theory",
            "regulation": "SRIT R23",
            "classLine": "III B.Tech, II Sem, Section A",
            "coordinator": "Dr. R. Subba Rao",
            "assessment": "CAA",
            "place": "Ananthapuramu",
            "date": "26-12-2026",
            "pages": 9,
            "rubric": seed["caseStudy"]["rubric"],
            "photos": [],
        }
        for style in STYLES:
            with self.subTest(kind="caseStudy", style=style):
                pdf_bytes = render_pdf_bytes({**cs_d, "style": style}, cs_plan)
                qa = audit_pdf_bytes(
                    pdf_bytes, expected_pages=9, kind="caseStudy", style=style, plan=cs_plan, strict_fill=True
                )
                self.assertTrue(qa["ok"], f"Case Study {style} failed audit: {qa.get('errors')}")

        sem_plan = copy.deepcopy(oral_history("Closed-Loop Induction Motor Drive Seminar", seed["seminar"]["sections"]))
        sem_injected = False
        for _t, _c, blocks in sem_plan["body"]:
            for bi, blk in enumerate(blocks):
                if blk[0] == "fig" and not sem_injected:
                    blocks[bi] = (
                        "fig",
                        "architecture",
                        "Three-phase induction motor feedback control architecture.",
                        graph(_valid_named_motor_graph(with_nonadjacent=True)),
                    )
                    sem_injected = True
                    break
            if sem_injected:
                break
        self.assertTrue(sem_injected)

        sem_d = {
            **cs_d,
            "kind": "seminar",
            "input": sem_plan["title"],
            "guide": "Dr. R. Subba Rao",
            "presentationDate": "26-12-2026",
            "duration": "20 minutes",
            "mode": "Offline",
            "sdgs": "SDG 7, SDG 9",
            "rubric": seed["seminar"]["rubric"],
        }
        for style in STYLES:
            with self.subTest(kind="seminar", style=style):
                pdf_bytes = render_pdf_bytes({**sem_d, "style": style}, sem_plan)
                qa = audit_pdf_bytes(
                    pdf_bytes, expected_pages=9, kind="seminar", style=style, plan=sem_plan, strict_fill=True
                )
                self.assertTrue(qa["ok"], f"Seminar {style} failed audit: {qa.get('errors')}")

    def _build_pure_induction_motor_12p_plan(self) -> dict:
        title = "Closed-Loop Speed Control of Three-Phase Induction Motors"
        return {
            "title": title,
            "bodyStart": 8,
            "units": [
                ["Symbol", "Quantity", "Unit"],
                ["f", "Stator supply frequency", "Hz"],
                ["P", "Number of stator magnetic poles", "dimensionless"],
                ["Ns", "Synchronous rotating field speed", "rpm"],
                ["N", "Mechanical rotor shaft speed", "rpm"],
                ["s", "Per-unit operating slip", "%"],
                ["T", "Rated mechanical shaft torque", "Nm"],
            ],
            "abstract": [
                (
                    "p",
                    "Three-phase squirrel-cage induction motors serve as the dominant industrial prime movers for pumps, "
                    "compressors, fans, and conveyors because of their rugged rotor construction, low maintenance cost, and "
                    "reliable operation on utility power. Under fixed frequency operation, however, rotor speed remains tightly "
                    "coupled to line frequency and pole count, restricting process adaptability across variable mechanical loads.",
                ),
                (
                    "p",
                    "This mini project examines electromagnetic speed-torque relationships, reduced-voltage soft starter "
                    "characteristics, and closed-loop variable-frequency inverter control for a three-phase induction motor. "
                    "Using an illustrative four-pole 50 Hz machine operating at 1450 rpm and 7500 W shaft power, deterministic "
                    "calculations establish synchronous speed, operating slip, rotor frequency, starting torque scaling, and "
                    "rated mechanical torque before comparing drive topologies.",
                ),
                (
                    "p",
                    "A coordinate-independent closed-loop drive architecture links the three-phase utility supply, PWM "
                    "inverter, induction motor, speed sensor, speed reference command, and proportional-integral controller "
                    "with explicit power, data, and feedback pathways. The analytical comparison distinguishes soft starter "
                    "inrush reduction from constant-flux inverter regulation while documenting core loss and harmonic limits.",
                ),
                (
                    "table",
                    [
                        ["Parameter", "Illustrative Value", "Engineering Significance"],
                        ["Supply Frequency (f)", "50 Hz", "Sets synchronous rotating field speed"],
                        ["Synchronous Speed (Ns)", "1500 rpm", "Four-pole rotating magnetic field rate"],
                        ["Operating Slip (s)", "3.33%", "Rotor lag producing induced torque"],
                        ["Rated Shaft Torque (T)", "49.39 Nm", "Delivered mechanical load torque"],
                    ],
                    [0.32, 0.24, 0.44],
                    "Illustrative Four-Pole Induction Motor Summary",
                ),
            ],
            "body": [
                (
                    "Introduction",
                    "Chapter 1",
                    [
                        ("h", "1.1 Industrial Role and Fixed-Frequency Limitations"),
                        (
                            "p",
                            "Three-phase induction motors convert balanced polyphase electrical power into rotary mechanical "
                            "work through electromagnetic induction across the stator-rotor air gap [1]. Because squirrel-cage "
                            "rotors require no sliding brushes or slip rings, they withstand dusty, humid, and continuous-duty "
                            "industrial environments with minimal preventative maintenance. When connected directly across a "
                            "fixed frequency utility supply, the stator establishes a rotating magnetic field whose speed is "
                            "strictly dictated by supply frequency and stator pole count [1]. Under rated load, the rotor lags "
                            "slightly behind synchronous speed so that relative flux motion induces rotor currents capable of "
                            "developing opposing electromagnetic torque.",
                        ),
                        (
                            "p",
                            "Direct-on-line starting creates severe mechanical and electrical stress because the stationary "
                            "rotor experiences full stator frequency, producing high locked-rotor current that depresses local "
                            "feeder voltage [2]. Where process equipment such as centrifugal pumps or HVAC blowers requires "
                            "variable flow, throttling valves or mechanical dampers waste energy while the motor continues "
                            "running near synchronous speed. Understanding how voltage and frequency jointly govern air-gap "
                            "flux and shaft torque is therefore essential for selecting an appropriate drive architecture [3].",
                        ),
                        ("h", "1.2 Objectives and Analytical Scope"),
                        (
                            "p",
                            "This mini project establishes a disciplined analytical baseline for closed-loop induction motor "
                            "speed regulation without relying on unverified laboratory claims [1]. First, it derives and checks "
                            "an illustrative 50 Hz, four-pole motor operating point at 1450 rpm and 7500 W shaft output to "
                            "confirm synchronous speed (1500 rpm), slip (3.33%), rotor frequency (1.67 Hz), and rated shaft "
                            "torque (49.39 Nm) [2]. Second, it evaluates reduced-voltage soft starter starting torque scaling "
                            "(70% stator voltage yielding 49% starting torque) against constant volts-per-hertz inverter control "
                            "that maintains air-gap flux across a wide speed envelope [3].",
                        ),
                        (
                            "fig",
                            "flow",
                            "Analytical workflow linking motor equations, drive architecture, and comparative evaluation.",
                            ["Motor Parameters", "Slip & Torque Math", "Drive Architecture", "Comparative Review"],
                        ),
                    ],
                ),
                (
                    "Literature Review",
                    "Chapter 2",
                    [
                        ("h", "2.1 Classical Induction Machine Theory and Equivalent Models"),
                        (
                            "p",
                            "Standard electrical machinery references model steady-state induction motor behavior through the "
                            "per-phase equivalent circuit comprising stator resistance, stator leakage reactance, magnetizing "
                            "branch reactance, and slip-dependent referred rotor resistance [1]. This framework explains why "
                            "air-gap power divides cleanly between rotor copper loss and developed mechanical power in strict "
                            "proportion to operating slip. Maintaining low slip during steady-state running limits rotor ohmic "
                            "heating and preserves acceptable electrical efficiency across rated operating conditions [1, 2].",
                        ),
                        (
                            "p",
                            "Fitzgerald et al. further demonstrate that developed electromagnetic torque scales with the square "
                            "of applied stator voltage when frequency remains fixed, which explains both the sensitivity of "
                            "direct-connected motors to feeder sags and the sharp starting-torque penalty of reduced-voltage "
                            "starters [3]. When stator voltage drops to 70% of nominal rating during a soft starter ramp, "
                            "starting torque falls quadratically to 49% of its full-voltage value, restricting soft starters to "
                            "low-breakaway loads such as unloaded fans and centrifugal pumps [2, 3].",
                        ),
                        ("h", "2.2 Evolution of Solid-State Variable-Frequency Drives"),
                        (
                            "p",
                            "Modern power electronics replaced bulky motor-generator sets and wound-rotor resistance banks "
                            "with voltage-source inverters controlled through pulse-width modulation [2]. By adjusting stator "
                            "voltage proportionally with supply frequency, scalar volts-per-hertz drives preserve approximately "
                            "constant air-gap magnetic flux below base speed while enabling smooth acceleration from standstill "
                            "without excessive inrush current [2, 3]. Adding closed-loop rotor speed feedback compensates for "
                            "load-induced slip drop, keeping shaft speed closely aligned with the operator reference.",
                        ),
                        (
                            "fig",
                            "compare",
                            "Comparison of reduced-voltage soft starters against closed-loop variable-frequency inverters.",
                            {
                                "leftTitle": "Soft Starter (Fixed f)",
                                "rightTitle": "VFD Inverter (Closed Loop)",
                                "leftPoints": [
                                    "Reduces stator voltage at 50 Hz",
                                    "70% voltage yields 49% torque",
                                    "No steady-state speed regulation",
                                    "Low cost for unloaded starts",
                                ],
                                "rightPoints": [
                                    "Adjusts voltage and frequency",
                                    "Preserves constant air-gap flux",
                                    "Closed-loop slip compensation",
                                    "Higher cost and PWM harmonics",
                                ],
                            },
                        ),
                    ],
                ),
                (
                    "Drive Architecture and Control Design",
                    "Chapter 3",
                    [
                        ("h", "3.1 Closed-Loop Variable-Frequency Drive Architecture"),
                        (
                            "p",
                            "The proposed drive architecture separates high-current power conversion from low-voltage digital "
                            "feedback sensing so that electromagnetic transients do not corrupt speed regulation [2]. Three-phase "
                            "utility power enters the VFD inverter stage, where a diode rectifier, DC link capacitor bank, and "
                            "IGBT switching bridge synthesize variable-frequency three-phase stator waveforms for the induction "
                            "motor [1, 2]. A shaft-mounted speed sensor converts mechanical rotation into digital pulses routed "
                            "back to the proportional-integral controller, which compares measured speed against the speed "
                            "reference command and issues closed-loop switching corrections to the inverter [3].",
                        ),
                        (
                            "fig",
                            "architecture",
                            "Closed-loop three-phase induction motor drive architecture showing power, data, and feedback paths.",
                            graph(_valid_named_motor_graph(with_nonadjacent=True)),
                        ),
                        ("h", "3.2 Subsystem Interfaces and Protection Constraints"),
                        (
                            "p",
                            "Direct supervisory monitoring links the utility supply to motor protection diagnostics while a "
                            "feedforward command path informs inverter ramp limiting during sudden speed reference changes [2]. "
                            "At low frequencies, stator winding resistance absorbs a noticeable fraction of applied terminal "
                            "voltage, requiring controlled low-frequency voltage boost to maintain rated magnetizing flux without "
                            "saturating the stator core [1, 3]. Above rated base frequency, terminal voltage reaches the supply "
                            "ceiling and the machine enters field weakening, where maximum available torque declines inversely "
                            "with rotor speed.",
                        ),
                        (
                            "p",
                            "Safe closed-loop implementation also requires thermal overload protection, DC-bus overvoltage "
                            "clamping during rapid deceleration, and proper cable shielding to mitigate pulse-width modulation "
                            "common-mode currents [2, 3]. Isolating analog and encoder feedback wiring from power leads prevents "
                            "spurious speed-error spikes from destabilizing the proportional-integral control loop.",
                        ),
                    ],
                ),
                (
                    "Worked Analysis and Engineering Trade-Offs",
                    "Chapter 4",
                    [
                        ("h", "4.1 Illustrative Steady-State and Starting Calculations"),
                        (
                            "p",
                            "To ground the architecture in verifiable electromagnetic mechanics, consider an illustrative "
                            "three-phase induction motor rated for a 50 Hz fixed frequency supply with four stator poles, a "
                            "loaded shaft speed of 1450 rpm, and 7500 W mechanical shaft output [1]. Synchronous speed equals "
                            "Ns = 120 × 50 / 4 = 1500 rpm, producing a percentage slip of s = ((1500 - 1450) / 1500) × 100 = 3.33% and "
                            "a rotor induced frequency of fr = 0.03333 × 50 = 1.67 Hz [1, 2]. Dividing shaft power by angular "
                            "speed yields an illustrative rated mechanical torque of T = 49.39 Nm [3].",
                        ),
                        ("eq", "Ns = 120 f / P = 1500 rpm"),
                        (
                            "p",
                            "Applying a reduced-voltage soft starter at 70% of nominal stator voltage reduces starting torque "
                            "proportionally to the voltage ratio squared, giving 0.70 × 0.70 = 0.49, or 49% of direct-on-line starting "
                            "torque [2, 3]. While this effectively curtails feeder voltage dips for light inertial loads, heavy "
                            "conveyors or positive-displacement compressors can stall under reduced starting torque. By "
                            "contrast, a variable-frequency inverter ramps stator frequency smoothly from low speed while "
                            "preserving rated air-gap flux, avoiding the quadratic torque collapse of fixed-frequency starting.",
                        ),
                        (
                            "table",
                            [
                                ["Operating Method", "Voltage / Frequency", "Torque & Speed Behavior"],
                                ["Direct-on-Line", "100% V at 50 Hz", "High inrush; fixed near 1450 rpm"],
                                ["Soft Starter", "70% V at 50 Hz", "49% starting torque; no speed control"],
                                ["VFD Inverter", "Variable V/f", "Preserved flux; closed-loop speed"],
                            ],
                            [0.28, 0.28, 0.44],
                            "Comparative Starting and Speed-Control Characteristics",
                        ),
                        ("h", "4.2 Practical Limitations and Assumptions"),
                        (
                            "p",
                            "These illustrative figures assume balanced sinusoidal excitation, negligible stator resistance "
                            "drop at rated speed, and constant rotor parameters without magnetic saturation or thermal drift [1]. "
                            "Actual industrial drives experience PWM switching losses, stator harmonic heating, reduced shaft "
                            "fan cooling at low speeds, and bearing-current wear unless output filters and derating curves are "
                            "applied during commissioning [2, 3].",
                        ),
                    ],
                ),
                (
                    "Conclusion",
                    "",
                    [
                        (
                            "p",
                            "This mini project analyzed closed-loop speed regulation for three-phase induction motors using "
                            "an illustrative 50 Hz, four-pole, 7500 W operating baseline [1]. Deterministic calculations "
                            "confirmed a synchronous speed of 1500 rpm, operating slip of 3.33% at 1450 rpm, rotor frequency "
                            "of 1.67 Hz, rated shaft torque of 49.39 Nm, and a 49% starting-torque ceiling when stator voltage "
                            "is reduced to 70% through a fixed-frequency soft starter [2]. Every numerical step links directly "
                            "to the equivalent-circuit equations without introducing unverified laboratory measurements.",
                        ),
                        (
                            "p",
                            "Comparing drive topologies shows that soft starters remain economical where only starting-current "
                            "limitation on low-breakaway loads is needed, whereas closed-loop variable-frequency inverters are "
                            "necessary whenever continuous speed regulation and preserved low-speed torque are required [3, 4]. "
                            "Separating power conversion from feedback sensing inside a modular coordinate-free architecture "
                            "clarifies power, data, and feedback boundaries while simplifying protection and controller tuning.",
                        ),
                        (
                            "p",
                            "Practical commissioning must still account for pulse-width modulation switching losses, low-speed "
                            "thermal derating on self-ventilated frames, common-mode shaft currents, and line-side harmonic "
                            "compliance [4, 5]. Future engineering work would extend this analytical baseline with field-oriented "
                            "vector control modeling, harmonic filter sizing, and thermal derating tests on an instrumented "
                            "laboratory dynamometer to measure transient torque ripple and efficiency directly across partial loads [2, 3, 5].",
                        ),
                        ("h", "References"),
                        ("ref", "[1]", "Chapman, S. J., Electric Machinery Fundamentals, 5th ed., McGraw-Hill Education, 2012.", ""),
                        ("ref", "[2]", "Krause, P. C., Wasynczuk, O., Sudhoff, S. D., and Pekarek, S., Analysis of Electric Machinery and Drive Systems, 3rd ed., Wiley-IEEE Press, 2013.", ""),
                        ("ref", "[3]", "Fitzgerald, A. E., Kingsley, C., and Umans, S. D., Electric Machinery, 6th ed., McGraw-Hill, 2003.", ""),
                        ("ref", "[4]", "Bose, B. K., Modern Power Electronics and AC Drives, Prentice Hall PTR, 2002.", ""),
                        ("ref", "[5]", "Mohan, N., Electric Machines and Drives: A First Course, John Wiley and Sons, 2012.", ""),
                    ],
                ),
            ],
            "numericEvidence": [],
        }

    def test_portal_http_preview_and_download_match_exactly_across_all_styles(self):
        from fastapi.testclient import TestClient
        import main as main_app

        plan = self._build_pure_induction_motor_12p_plan()
        with TestClient(main_app.app, base_url="http://localhost:8000") as client:
            created = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"})
            self.assertEqual(created.status_code, 201, created.text)
            draft_id = created.json()["id"]

            put_resp = client.put(
                f"/api/tools/assignments/drafts/{draft_id}",
                json={
                    "contentSource": "ai",
                    "inputMode": "title",
                    "topicInput": plan["title"],
                    "title": plan["title"],
                    "totalPages": 12,
                    "branchCode": "EEE",
                    "academicYear": "2026-2027",
                    "studentName": "K. Sai Kiran",
                    "rollNumber": "234G1A0201",
                    "guideName": "Dr. R. Subba Rao",
                    "guideDesignation": "Associate Professor",
                    "coordinatorName": "Dr. R. Subba Rao",
                    "hodName": "Dr. M. Narendra Kumar",
                    "date": "2026-12-26",
                    "place": "Ananthapuramu",
                    "pdfStyle": "modern",
                },
            )
            self.assertEqual(put_resp.status_code, 200, put_resp.text)

            async def _fake_build_plan(d, progress_cb=None):
                return copy.deepcopy(plan)

            with (
                patch("portal.routes_assignments.build_plan_async", side_effect=_fake_build_plan),
                patch("portal.routes_assignments.get_ai_provider_status", return_value={"configured": False}),
            ):
                render_resp = client.post(
                    f"/api/tools/assignments/drafts/{draft_id}/render-pdf",
                    json={"style": "modern", "action": "generate", "includeAll": True},
                )
            self.assertEqual(render_resp.status_code, 200, render_resp.text)
            body = render_resp.json()
            self.assertTrue(body["ok"])
            self.assertEqual(body["totalPages"], 12)
            for st in STYLES:
                with self.subTest(http_style=st):
                    open_r = client.get(body["variants"][st]["openUrl"])
                    dl_r = client.get(body["variants"][st]["downloadUrl"])
                    self.assertEqual(open_r.status_code, 200)
                    self.assertEqual(dl_r.status_code, 200)
                    self.assertEqual(open_r.content, dl_r.content)
                    self.assertTrue(open_r.content.startswith(b"%PDF"))


def test_architecture_legend_prints_a_readable_relationship():
    assert architecture_legend_label("flow") == "Flow"
    assert architecture_legend_label("relation") == "Relation"
    assert architecture_legend_label("FLOW") == "Flow"


if __name__ == "__main__":
    unittest.main()
