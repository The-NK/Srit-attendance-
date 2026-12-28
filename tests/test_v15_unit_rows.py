"""The units table must agree with the verified calculation for the same quantities."""

import unittest

from portal.pdf_engine import analysis_chain

BEAM = {
    "type": "chain",
    "assumptions": "Simply supported, homogeneous and linear elastic.",
    "inputs": {
        "F": {"value": 50, "unit": "N", "meaning": "applied force"},
        "L": {"value": 4, "unit": "m", "meaning": "beam span"},
        "y": {"value": 0.15, "unit": "m", "meaning": "distance to extreme fiber"},
        "I": {"value": 0.002, "unit": "m^4", "meaning": "moment of inertia"},
    },
    "steps": [
        {"symbol": "M", "label": "Bending moment", "expression": "F * L / 4", "unit": "N*m"},
        {"symbol": "sigma", "label": "Flexural stress", "expression": "M * y / I", "unit": "Pa"},
    ],
}


class UnitRowTests(unittest.TestCase):
    def aligned(self, rows):
        plan = {"units": [list(row) for row in rows]}
        analysis_chain.align_unit_rows(plan, analysis_chain.solve(BEAM))
        return {row[0]: row[1] for row in plan["units"]}

    def test_rescaled_units_follow_the_calculation(self):
        units = self.aligned([
            ["σ", "MPa", "Flexural stress"], ["M", "kN·m", "Bending moment"], ["F", "kN", "Applied force"],
            ["y", "m", "Distance to fiber"], ["I", "m⁴", "Moment of inertia"], ["E", "GPa", "Elastic modulus"],
        ])
        self.assertEqual(units, {"σ": "Pa", "M": "N·m", "F": "N", "y": "m", "I": "m⁴", "E": "GPa"})

    def test_dimensionless_entries_for_dimensioned_quantities_are_corrected(self):
        units = self.aligned([
            ["F", "dimensionless", "Applied force"], ["L", "1", "Beam span"], ["sigma", "dimensionless", "Stress"],
        ])
        self.assertEqual(units, {"F": "N", "L": "m", "σ": "Pa"})

    def test_a_different_quantity_with_the_same_symbol_is_kept(self):
        self.assertEqual(self.aligned([["M", "kg", "Mass of the member"]]), {"M": "kg"})

    def test_resumed_saved_plans_are_aligned(self):
        import asyncio
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from portal.pdf_engine import checkpoints

        saved = {"units": [["sigma", "dimensionless", "Flexural stress"]],
                 "academicPlan": {"analysis": analysis_chain.solve(BEAM)}}
        with tempfile.TemporaryDirectory() as tmp:
            with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
                with checkpoints.scope("test-unit-rows", {"topic": "beam"}):
                    checkpoints.current.get().put("validated_plan", saved)

                    async def rebuild():
                        raise AssertionError("the saved plan should be resumed")

                    first = asyncio.run(checkpoints.stage("validated_plan", rebuild))
                    analysis_chain.align_unit_rows(first, first["academicPlan"]["analysis"])
                    # Each resume reads a fresh copy, so alignment must be applied to the plan being rendered.
                    second = asyncio.run(checkpoints.stage("validated_plan", rebuild))
        self.assertEqual(first["units"], [["σ", "Pa", "Flexural stress"]])
        self.assertEqual(second["units"], [["sigma", "dimensionless", "Flexural stress"]])
        route = (Path(__file__).resolve().parents[1] / "portal" / "routes_assignments.py").read_text(encoding="utf-8")
        stage = route.index('plan = await checkpoints.stage("validated_plan"')
        self.assertIn('align_unit_rows(plan, (plan.get("academicPlan") or {}).get("analysis"))', route[stage:stage + 800])

    def test_unparsed_units_are_kept(self):
        self.assertEqual(self.aligned([["F", "kilo-newton force", "Applied force"]])["F"], "kilo-newton force")


if __name__ == "__main__":
    unittest.main()
