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


def test_uncited_reference_avoids_objective_and_computed_own_case_sections():
    import copy
    from portal.pdf_engine import evidence, independent_review as review

    sources = {
        "1": {
            "citation": 1,
            "title": "Primary Source",
            "url": "https://doi.org/10.1000/one",
            "passage": "Urban intersections suffer recurring queue spillback during peak hours.",
            "metadataStatus": "verified",
        },
        "2": {
            "citation": 2,
            "title": "Second Source",
            "url": "https://doi.org/10.1000/two",
            "passage": "Fixed-time signal plans require balanced green splits to limit delay.",
            "metadataStatus": "verified",
        },
    }
    plan = {
        "title": "Signal Timing Study",
        "abstract": [("p", "Abstract overview of intersection timing [1].")],
        "body": [
            (
                "Introduction",
                "",
                [
                    ("h", "1. Background"),
                    ("p", "Urban intersections experience peak queue spillback across arterials [1]."),
                    ("h", "2. Objective"),
                    ("p", "This report aims to compute balanced fixed-time splits for a two-phase junction."),
                    ("h", "3. Results"),
                    ("p", "Computed splits allocate effective green time proportionally to demand."),
                ],
            )
        ],
        "academicPlan": {"disciplines": ["engineering"], "sections": []},
        "evidenceContract": evidence.seal({"academicVersion": 15, "researchLedger": list(sources.values())}),
    }
    d = {"kind": "caseStudy", "input": "Signal Timing Study", "notes": ""}
    inv = review.sections(plan, "caseStudy")
    analysis = {"type": "chain", "steps": [{"symbol": "C", "label": "Cycle length", "value": 60.0, "unit": "s"}]}
    found = review._method_and_reference_findings(plan, d, inv, sources, analysis, set())
    uncited = [f for f in found if f["category"] == "uncited reference"]
    assert len(uncited) == 1
    assert uncited[0]["section"] == "1. Background"

    # Fallback: when only an Objective section exists, it must still catch the uncited reference.
    only_obj = copy.deepcopy(plan)
    only_obj["body"] = [
        ("Objectives", "", [("h", "1. Objective"), ("p", "Balanced fixed-time splits minimize delay [1].")])
    ]
    inv_obj = review.sections(only_obj, "caseStudy")
    found_obj = review._method_and_reference_findings(only_obj, d, inv_obj, sources, analysis, set())
    uncited_obj = [f for f in found_obj if f["category"] == "uncited reference"]
    assert len(uncited_obj) == 1
    assert uncited_obj[0]["section"] == "1. Objective"


def test_aim_section_duty_suppressed_only_when_must_cite_present():
    import asyncio
    from portal.pdf_engine import entailment, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON, engine
    from tests.test_v15_paragraph_repair import D, plan_for, sources

    text = "This report aims to compare planting outcomes on sheltered and exposed shores."
    plan = plan_for(text, heading="Objectives", **ON)
    inv = review.sections(plan, "caseStudy")
    section = next(s for s in inv.values() if "1.1" in s["blocks"])

    seen_with_cite = []
    f_cite = review._finding(
        section, "1.1", "uncited reference", "major",
        "Reference [1] is listed but never cited. Add one sentence stating a finding from [1].", text,
    )
    call_cite = engine(lambda row: seen_with_cite.append(dict(row)) or text)
    with entailment.scope(ON):
        asyncio.run(pr.rewrite(plan, D, call_cite, {"1.1": [f_cite]}, sources(), None, set(), [], inv))
    assert "sectionDuty" not in seen_with_cite[0]

    seen_no_cite = []
    f_role = review._finding(section, "1.1", "incoherent paragraph", "major", "No aim is stated.", text)
    call_role = engine(lambda row: seen_no_cite.append(dict(row)) or text)
    with entailment.scope(ON):
        asyncio.run(pr.rewrite(plan, D, call_role, {"1.1": [f_role]}, sources(), None, set(), [], inv))
    assert "aims" in seen_no_cite[0]["sectionDuty"]


def test_final_attempt_repetition_routes_to_rewrite_not_settled():
    import asyncio
    from portal.pdf_engine import independent_review as review, paragraph_repair as pr
    from tests.test_v15_grounded_repair import job
    from tests.test_v15_meaning_recovery import ON, engine
    from tests.test_v15_paragraph_repair import D, REWORDED, plan_for

    repeated = (
        f"{REWORDED} "
        "Reopening blocked tidal creeks restores natural recruitment of propagules without nursery planting."
    )
    improved = (
        f"{REWORDED} "
        "Village cooperatives gain reliable coastal buffers when grazing livestock are kept away from young plantations."
    )
    plan = plan_for(repeated, heading="7.2 Benefits", **ON)
    strategies = []

    def rw(row):
        strategies.append(row.get("strategy"))
        return improved

    first_round = True

    def defects(payload):
        nonlocal first_round
        if first_round:
            first_round = False
            return [{
                "block": "1.1",
                "kind": "repetition",
                "evidence": "Reopening blocked tidal creeks restores natural recruitment of propagules without nursery planting.",
                "reason": "This block repeats the argument from an earlier paragraph without adding new information.",
            }]
        return []

    with job():
        out_plan, result = asyncio.run(review.enforce(
            plan, D, engine(rw, defects=defects), grounded=True, max_repairs=1,
        ))
    assert result["status"] == "passed"
    assert "renew" in strategies
    assert out_plan["body"][0][2][1][1] == improved


def test_fidelity_and_rewrite_prompts_allow_hedged_source_wording():
    from portal.pdf_engine import paragraph_repair as pr

    assert "unhedged sentence guarantees an outcome" in pr.FIDELITY_PROMPT
    assert 'without "can", "may" or attribution' in pr.FIDELITY_PROMPT
    assert "Judge ONLY the repaired Paragraph" in pr.FIDELITY_PROMPT
    assert "report it cautiously as capability" in pr.REWRITE_PROMPT
    assert "Do not re-list numerical results already stated" in pr.MEANING_REWRITE_PROMPT
    assert "Brief prose that frames, connects, or interprets calculations, equations, or tables in fixedBlocks" in pr.SUBSTANCE_PROMPT


def test_unfaithful_ignores_source_only_excerpt_but_keeps_paragraph_defect():
    import asyncio
    from portal.pdf_engine import paragraph_repair as pr

    sources = {
        "1": {
            "passage": "Installing reliable hardware can guarantee a brisk and effective throughput in tests.",
            "metadataStatus": "verified",
        }
    }
    texts = {"1.1": "Engineers can evaluate hardware throughput using standardized field trials [1]."}
    requests = {"1.1": {"section": "Challenges", "problems": ["Uncited reference [1]."]}}

    async def source_only_call(prompt, payload):
        return {
            "results": [{
                "id": "1.1",
                "correct": False,
                "evidence": "guarantee a brisk and effective throughput",
                "reason": "Source guarantees an outcome.",
            }]
        }

    assert asyncio.run(pr._unfaithful(source_only_call, texts, requests, sources, "Hardware")) == {}

    async def paragraph_defect_call(prompt, payload):
        return {
            "results": [{
                "id": "1.1",
                "correct": False,
                "evidence": "standardized field trials",
                "reason": "Unsupported mention of field trials.",
            }]
        }

    out = asyncio.run(pr._unfaithful(paragraph_defect_call, texts, requests, sources, "Hardware"))
    assert "1.1" in out

    async def empty_evidence_call(prompt, payload):
        return {
            "results": [{
                "id": "1.1",
                "correct": False,
                "evidence": "",
                "reason": "The cited meaning is reversed.",
            }]
        }

    out_empty = asyncio.run(pr._unfaithful(empty_evidence_call, texts, requests, sources, "Hardware"))
    assert "1.1" in out_empty


def test_benefits_subsection_under_results_chapter_keeps_source_material():
    import asyncio
    from portal.pdf_engine import entailment, evidence, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON, engine

    src_list = [{
        "citation": 1,
        "title": "Signal Study",
        "authors": ["Smith"],
        "year": 2020,
        "url": "https://doi.org/10.1234/sig1",
        "passage": "Balanced fixed-time timing improves corridor reliability during predictable peak hours.",
        "metadataStatus": "verified",
        "evidenceScope": "abstract only",
    }]
    sources = {"1": dict(src_list[0])}
    plan = {
        "title": "Intersection Timing",
        "abstract": [],
        "academicPlan": {"disciplines": ["engineering"], "sections": []},
        "body": [[
            "7. Results & Benefits",
            "",
            [
                ("h", "7.1 Results"),
                ("p", "Computed cycle length is 44.4 s with proportional splits."),
                ("h", "7.2 Benefits"),
                ("p", "Proportional phase allocation improves corridor reliability during peak hours [1]."),
            ],
        ]],
        "evidenceContract": evidence.seal({
            "academicVersion": 15,
            "coherence": pr.VERSION,
            "researchLedger": src_list,
            **ON,
        }),
    }
    d = {"kind": "caseStudy", "input": "Intersection Timing", "notes": ""}
    analysis = {
        "type": "chain",
        "paragraphs": ["Illustrative assumptions."],
        "table": {"rows": [["C", "44.4 s"]]},
        "steps": [{"symbol": "C", "label": "Cycle length", "value": 44.4, "unit": "s"}],
    }
    inv = review.sections(plan, "caseStudy")
    sec_res = next(s for s in inv.values() if "1.1" in s["blocks"])
    sec_ben = next(s for s in inv.values() if "1.3" in s["blocks"])
    f_res = review._finding(sec_res, "1.1", "repetition", "major", "Repeats earlier numbers.", "")
    f_ben = review._finding(sec_ben, "1.3", "repetition", "major", "Repeats earlier argument.", "")
    seen = {}

    def rw(row):
        seen[row["section"]] = list(row["sourceMaterial"])
        return row["paragraph"]

    with entailment.scope(ON):
        asyncio.run(pr.rewrite(
            plan, d, engine(rw), {"1.1": [f_res], "1.3": [f_ben]}, sources, analysis, set(), [], inv,
        ))
    assert seen["7.1 Results"] == []
    assert seen["7.2 Benefits"]


def test_grounded_search_429_reaches_fourth_model():
    import asyncio
    from portal.gemini_router import MODELS, Router
    from tests.test_router_capacity import daily, scripted

    router = Router()
    post, calls = scripted({MODELS[0]: daily, MODELS[1]: daily, MODELS[2]: daily})
    body = {"tools": [{"google_search": {}}], "contents": []}
    resp, _gw, model, _key = asyncio.run(
        router.run(["synthetic-one"], [("studio", "https://example.invalid")], body, post, lambda _m, b: b)
    )
    assert resp.status_code == 200
    assert model == MODELS[3]
    assert [m for m, _ in calls][:4] == list(MODELS[:4])


def test_in_scope_offrole_allows_combined_advantages_and_limitations_heading():
    from portal.pdf_engine import paragraph_repair as pr

    assert pr._in_scope("offRole: fails to state advantage", "4.4 Advantages and limitations", {}) is False
    assert pr._in_scope("offRole: no advantage", "Advantages", {}) is True
    assert pr._in_scope("offRole: no limit", "Limitations", {}) is True
    assert pr._in_scope("offRole: no aim", "4. Objective", {}) is True


def test_broader_scholarly_sources_queries_and_ranks_possessive_work_subject(monkeypatch):
    import asyncio
    import httpx
    from portal.pdf_engine import research

    crossref_queries = []
    real_async_client = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        if "api.openalex.org" in str(request.url):
            return httpx.Response(429, json={"error": "rate_limited"})
        if "api.crossref.org" in str(request.url):
            q = request.url.params.get("query.bibliographic", "")
            crossref_queries.append(q)
            return httpx.Response(
                200,
                json={
                    "message": {
                        "items": [
                            {
                                "title": ["Irony and Voice in Clinical Narratives"],
                                "DOI": "10.1000/unrelated-1",
                                "abstract": "Examines irony and voice in clinical narratives from outpatient settings with longitudinal interviews.",
                            },
                            {
                                "title": ["Provincial Social Structure in Jane Austen's Emma"],
                                "DOI": "10.1000/austen-emma-1",
                                "abstract": "Analyzes provincial social hierarchy, marriage politics, and community gossip across Jane Austen's novel Emma.",
                            },
                        ]
                    }
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda *args, **kwargs: real_async_client(*args, transport=httpx.MockTransport(handler), **kwargs),
    )
    results = asyncio.run(research.broader_scholarly_sources("Irony and Provincial Life in Jane Austen's Emma"))
    assert any("austen emma" in q for q in crossref_queries)
    titles = [t for t, _, _ in results]
    assert "Provincial Social Structure in Jane Austen's Emma" in titles
    assert titles[0] == "Provincial Social Structure in Jane Austen's Emma"




