"""General regression tests for Milestone 40 root-cause fixes across unrelated subjects."""

from __future__ import annotations

from portal.claim_checks import claim_issues
from portal.pdf_engine import (
    analysis_chain,
    analysis_validity,
    diagram_semantics,
    research_expansion,
    substance_audit,
)


def test_rank_prefers_central_principle_over_narrow_secondary_mode():
    topic = "Hollow shaft torsion design"
    central = "polar moment of inertia and shear stress in torsion"
    on_central = {
        "title": "Polar Moment of Inertia and Torsion Shear Stress in Hollow Shafts",
        "abstract": "Derives torque transmission and shear stress in circular shafts under pure torsion.",
        "cited": 12,
        "open": True,
        "url": "https://doi.org/10.1000/torsion-core",
        "venue": "Journal of Applied Mechanics",
    }
    secondary = {
        "title": "Thermal Fatigue Cracking of Welded Shaft Couplings",
        "abstract": "Investigates thermal cycling cracks in welded couplings attached to a hollow shaft.",
        "cited": 12,
        "open": True,
        "url": "https://doi.org/10.1000/torsion-side",
        "venue": "Journal of Applied Mechanics",
    }
    assert research_expansion.rank(on_central, topic, central=central) > research_expansion.rank(
        secondary, topic, central=central
    )


def test_diagram_unperformed_check_covers_architecture_and_both_compare_sides():
    analysis = {
        "type": "chain",
        "checks": ["Buckling ratio check"],
        "inputs": [{"symbol": "F", "meaning": "Axial load"}],
        "steps": [{"symbol": "s", "label": "Buckling ratio"}],
    }
    # Architecture node naming an unperformed check
    arch = {
        "nodes": [
            {"id": "load", "label": "Axial Load"},
            {"id": "chk", "label": "Thermal Creep Check"},
            {"id": "out", "label": "Column Section"},
        ],
        "edges": [{"from": "load", "to": "chk", "type": "data"}, {"from": "chk", "to": "out", "type": "data"}],
    }
    msg = diagram_semantics.unperformed_check("architecture", arch, analysis)
    assert "Thermal Creep Check" in msg

    # Generic check label remains ignored (preserving cb6b4d6)
    generic_arch = {
        "nodes": [
            {"id": "load", "label": "Axial Load"},
            {"id": "chk", "label": "Design Check"},
            {"id": "out", "label": "Column Section"},
        ],
        "edges": [{"from": "load", "to": "chk", "type": "data"}, {"from": "chk", "to": "out", "type": "data"}],
    }
    assert diagram_semantics.unperformed_check("architecture", generic_arch, analysis) == ""

    # Compare diagram left side (even without "this study" heading) naming unperformed check
    comp = {
        "leftTitle": "Standard Method",
        "rightTitle": "Simplified Baseline",
        "leftPoints": ["Fatigue life check"],
        "rightPoints": ["Static load only"],
    }
    assert "Fatigue life check" in diagram_semantics.unperformed_check("compare", comp, analysis)


def test_contradicted_compare_points_flags_fixed_vs_effective_property():
    comp = {
        "leftTitle": "Elastomeric Isolator",
        "rightTitle": "Fixed Support",
        "leftPoints": ["Fixed horizontal stiffness"],
        "rightPoints": ["Rigid base"],
    }
    prose = "The model computes an effective horizontal stiffness that varies with displacement amplitude."
    hits = diagram_semantics.contradicted_compare_points(comp, prose)
    assert len(hits) == 1
    assert "fixed stiffness" in hits[0].lower()


def test_coupled_sensitivity_inputs_and_tautological_check():
    coupled_result = {
        "type": "chain",
        "inputs": [
            {"symbol": "q", "meaning": "Volumetric flow rate"},
            {"symbol": "dp", "meaning": "Friction pressure drop"},
            {"symbol": "L", "meaning": "Pipe length"},
        ],
        "steps": [
            {"symbol": "P", "label": "Pumping power", "expression": "q * dp"},
        ],
        "checks": ["P = q * dp"],
    }
    assert analysis_validity.coupled_sensitivity_inputs(coupled_result) == ["dp", "q"]
    taut = analysis_validity.tautological_check(coupled_result)
    assert "restates the defining equation" in taut
    assert "restates the defining equation" in analysis_validity.issue(coupled_result)


def test_with_sensitivity_excludes_physically_coupled_pairs():
    spec = {
        "type": "chain",
        "assumptions": "Illustrative sinusoidal steady-state electrical load.",
        "inputs": {
            "I": {"value": 2.0, "unit": "A", "meaning": "Current amplitude"},
            "Ploss": {"value": 10.0, "unit": "W", "meaning": "Power loss per cycle"},
            "R": {"value": 5.0, "unit": "ohm", "meaning": "Series resistance"},
        },
        "steps": [
            {"symbol": "ratio", "label": "Loss ratio", "expression": "Ploss / (I * R)", "unit": "A"},
        ],
        "sensitivity": {"output": "ratio", "inputs": ["I", "Ploss", "R"]},
    }
    out = analysis_chain.with_sensitivity(spec)
    assert out.get("sensitivity", {}).get("inputs") == ["R"]


def test_unperformed_bound_check_catches_uncomputed_baseline_comparison():
    result = {
        "type": "chain",
        "inputs": [{"symbol": "m", "meaning": "Mass"}],
        "steps": [{"symbol": "a", "label": "Peak acceleration", "expression": "10 / m"}],
        "checks": ["m > 0"],
    }
    sentence = "This analysis reduces peak acceleration compared with a fixed-base reference structure."
    err = analysis_chain.unperformed_bound_check(sentence, result)
    assert err is not None
    assert "baseline comparison" in err

    # General literature citation should NOT trigger
    cited = "This analysis reduces peak acceleration compared with a fixed-base reference [1]."
    assert analysis_chain.unperformed_bound_check(cited, result) is None


def test_substance_audit_general_repetition_contrast_meta_filler_rb_and_era():
    plan = {
        "title": "Acoustic Attenuation in Porous Ceramic Panels",
        "body": [
            (
                "Analysis",
                "",
                [
                    ("h", "Results"),
                    (
                        "p",
                        "Porous ceramic absorption panels attenuate mid-band acoustic reflections across rectangular studio "
                        "chambers using layered mineral wool backing. "
                        "Porous ceramic absorption panels attenuate mid-band acoustic reflections across rectangular studio "
                        "chambers using layered mineral wool backing. "
                        "Conversely, quarterly tax receipts in coastal municipalities increased sharply.",
                    ),
                    ("p", "Because only the abstracts were available, internal calibration procedures were not examined."),
                    ("h", "Benefits"),
                    (
                        "p",
                        "Porous ceramic absorption panels attenuate mid-band acoustic reflections across rectangular studio "
                        "chambers using layered mineral wool backing.",
                    ),
                    ("h", "Literary Discussion"),
                    ("p", "Only abstracts were available, so close textual interpretation remains restricted."),
                    ("h", "Historical Context"),
                    ("p", "During the 1960s, agricultural productivity expanded rapidly across rural districts [1]."),
                ],
            )
        ],
    }
    contract = {
        "researchLedger": [
            {
                "citation": 1,
                "type": "official statistics",
                "authors": ["World Bank"],
                "passage": "In 2001, cereal yield in India was 2400 kg per hectare. In 2020, it was 3200 kg per hectare.",
            }
        ]
    }
    found = substance_audit.audit(plan, contract)
    depth_msgs = " ".join(m for _, m in found.get("technical_depth", []))
    ref_msgs = " ".join(m for _, m in found.get("research_and_references", []))
    assert "restate points" in depth_msgs
    assert "contrast transition" in depth_msgs
    assert "Abstract-availability meta-commentary" in depth_msgs
    assert "Benefits shares" in depth_msgs
    assert "series starts 2001" in ref_msgs


def test_ppt_claim_checks_catch_between_percent_range_and_overstatements():
    hits = claim_issues("Economic models expect learning rates between 10% and 15% per doubling.", evidence="")
    assert any(h["category"] == "unsupported numeric range" for h in hits)

    over = claim_issues("Tidal energy is a stabilizing cornerstone with unmatched predictability.", evidence="")
    assert any(h["category"] == "unsupported absolute claim" for h in over)

    supported = claim_issues(
        "Observed learning rates lay between 10% and 15% in the supplied study.",
        evidence="The study reported learning rates of 10% to 15%.",
    )
    assert supported == []
