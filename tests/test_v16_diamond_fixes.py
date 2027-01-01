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
    assert "interprets calculations, equations, sensitivity results, or tables in fixedBlocks" in pr.SUBSTANCE_PROMPT
    assert "develop points previewed in the abstract" in pr.SUBSTANCE_PROMPT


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


def test_method_prompt_checks_double_counted_safety_factors():
    from portal.pdf_engine import analysis_validity

    prompt = analysis_validity.METHOD_PROMPT
    assert "partial safety factor" in prompt
    assert "applied twice" in prompt
    assert "numerical constant already embeds" in prompt


def test_display_notation_converts_ascii_inequalities_safely():
    from portal.pdf_engine.display_consistency import display_notation, normalize_generated_display

    assert display_notation("k <= 0.167 and ratio >= 1.00") == "k ≤ 0.167 and ratio ≥ 1.00"
    assert display_notation("A <=> B and C => D") == "A <=> B and C => D"
    url = "https://example.org/search?a<=1&b>=2"
    assert display_notation(url) == url

    plan = {
        "abstract": [("p", "Check x <= 10 and y >= 2.")],
        "body": [[
            "1. Analysis",
            "",
            [
                ("table", [["Limit"], ["x <= 5"], ["y >= 1"]], [100], "Table"),
                ("code", "if x <= 5 and y >= 1:\n    pass", "python"),
                ("eq", "eta >= 0.85"),
            ],
        ]],
    }
    normalize_generated_display(plan, "")
    assert plan["abstract"][0][1] == "Check x ≤ 10 and y ≥ 2."
    assert plan["body"][0][2][0][1][1][0] == "x ≤ 5"
    assert plan["body"][0][2][0][1][2][0] == "y ≥ 1"
    assert plan["body"][0][2][1][1] == "if x <= 5 and y >= 1:\n    pass"
    assert plan["body"][0][2][2][1] == "eta ≥ 0.85"


def test_optional_equation_guard_skips_non_equation_sections_and_duplicates():
    from portal.pdf_engine.planner import _equation_norm_key, _should_emit_optional_equation

    seen = {_equation_norm_key("Q = A × v")}
    assert _should_emit_optional_equation("Sustainable development goals addressed", "P = ρ g h", seen) is False
    assert _should_emit_optional_equation("Advantages and limitations", "P = ρ g h", seen) is False
    assert _should_emit_optional_equation("Need for the study", "P = ρ g h", seen) is False
    assert _should_emit_optional_equation("1.4 Applications", "P = ρ g h", seen) is False
    assert _should_emit_optional_equation("Governing hydraulic equation", "Q = A v", seen) is False
    assert _should_emit_optional_equation("Governing hydraulic equation", "P = ρ g h", seen) is True
    assert _should_emit_optional_equation("Energy head derivation", "P = ρ × g × h", seen) is False


def test_substance_repetition_ignores_abstract_and_conclusion_only_refs():
    from portal.pdf_engine.independent_review import _SUMMARY_SECTION
    from portal.pdf_engine.paragraph_repair import _only_cites_abstract_or_summary

    owner = {
        "0.3": {"section": "Abstract", "chapter": "Abstract"},
        "3.6": {"section": "3.5 Constraint Checks", "chapter": "Chapter 3"},
        "10.2": {"section": "Conclusion", "chapter": "Conclusion"},
    }
    assert _only_cites_abstract_or_summary(
        "Repeats information already presented in the abstract in block 0.3.", owner, _SUMMARY_SECTION
    ) is True
    assert _only_cites_abstract_or_summary(
        "Restates limitation later repeated in the conclusion (block 10.2).", owner, _SUMMARY_SECTION
    ) is True
    assert _only_cites_abstract_or_summary(
        "Repeats argument previously stated in blocks 0.3 and 3.6.", owner, _SUMMARY_SECTION
    ) is False
    assert _only_cites_abstract_or_summary(
        "Already stated in the abstract.", owner, _SUMMARY_SECTION
    ) is True
    assert _only_cites_abstract_or_summary(
        "Already stated in section 2.", owner, _SUMMARY_SECTION
    ) is False


def test_renew_does_not_recycle_exhausted_source_material():
    import asyncio
    from portal.pdf_engine import entailment, evidence, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON, engine

    passage = "Modular steel joints reduce erection time during multi-story assembly."
    src_list = [{
        "citation": 1,
        "title": "Steel Joint Study",
        "authors": ["Patel"],
        "year": 2022,
        "url": "https://doi.org/10.1234/steel1",
        "passage": passage,
        "metadataStatus": "verified",
        "evidenceScope": "abstract only",
    }]
    sources = {"1": dict(src_list[0])}
    body_other = "Modular steel joints reduce erection time during multi-story assembly [1]."
    body_target = "Prefabricated connections shorten site schedules during assembly [1]."
    plan = {
        "title": "Modular Steel Framing",
        "abstract": [],
        "academicPlan": {"disciplines": ["engineering"], "sections": []},
        "body": [[
            "1. Structural framing",
            "",
            [
                ("h", "1.1 Overview"),
                ("p", body_other),
                ("h", "1.2 Scheduling"),
                ("p", body_target),
            ],
        ]],
        "evidenceContract": evidence.seal({
            "academicVersion": 15,
            "coherence": pr.VERSION,
            "researchLedger": src_list,
            **ON,
        }),
    }
    d = {"kind": "caseStudy", "input": "Modular Steel Framing", "notes": ""}
    inv = review.sections(plan, "caseStudy")
    sec_target = next(s for s in inv.values() if "1.3" in s["blocks"])
    finding = review._finding(sec_target, "1.3", "repetition", "major", "Repeats block 1.1.", body_target)
    seen = []

    def rw(row):
        seen.append(dict(row))
        return row["paragraph"]

    with entailment.scope(ON) as state:
        state[entailment._source_id(sources["1"])] = {
            entailment._key(body_other): {"ok": True, "quote": passage}
        }
        asyncio.run(pr.rewrite(plan, d, engine(rw), {"1.3": [finding]}, sources, None, set(), [], inv))
    assert seen[0]["strategy"] == "renew"
    assert seen[0]["sourceMaterial"] == []

    # Sole-citation case: when no other block cites [1], [1]'s material is preserved so it stays cited.
    sole_plan = {
        **plan,
        "body": [[
            "1. Structural framing",
            "",
            [
                ("h", "1.1 Overview"),
                ("p", "Modular steel joints reduce erection time during multi-story assembly."),
                ("h", "1.2 Scheduling"),
                ("p", body_target),
            ],
        ]],
    }
    sole_inv = review.sections(sole_plan, "caseStudy")
    sole_sec = next(s for s in sole_inv.values() if "1.3" in s["blocks"])
    sole_finding = review._finding(sole_sec, "1.3", "repetition", "major", "Repeats block 1.1.", body_target)
    sole_seen = []

    def rw_sole(row):
        sole_seen.append(dict(row))
        return row["paragraph"]

    with entailment.scope(ON):
        asyncio.run(pr.rewrite(sole_plan, d, engine(rw_sole), {"1.3": [sole_finding]}, sources, None, set(), [], sole_inv))
    assert sole_seen[0]["strategy"] == "renew"
    assert [m["citation"] for m in sole_seen[0]["sourceMaterial"]] == ["[1]"]


def test_fit_defers_page_balance_until_actual_sparse_layout():
    import asyncio
    from portal.pdf_engine import independent_review as review
    from tests.test_v15_grounded_repair import job
    from tests.test_v15_meaning_recovery import ON, engine
    from tests.test_v15_paragraph_repair import D, REWORDED, plan_for

    verbose = (
        f"{REWORDED} "
        "Reopening blocked tidal creeks restores natural recruitment of propagules without nursery planting. "
        "Additional repetitive context repeats that blocked tidal creeks impede propagule movement across the shoreline."
    )
    tightened = f"{REWORDED}"
    filler = "Coordinated drainage checks help sustain young plantings through seasonal tidal cycles."

    # Case 1: rerender succeeds after tightening -> BALANCE_PROMPT must NOT be called.
    events_ok = []

    def rw_ok(row):
        return tightened

    def wrap_ok(base):
        async def call(prompt, payload):
            if "SOURCE-GROUNDED PAGE BALANCE" in prompt:
                events_ok.append("balance")
                return {"additions": {"1.1": filler}}
            return await base(prompt, payload)
        return call

    async def render_ok(candidate):
        events_ok.append("render")
        return candidate

    first_defect_ok = True

    def defects_ok(payload):
        nonlocal first_defect_ok
        if first_defect_ok:
            first_defect_ok = False
            return [{
                "block": "1.1",
                "kind": "repetition",
                "evidence": "Additional repetitive context repeats that blocked tidal creeks impede propagule movement across the shoreline.",
                "reason": "Repeats the earlier tidal creek statement in the same paragraph.",
            }]
        return []

    with job():
        _, res_ok = asyncio.run(review.enforce(
            plan_for(verbose, heading="2.1 Background", **ON),
            D,
            wrap_ok(engine(rw_ok, defects=defects_ok)),
            rerender=render_ok,
            grounded=True,
            max_repairs=1,
        ))
    assert res_ok["status"] == "passed"
    assert "balance" not in events_ok
    assert "render" in events_ok

    # Case 2: rerender raises SparseLayout -> BALANCE_PROMPT IS called to restore fill.
    events_sparse = []

    def wrap_sparse(base):
        async def call(prompt, payload):
            if "SOURCE-GROUNDED PAGE BALANCE" in prompt:
                events_sparse.append("balance")
                return {"additions": {"1.1": filler}}
            return await base(prompt, payload)
        return call

    async def render_sparse(candidate):
        events_sparse.append("render")
        if filler not in candidate["body"][0][2][1][1]:
            raise review.SparseLayout("Page 2: sparse body", {2: (0.7, 0.75)})
        return candidate

    first_defect_sparse = True

    def defects_sparse(payload):
        nonlocal first_defect_sparse
        if first_defect_sparse:
            first_defect_sparse = False
            return [{
                "block": "1.1",
                "kind": "repetition",
                "evidence": "Additional repetitive context repeats that blocked tidal creeks impede propagule movement across the shoreline.",
                "reason": "Repeats the earlier tidal creek statement in the same paragraph.",
            }]
        return []

    with job():
        out_sparse, res_sparse = asyncio.run(review.enforce(
            plan_for(verbose, heading="2.1 Background", **ON),
            D,
            wrap_sparse(engine(rw_ok, defects=defects_sparse)),
            rerender=render_sparse,
            grounded=True,
            max_repairs=1,
        ))
    assert res_sparse["status"] == "passed"
    assert "balance" in events_sparse
    assert filler in out_sparse["body"][0][2][1][1]


def test_long_technical_mini_project_gets_five_source_budget():
    from portal.pdf_engine import research_expansion as rx

    long_mini = rx.budget(dict(kind="mini", pages=18), ["quantitative"])
    short_mini = rx.budget(dict(kind="mini", pages=13), ["quantitative"])
    case = rx.budget(dict(kind="caseStudy", pages=8), ["quantitative"])
    assert long_mini["sources"] == 5
    assert short_mini["sources"] == 4
    assert case["sources"] == 3
    assert long_mini["words"] > case["words"] > short_mini["words"]


def test_overflow_repair_accepts_comma_normalized_numbers(monkeypatch):
    import asyncio
    from portal.pdf_engine import planner

    original_text = (
        "This case study evaluates 1,000,000 URLs across a distributed crawler queue "
        "to measure indexing overhead and deduplication behavior in detail [3]."
    )
    shortened_same = (
        "This study evaluates 1000000 URLs to test deduplication overhead [3]."
    )
    shortened_wrong_num = (
        "This study evaluates 900000 URLs to test deduplication overhead [3]."
    )

    async def fake_same(prompt, payload):
        assert "do not exceed" in prompt
        return {"paragraphs": [shortened_same]}

    async def fake_wrong(prompt, payload):
        return {"paragraphs": [shortened_wrong_num]}

    # kind="caseStudy" maps page 3 -> body[1] (idx = num - 2).
    plan_a = {
        "body": [(2, "Overview", [("p", "Lead text.")]), (3, "Intro", [("p", original_text)])],
        "title": "Bloom Filters",
    }
    monkeypatch.setattr(planner, "_cached_call", fake_same)
    repaired_a = asyncio.run(
        planner.repair_length_async(
            "caseStudy",
            plan_a,
            "Content on page 3 is too long. Shorten it and regenerate.",
            allow_sentence_fallback=False,
            allow_ai=True,
            prose_ratio=0.8,
        )
    )
    assert repaired_a is True
    assert plan_a["body"][1][2][0][1] == shortened_same

    # Actual value altered 1,000,000 -> 900000 -> rejected
    plan_b = {
        "body": [(2, "Overview", [("p", "Lead text.")]), (3, "Intro", [("p", original_text)])],
        "title": "Bloom Filters",
    }
    monkeypatch.setattr(planner, "_cached_call", fake_wrong)
    repaired_b = asyncio.run(
        planner.repair_length_async(
            "caseStudy",
            plan_b,
            "Content on page 3 is too long. Shorten it and regenerate.",
            allow_sentence_fallback=False,
            allow_ai=True,
            prose_ratio=0.8,
        )
    )
    assert repaired_b is False
    assert plan_b["body"][1][2][0][1] == original_text


def test_performance_claim_issues_accepts_cited_verified_ledger_quantity():
    from portal.pdf_engine import evidence
    from portal.pdf_engine.semantic_v9 import performance_claim_issues

    url = "https://doi.org/10.1145/example.vacuum"
    contract = evidence.seal({
        "researchLedger": [
            {
                "citation": 1,
                "url": url,
                "metadataStatus": "verified",
                "periodMismatch": False,
                "passage": "Vacuum filters achieve 15% less space and higher throughput than Bloom filters.",
            }
        ]
    })

    def _plan(sentence):
        return {
            "abstract": [],
            "body": [("2. Analysis", "", [("p", sentence)])],
            "refs": [f"[1] Vacuum Filters. {url}"],
            "numericEvidence": [],
            "evidenceContract": contract,
        }

    # Cited verified quantity passes even when numericEvidence was stripped by provenance.py.
    assert performance_claim_issues(_plan("Vacuum filters use 15% less space with higher throughput [1].")) == []
    # Uncited sentence is still rejected.
    assert performance_claim_issues(_plan("Vacuum filters use 15% less space with higher throughput.")) != []
    # First-person measured claim is still rejected.
    assert performance_claim_issues(_plan("We measured 15% lower latency in our throughput test [1].")) != []
    # Quantity absent from verified passage is still rejected.
    assert performance_claim_issues(_plan("Vacuum filters use 42% less space with higher throughput [1].")) != []


def test_fresh_material_excludes_restated_statements_during_renewal():
    from portal.pdf_engine import paragraph_repair as pr

    repeated_1 = "Pope Sixtus IV sponsored the 1476 Missale Romanum to advance Franciscan reform and prestige."
    repeated_2 = "Pope Sixtus IV sponsored the missal for Franciscan reform and prestige in Rome."
    distinct = "Venetian workshops exported printed law treatises to university towns across Germany."
    said = ["Pope Sixtus IV sponsored the 1476 Missale Romanum to advance Franciscan reform and prestige."]

    pool_with_distinct = [
        {"citation": "[1]", "statement": repeated_1},
        {"citation": "[2]", "statement": distinct},
    ]
    out_distinct = pr.fresh_material("Objectives", repeated_2, pool_with_distinct, set(), set(), must=("1",), said=said)
    # Distinct unused statement comes back; restated [1] is retained only if [1] is required by must and uncovered.
    assert [m["statement"] for m in out_distinct][0] == distinct
    assert any(m["citation"] == "[1]" for m in out_distinct)

    # Without must, restated [1] is completely excluded when a distinct candidate exists.
    out_no_must = pr.fresh_material("Objectives", repeated_2, pool_with_distinct, set(), set(), must=(), said=said)
    assert [m["statement"] for m in out_no_must] == [distinct]

    # When only restated statements exist and must is empty, return empty so renewal reasons fresh.
    pool_only_repeat = [{"citation": "[1]", "statement": repeated_1}]
    assert pr.fresh_material("Objectives", repeated_2, pool_only_repeat, set(), set(), must=(), said=said) == []

    # Prompt explicitly overrides "Change as little as needed" under renew/rebuild.
    assert 'Ignore "Change as little as needed" under "renew" or "rebuild"' in pr.MEANING_REWRITE_PROMPT
    assert (
        "If no offered statement in sourceMaterial genuinely supports sectionDuty, omit citations"
        in pr.MEANING_REWRITE_PROMPT
    )
    assert "When mustCite requires keeping a thin or general source statement" in pr.MEANING_REWRITE_PROMPT


def test_audit_strips_code_block_containing_url_before_markup_scan(monkeypatch):
    from portal.pdf_engine import quality_gate as qg

    code = (
        'def demo(s):\n'
        '    h2 = sum(ord(c) * (i + 1)**2 for i, c in enumerate(s))\n'
        '    return "http://test.com" in s\n'
    )
    rendered = f"Intro prose sentence. {code} Closing prose sentence."
    cover = {"text": "Cover page", "words": [], "height": 842.0, "width": 595.0, "content_bottom": 400.0, "content_top": 60.0}
    body_ok = {"text": rendered, "words": [], "height": 842.0, "width": 595.0, "content_bottom": 700.0, "content_top": 60.0}
    body_bad = {"text": f"Intro **bold** prose. {code} Closing prose sentence.", "words": [], "height": 842.0, "width": 595.0, "content_bottom": 700.0, "content_top": 60.0}

    monkeypatch.setattr(qg, "_page_texts_and_geometry", lambda _b: [cover, body_ok])
    monkeypatch.setattr(qg, "_density_metrics", lambda *a, **k: ({}, []))
    monkeypatch.setattr(qg, "_audit_glyphs", lambda *a, **k: None)
    monkeypatch.setattr(qg, "_audit_geometry", lambda *a, **k: None)
    monkeypatch.setattr(qg, "_audit_captions", lambda *a, **k: None)
    monkeypatch.setattr(qg, "_audit_footers", lambda *a, **k: None)
    monkeypatch.setattr(qg, "_audit_references", lambda *a, **k: None)
    monkeypatch.setattr(qg, "_audit_duplicates", lambda *a, **k: None)
    monkeypatch.setattr(qg, "_audit_plan_content", lambda *a, **k: None)
    monkeypatch.setattr("portal.pdf_engine.semantic_v9.semantic_issues", lambda _p: [])

    plan = {
        "kind": "caseStudy",
        "body": [("1. Intro", "", [("p", "Intro prose sentence."), ("code", code), ("p", "Closing prose sentence.")])],
    }
    res = qg.audit_pdf_bytes(b"%PDF-1.4", expected_pages=2, plan=plan, kind="caseStudy", strict_fill=False)
    markup_errs = [e for e in res["errors"] if "raw LaTeX / markup" in e]
    assert markup_errs == []

    # Actual ** markup in prose outside the code block must still be flagged.
    monkeypatch.setattr(qg, "_page_texts_and_geometry", lambda _b: [cover, body_bad])
    res_bad = qg.audit_pdf_bytes(b"%PDF-1.4", expected_pages=2, plan=plan, kind="caseStudy", strict_fill=False)
    assert any("raw LaTeX / markup" in e for e in res_bad["errors"])


def test_renew_in_non_results_section_omits_verified_results_payload(monkeypatch):
    import asyncio
    from portal.pdf_engine import entailment, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON, engine
    from tests.test_v15_paragraph_repair import D, REWORDED, plan_for, sources

    monkeypatch.setattr(pr.analysis_chain, "evidence_text", lambda _a: "")
    monkeypatch.setattr(pr.analysis_chain, "table_quantities", lambda _a: "")
    analysis = {
        "type": "formula",
        "table": {"rows": [["Total ops", "3986.3"]]},
        "paragraphs": ["Assumptions: 100 vertices, 500 edges.", "Sensitivity: +10% edges raises ops."],
        "sensitivity": True,
    }

    def run_for(heading):
        plan = plan_for(REWORDED, heading=heading, **ON)
        inv = review.sections(plan, "caseStudy")
        sec = next(s for s in inv.values() if "1.1" in s["blocks"])
        finding = review._finding(sec, "1.1", "repetition", "major", "Repeats block 1.0.", REWORDED)
        seen_payloads = []
        base = engine(lambda row: row["paragraph"])

        async def call(prompt, payload):
            if "WHOLE-PARAGRAPH REPAIR" in prompt:
                seen_payloads.append(payload)
            return await base(prompt, payload)

        with entailment.scope(ON):
            asyncio.run(pr.rewrite(plan, D, call, {"1.1": [finding]}, sources(), analysis, set(), [], inv))
        return seen_payloads

    scope_payloads = run_for("5. Scope")
    assert scope_payloads and "verifiedResults" not in scope_payloads[0]
    assert "verifiedSensitivity" not in scope_payloads[0]

    results_payloads = run_for("7.1 Results")
    assert results_payloads and results_payloads[0]["verifiedResults"] == [["Total ops", "3986.3"]]
    assert "verifiedSensitivity" in results_payloads[0]


def test_effective_planned_objectives_strips_uncomputed_sensitivity():
    from portal.pdf_engine import analysis_chain, independent_review as review

    academic = {
        "researchQuestion": "How does composite wall insulation reduce conductive heat loss?",
        "objectives": [
            "Compute thermal resistance and steady-state heat flux for baseline and insulated walls.",
            "Evaluate 10% sensitivity of total resistance to insulation conductivity.",
        ],
        "method": (
            "Apply Fourier's law across each wall layer in series. "
            "Perform a 10% parametric sensitivity check on conductivity."
        ),
        "limitations": "Assumes steady 1D conduction with constant properties.",
    }
    # Case A: two-case comparison chain where has_sensitivity() is True, but no parametric sweep exists.
    two_case = {
        "type": "chain",
        "sensitivity": None,
        "steps": [
            {"symbol": "Rbase", "expression": "1/hIn + dIns/kIns", "label": "Baseline total resistance", "unit": "m^2*K/W"},
            {"symbol": "Qbase", "expression": "area * dT / Rbase", "label": "Baseline heat loss rate", "unit": "W"},
            {"symbol": "Rthick", "expression": "1/hIn + (2 * dIns)/kIns", "label": "Doubled-insulation total resistance", "unit": "m^2*K/W"},
            {"symbol": "Qthick", "expression": "area * dT / Rthick", "label": "Doubled-insulation heat loss rate", "unit": "W"},
            {"symbol": "lossRatio", "expression": "Qthick / Qbase", "label": "Heat loss ratio (thick to base)", "unit": "1"},
        ],
    }
    assert analysis_chain.has_sensitivity(two_case) is True
    stripped = review._effective_planned_objectives(academic, two_case)
    assert len(stripped["objectives"]) == 1
    assert "sensitivity" not in stripped["objectives"][0].lower()
    assert "sensitivity" not in stripped["method"].lower()
    assert "parametric" not in stripped["method"].lower()
    assert stripped["note"] == (
        "No parametric or percentage sensitivity sweep was computed in calculatedAnalysis; "
        "do not require sensitivity percentages or sensitivity results."
    )

    # Case B: single-sentence method containing a trailing sensitivity clause.
    single_method = dict(
        academic,
        method="Compute baseline and doubled-insulation heat loss, and perform a 10% sensitivity analysis on conductivity.",
    )
    cleaned = review._effective_planned_objectives(single_method, two_case)
    assert cleaned["method"].startswith("Compute baseline and doubled-insulation heat loss")
    assert "sensitivity" not in cleaned["method"].lower()
    assert "note" in cleaned

    # Case C: explicit sensitivity sweep present -> preserved unchanged.
    with_sweep = dict(two_case, sensitivity=[{"input": "k", "delta": 10}])
    kept = review._effective_planned_objectives(academic, with_sweep)
    assert kept["objectives"] == academic["objectives"]
    assert kept["method"] == academic["method"]
    assert "note" not in kept

    # Case D: empty academic dict -> None.
    assert review._effective_planned_objectives({}, two_case) is None


def test_sensitivity_section_keeps_source_material_empty_in_rewrite(monkeypatch):
    import asyncio
    from portal.pdf_engine import entailment, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON, engine
    from tests.test_v15_paragraph_repair import D, REWORDED, plan_for, sources

    monkeypatch.setattr(pr.analysis_chain, "evidence_text", lambda _a: "")
    monkeypatch.setattr(pr.analysis_chain, "table_quantities", lambda _a: "")
    analysis = {
        "type": "chain",
        "table": {"rows": [["Capital cost", "13500 USD"]]},
        "paragraphs": ["Assumptions: 100 L/day.", "Sensitivity: +10% demand raises cost by 10.0%."],
        "sensitivity": [{"input": "demand", "percent": 10.0}],
    }
    pool_rows = [{"citation": "[1]", "statement": "Rainwater harvesting addresses erratic municipal supplies."}]
    monkeypatch.setattr(review, "source_material", lambda *a, **k: list(pool_rows))
    monkeypatch.setattr(pr, "material_for", lambda *a, **k: list(pool_rows))
    monkeypatch.setattr(pr, "fresh_material", lambda *a, **k: list(pool_rows))

    def run_for(heading):
        plan = plan_for(REWORDED, heading=heading, **ON)
        inv = review.sections(plan, "mini")
        sec = next(s for s in inv.values() if "1.1" in s["blocks"])
        finding = review._finding(sec, "1.1", "repetition", "major", "Repeats block 1.0.", REWORDED)
        seen = []
        base = engine(lambda row: row["paragraph"])

        async def call(prompt, payload):
            if "WHOLE-PARAGRAPH REPAIR" in prompt:
                seen.append(payload["paragraphs"]["1.1"]["sourceMaterial"])
            return await base(prompt, payload)

        with entailment.scope(ON):
            asyncio.run(pr.rewrite(plan, D, call, {"1.1": [finding]}, sources(), analysis, set(), [], inv))
        return seen

    sens_mats = run_for("4.3 Sensitivity and Efficiency Analysis")
    assert sens_mats and all(m == [] for m in sens_mats)

    lit_mats = run_for("2.1 Literature Review")
    assert lit_mats and len(lit_mats[0]) >= 1
    assert "When sourceMaterial is empty in a sensitivity, results, or analysis section" in pr.MEANING_REWRITE_PROMPT


def test_rebuild_attempt_excludes_restated_statements_and_clears_stale_renew_material(monkeypatch):
    import asyncio
    from portal.pdf_engine import entailment, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON, engine
    from tests.test_v15_paragraph_repair import D, REWORDED, plan_for, sources

    restated = "Inflation targeting countries achieve lower basic interest rate levels and reduced rate volatility."
    fresh = "Independent central banks communicate policy horizons publicly to strengthen nominal anchoring."
    monkeypatch.setattr(pr, "fresh_material", lambda *a, **k: [{"citation": "[1]", "statement": restated}])
    monkeypatch.setattr(pr, "material_for", lambda *a, **k: [{"citation": "[1]", "statement": restated}])

    def run_with_pool(pool_rows):
        plan = plan_for(REWORDED, heading="5.2 Advantages", **ON)
        # Add another paragraph in same report stating the restated finding and holding [1].
        plan["body"][0][2].append(("p", f"{restated} [1]"))
        inv = review.sections(plan, "seminar")
        sec = next(s for s in inv.values() if "1.1" in s["blocks"])
        finding = review._finding(sec, "1.1", "repetition", "major", "Repeats block 1.2.", REWORDED)
        monkeypatch.setattr(review, "source_material", lambda *a, **k: list(pool_rows))
        seen = []
        base = engine(lambda row: row["paragraph"])

        async def call(prompt, payload):
            if "WHOLE-PARAGRAPH REPAIR" in prompt:
                row = payload["paragraphs"]["1.1"]
                seen.append((row.get("strategy"), list(row["sourceMaterial"])))
                # Return empty/invalid on attempts 0 and 1 so attempt 2 (rebuild) runs.
                if len(seen) <= 2:
                    return {"changes": {"1.1": "too short"}}
            return await base(prompt, payload)

        with entailment.scope(ON):
            asyncio.run(pr.rewrite(plan, D, call, {"1.1": [finding]}, sources(), None, set(), [], inv))
        return seen

    # Case A: spare has one restated and one fresh statement -> rebuild keeps only fresh.
    seen_a = run_with_pool([
        {"citation": "[1]", "statement": restated},
        {"citation": "[2]", "statement": fresh},
    ])
    rebuild_a = [s for s in seen_a if s[0] == "rebuild"]
    assert rebuild_a
    assert all(fresh in m["statement"] for m in rebuild_a[0][1])
    assert all(restated not in m["statement"] for m in rebuild_a[0][1])

    # Case B: spare has only restated statement during renew -> rebuild clears stale sourceMaterial.
    seen_b = run_with_pool([{"citation": "[1]", "statement": restated}])
    rebuild_b = [s for s in seen_b if s[0] == "rebuild"]
    assert rebuild_b
    assert rebuild_b[0][1] == []


def test_review_downgrades_summary_section_repetition_to_minor():
    from portal.pdf_engine import independent_review as review

    def validate(sec_name):
        section = {
            "id": "s7.0",
            "page": 8,
            "section": sec_name,
            "chapter": "",
            "blocks": {"7.0": "Inflation targeting improves monetary predictability across policy horizons."},
            "codeBlocks": [],
        }
        answer = {
            "reviews": {
                "s7.0": {
                    "verdict": "fail",
                    "assessment": "Restates earlier empirical result.",
                    "claims": [{"block": "7.0", "claim": "Inflation targeting improves monetary predictability across policy horizons.", "basis": "scope"}],
                    "findings": [{
                        "block": "7.0",
                        "severity": "major",
                        "category": "repetition",
                        "message": "Already stated in section 5.1.",
                        "evidence": "Inflation targeting improves monetary predictability across policy horizons.",
                    }],
                }
            }
        }
        valid, errors = review._validate_reviews(answer, {"s7.0": section}, {}, {"input": "inflation targeting"}, None, False)
        assert not errors
        return valid["s7.0"]

    summary = validate("Synthesis and Conclusion")
    assert summary["verdict"] == "pass"
    assert summary["findings"][0]["severity"] == "minor"

    body = validate("Advantages")
    assert body["verdict"] == "fail"
    assert body["findings"][0]["severity"] == "major"


def test_coherent_substitution_escalates_precision_for_si_units():
    from portal.pdf_engine import analysis_chain, quality_gate

    spec = {
        "type": "chain",
        "assumptions": "Monochromatic light in vacuum interacting via one-to-one photon-electron collision.",
        "inputs": {
            "lambdaVal": {"value": 4e-7, "unit": "m", "meaning": "incident light wavelength"},
            "phi": {"value": 2.3, "unit": "eV", "meaning": "work function of metal"},
            "h": {"value": 6.62607e-34, "unit": "J*s", "meaning": "Planck constant"},
            "c": {"value": 299792458, "unit": "m/s", "meaning": "speed of light"},
            "q": {"value": 1.602176634e-19, "unit": "C", "meaning": "elementary charge"},
        },
        "steps": [
            {"symbol": "Ephoton", "label": "photon energy", "expression": "h * c / lambdaVal", "unit": "eV"},
            {"symbol": "Kmax", "label": "maximum kinetic energy", "expression": "Ephoton - phi", "unit": "eV"},
            {"symbol": "Vstop", "label": "stopping potential", "expression": "Kmax / q", "unit": "V"},
            {"symbol": "fcut", "label": "cutoff frequency", "expression": "phi / h", "unit": "Hz"},
        ],
        "checks": [
            {"label": "Energy conservation check", "left": "Ephoton", "right": "phi + Kmax", "relation": "="},
        ],
    }

    solved = analysis_chain.solve(spec)
    for paragraph in solved["paragraphs"]:
        assert quality_gate.check_inline_arithmetic(paragraph) == []

    steps = {s["symbol"]: s for s in solved["steps"]}
    joined = " ".join(solved["paragraphs"])
    assert steps["fcut"]["substitution"] == "3.68501e-19 / 6.62607e-34"
    assert "2.3 / 6.6261e-34" not in joined
    assert "≈" not in joined
    assert steps["Ephoton"]["substitution"] == "6.6261e-34 * 299792458 / 4e-07"


def test_parse_llm_json_rejects_unquoted_trailing_property_leakage():
    import json
    import pytest
    from portal.ai_provider import _parse_llm_json_lenient

    with pytest.raises(json.JSONDecodeError):
        _parse_llm_json_lenient('{"changes": {"4.9": "Balanced allocation [1]." profile: "rebuild"}}')

    with pytest.raises(json.JSONDecodeError):
        _parse_llm_json_lenient('{"changes": {"4.9": "Balanced allocation [1]." rational: "Uses [1]."}}')

    assert _parse_llm_json_lenient('{"text": "The "Adaptive" relay trips at 12 ms.", "ok": true}') == {
        "text": 'The "Adaptive" relay trips at 12 ms.',
        "ok": True,
    }


def test_misrounded_values_ignores_scientific_notation_mantissa():
    from portal.pdf_engine import analysis_chain

    spec = {
        "type": "chain",
        "assumptions": "Ideal photoelectric emission in vacuum.",
        "inputs": {
            "lambdaVal": {"value": 4e-7, "unit": "m", "meaning": "incident light wavelength"},
            "phi": {"value": 2.3, "unit": "eV", "meaning": "work function of metal"},
            "h": {"value": 6.62607e-34, "unit": "J*s", "meaning": "Planck constant"},
            "c": {"value": 299792458, "unit": "m/s", "meaning": "speed of light"},
            "q": {"value": 1.602176634e-19, "unit": "C", "meaning": "elementary charge"},
        },
        "steps": [
            {"symbol": "Ephoton", "label": "photon energy", "expression": "h * c / lambdaVal", "unit": "eV"},
            {"symbol": "Kmax", "label": "maximum kinetic energy", "expression": "Ephoton - phi", "unit": "eV"},
        ],
    }
    solved = analysis_chain.solve(spec)
    assert analysis_chain.misrounded_values(
        "Constants h = 6.6261×10^(-34) J·s, c = 2.99792458×10⁸ m/s, q = 1.6022×10⁻¹⁹ C, and Ephoton = 3.0996 eV.",
        solved,
    ) == []
    issues = analysis_chain.misrounded_values("The photon energy is 3.05 eV.", solved)
    assert any(i["symbol"] == "Ephoton" and i["shown"] == "3.05" for i in issues)


def test_rewrite_accepts_flat_block_id_response_without_changes_wrapper(monkeypatch):
    import asyncio
    from portal.pdf_engine import entailment, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON, engine
    from tests.test_v15_paragraph_repair import D, REWORDED, plan_for, sources

    replacement = "Independent central banks communicate policy horizons clearly to strengthen nominal anchoring and stabilize market expectations [2]."
    plan = plan_for(REWORDED, heading="5.2 Advantages", **ON)
    inv = review.sections(plan, "seminar")
    sec = next(s for s in inv.values() if "1.1" in s["blocks"])
    finding = review._finding(sec, "1.1", "incoherent paragraph", "major", "Vague commentary.", REWORDED)
    monkeypatch.setattr(review, "source_material", lambda *a, **k: [{"citation": "[2]", "statement": replacement}])
    monkeypatch.setattr(pr, "fresh_material", lambda *a, **k: [{"citation": "[2]", "statement": replacement}])
    base = engine(lambda row: replacement)

    async def call(prompt, payload):
        if "WHOLE-PARAGRAPH REPAIR" in prompt:
            return {"1.1": replacement}
        return await base(prompt, payload)

    with entailment.scope(ON):
        out = asyncio.run(pr.rewrite(plan, D, call, {"1.1": [finding]}, sources(), None, set(), [], inv))

    assert out["1.1"] == replacement


def test_rebuild_attempt_preserves_non_restated_renew_source_material(monkeypatch):
    import asyncio
    from portal.pdf_engine import entailment, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON, engine
    from tests.test_v15_paragraph_repair import D, REWORDED, plan_for, sources

    restated = "Inflation targeting countries achieve lower basic interest rate levels and reduced rate volatility."
    distinct = "Northward propagation of the maximum cloud zone drives seasonal precipitation over southern peninsular regions."
    monkeypatch.setattr(pr, "fresh_material", lambda *a, **k: [
        {"citation": "[1]", "statement": restated},
        {"citation": "[2]", "statement": distinct},
    ])
    monkeypatch.setattr(pr, "material_for", lambda *a, **k: [
        {"citation": "[1]", "statement": restated},
        {"citation": "[2]", "statement": distinct},
    ])
    plan = plan_for(REWORDED, heading="5.2 Advantages", **ON)
    plan["body"][0][2].append(("p", f"{restated} [1]"))
    inv = review.sections(plan, "seminar")
    sec = next(s for s in inv.values() if "1.1" in s["blocks"])
    finding = review._finding(sec, "1.1", "repetition", "major", "Repeats block 1.2.", REWORDED)
    monkeypatch.setattr(review, "source_material", lambda *a, **k: [
        {"citation": "[1]", "statement": restated},
    ])
    seen = []
    base = engine(lambda row: row["paragraph"])

    async def call(prompt, payload):
        if "WHOLE-PARAGRAPH REPAIR" in prompt:
            row = payload["paragraphs"]["1.1"]
            seen.append((row.get("strategy"), list(row["sourceMaterial"])))
            if len(seen) <= 2:
                return {"changes": {"1.1": "too short"}}
        return await base(prompt, payload)

    with entailment.scope(ON):
        asyncio.run(pr.rewrite(plan, D, call, {"1.1": [finding]}, sources(), None, set(), [], inv))

    rebuild = [s for s in seen if s[0] == "rebuild"]
    assert rebuild
    kept = [m["statement"] for m in rebuild[0][1]]
    assert distinct in kept
    assert restated not in kept


def test_procedural_filters_dissertation_aim_and_knowledge_gap_meta_statements():
    from portal.pdf_engine import paragraph_repair as pr

    assert pr.procedural(
        "This dissertation seeks to examine the intra-seasonal variability of NEIMR and its driving ocean-atmospheric conditions."
    )
    assert pr.procedural(
        "In so doing the research addresses some of the key scientific knowledge gaps in NEIMR and provides recommendations."
    )
    assert pr.procedural(
        "The comparison considers their mathematical formulation, iterative implementation, and convergence behaviour."
    )
    assert not pr.procedural(
        "Analysis also shows significant northward propagation of the maximum cloud zone from south of equator to the south peninsula."
    )


def test_fresh_material_prefers_lowest_overlap_novel_statement_during_renewal():
    from portal.pdf_engine import paragraph_repair as pr

    heading = "Introduction"
    text = (
        "Monsoon variability shapes seasonal precipitation and crop yields across southeastern Peninsular India "
        "and requires careful monitoring of soil moisture thresholds."
    )
    said = [
        "Southeastern Peninsular India depends on seasonal monsoon precipitation for agricultural resilience and crop yields."
    ]
    novel = "Radar echo tracking documents northward propagation of the maximum cloud zone from equatorial latitudes."
    pool = [
        {"citation": "[1]", "statement": "Seasonal monsoon variability affects crop yields across southeastern Peninsular India."},
        {"citation": "[2]", "statement": "Agricultural resilience depends on soil moisture thresholds during monsoon precipitation."},
        {"citation": "[3]", "statement": "Monitoring soil moisture thresholds guides crop yields across Peninsular India."},
        {"citation": "[4]", "statement": "Precipitation variability across southeastern India demands seasonal monitoring systems."},
        {"citation": "[5]", "statement": novel},
        {"citation": "[6]", "statement": "Southeastern agricultural resilience tracks seasonal monsoon crop yields carefully."},
    ]
    picked = pr.fresh_material(heading, text, pool, set(), set(), [], limit=2, said=said)
    assert picked[0]["statement"] == novel


def test_problems_in_catches_paraphrased_duplicate_via_concept_containment():
    from portal.claim_checks import similarity
    from portal.pdf_engine import paragraph_repair as pr

    earlier = (
        "Per cent available soil moisture (PASM) needs re-evaluation because current criteria "
        "fail to capture yield losses through ineffective classification [2]."
    )
    paraphrase = (
        "Current available soil moisture criteria in India need re-evaluation as the existing "
        "classification is unable to capture yield loss [2]."
    )
    distinct = (
        "Radar echo tracking documents northward propagation of the maximum cloud zone from "
        "equatorial latitudes toward the southern peninsula [5]."
    )
    assert similarity(paraphrase, earlier) < 0.6

    sources = {
        "2": {"passage": "Per cent available soil moisture needs re-evaluation because current criteria cannot capture yield loss due to ineffective classification."},
        "5": {"passage": "Analysis shows significant northward propagation of the maximum cloud zone from south of equator to the south peninsula."},
    }
    issues_dup = pr.problems_in(
        original="Earlier draft sentence.",
        text=paraphrase,
        sources=sources,
        topic="northeast monsoon drought indices",
        analysis=None,
        removed=[],
        elsewhere=[earlier],
        must_remove=[],
        offered={"2", "5"},
    )
    assert any("repeats another paragraph" in i for i in issues_dup)

    issues_ok = pr.problems_in(
        original="Earlier draft sentence.",
        text=distinct,
        sources=sources,
        topic="northeast monsoon drought indices",
        analysis=None,
        removed=[],
        elsewhere=[earlier],
        must_remove=[],
        offered={"2", "5"},
    )
    assert not any("repeats another paragraph" in i for i in issues_ok)


def test_borrowed_voice_catches_compound_self_references():
    from portal.pdf_engine.independent_review import borrowed_voice

    sources = {
        "4": {
            "passage": "This research paper examines the shifting equilibrium between surveillance authority and data protection.",
        },
        "5": {
            "passage": "This scholarly inquiry investigates the complexities of legislating privacy in the digital era.",
        },
    }
    assert borrowed_voice(
        "This research paper examines the shifting equilibrium between surveillance authority and data protection [4].",
        sources,
    ) is True
    assert borrowed_voice(
        "This scholarly inquiry investigates the complexities of legislating privacy in the digital era [5].",
        sources,
    ) is True
    assert borrowed_voice(
        "This seminar examines the shifting equilibrium between surveillance authority and data protection.",
        sources,
    ) is False


def test_procedural_and_own_case_cover_compound_openings_and_eval_headings():
    from portal.pdf_engine import paragraph_repair as pr

    assert pr.procedural(
        "This research paper examines the shifting equilibrium between surveillance authority and data protection."
    )
    assert pr.procedural(
        "This scholarly inquiry investigates the complexities of legislating privacy in the digital era."
    )
    assert pr.procedural(
        "This review article explores statutory governance challenges across emerging digital economies."
    )
    assert not pr.procedural(
        "Article 21 protects personal privacy as a fundamental constitutional right in India."
    )
    assert pr._OWN_CASE.search("4.3 Performance and Efficiency Evaluation")
    assert pr._OWN_CASE.search("Performance Evaluation of Cycle")
    assert pr._OWN_CASE.search("Efficiency Evaluation")
    assert not pr._OWN_CASE.search("Literature Review and Background")


def test_rewrite_rejects_same_section_renew_paragraph_clone():
    import asyncio
    from portal.pdf_engine import entailment, evidence, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON

    sib = (
        "Specifically, simulation outputs include the refrigerating effect, compressor work input, "
        "coefficient of performance, and suction vapour flow rate per kW of refrigeration. "
        "Tracking the suction vapour flow rate per unit of cooling capacity provides a concrete "
        "mechanism for sizing the mechanical hardware. Lower suction vapour densities demand larger "
        "swept volumes to circulate the required refrigerant mass, which typically increases "
        "frictional losses and capital expenditures for the compressor."
    )
    clone = (
        "Operating state variations alter the energy balance across components. "
        "Numerical models of the cycle evaluate several indicators simultaneously, including the "
        "refrigerating effect, compressor work input, and suction vapour flow rate per unit of "
        "refrigeration. Tracking this flow rate establishes a mechanical mechanism for hardware "
        "sizing, as lower suction densities require larger swept volumes to move the necessary "
        "mass. These density shifts typically increase both frictional losses and the initial "
        "capital costs for the compressor."
    )
    distinct = (
        "Elevated condensing temperatures compress the thermal margin available before discharge "
        "pressure limits trigger safety cut-outs in sealed refrigeration units. Increasing liquid "
        "subcooling downstream of the condenser widens the latent heat absorption window inside "
        "the evaporator coil without demanding additional shaft work from the compressor. "
        "Careful heat-exchanger sizing prevents excessive throttling flash gas during peak ambient "
        "cooling loads across warm operational seasons."
    )
    plan = {
        "title": "Vapour Compression Cycle",
        "abstract": [],
        "academicPlan": {"disciplines": ["engineering"], "sections": []},
        "body": [[
            "4. Results",
            "",
            [
                ("h", "4.3 Performance Evaluation"),
                ("p", sib),
                ("p", clone),
            ],
        ]],
        "evidenceContract": evidence.seal({
            "academicVersion": 15,
            "coherence": pr.VERSION,
            "researchLedger": [],
            **ON,
        }),
    }
    d = {"kind": "caseStudy", "input": "Vapour Compression Cycle", "notes": ""}
    inv = review.sections(plan, "caseStudy")
    sec = next(s for s in inv.values() if "1.2" in s["blocks"])
    finding = review._finding(sec, "1.2", "repetition", "major", "Repeats sibling paragraph.", clone)

    import copy
    calls = []

    async def fake_call(prompt, payload):
        calls.append(copy.deepcopy(payload))
        if "PARAGRAPH" in prompt and "REPAIRED PARAGRAPH CHECK" not in prompt:
            if len([c for c in calls if "paragraphs" in c]) == 1:
                return {"changes": {"1.2": clone}}
            return {"changes": {"1.2": distinct}}
        return {"results": []}

    with entailment.scope(ON):
        out = asyncio.run(pr.rewrite(plan, d, fake_call, {"1.2": [finding]}, {}, None, set(), [], inv))

    rewrite_calls = [c for c in calls if "paragraphs" in c]
    assert len(rewrite_calls) >= 2
    rejected_msg = rewrite_calls[1]["paragraphs"]["1.2"].get("previousAttemptRejected", "")
    assert "same point as another paragraph" in rejected_msg
    assert out["1.2"] == distinct


def test_resumed_review_persists_examined_substance_without_reopening_settled_blocks(monkeypatch):
    import asyncio
    from portal.pdf_engine import academic_plan, independent_review as review, paragraph_repair as pr
    from tests.test_v15_grounded_repair import job
    from tests.test_v15_meaning_recovery import ON, engine
    from tests.test_v15_paragraph_repair import D, REWORDED, plan_for

    base_plan = plan_for(REWORDED, heading="2.1 Background", **ON)
    base_plan["body"][0][2].append(
        ("p", "Proper maintenance of intake channels reduces sediment accumulation during seasonal storms.")
    )
    defect = {
        "block": "1.1",
        "kind": "empty",
        "evidence": "",
        "reason": "Paragraph 1.1 lacks specific operational detail.",
    }
    fresh = (
        REWORDED
        + " Reopening blocked tidal creeks helps restore natural sediment transport across coastal flats."
    )

    seen_only = []
    real_sub = pr.substance_findings

    async def spy_substance(plan, d, call, protected, analysis, only=None):
        seen_only.append(None if only is None else set(only))
        return await real_sub(plan, d, call, protected, analysis, only=only)

    monkeypatch.setattr(pr, "substance_findings", spy_substance)

    with job() as saved:
        try:
            asyncio.run(review.enforce(
                base_plan, D, engine(lambda row: row["paragraph"], [defect]), grounded=True, max_repairs=0
            ))
        except academic_plan.RecoverableAcademicError:
            pass
        assert saved.get(review.OPEN_SUBSTANCE)
        examined_saved = saved.get(review.EXAMINED_SUBSTANCE)
        assert isinstance(examined_saved, dict) and "1.1" in examined_saved and "1.2" in examined_saved

        # Resume with an unchanged plan: only=set() (empty), settled 1.2 is NOT reopened, open 1.1 stays open.
        seen_only.clear()
        try:
            asyncio.run(review.enforce(
                base_plan, D, engine(lambda row: row["paragraph"]), grounded=True, max_repairs=0
            ))
            raise AssertionError("Expected RecoverableAcademicError for unchanged open defect 1.1")
        except academic_plan.RecoverableAcademicError as exc:
            assert "operational detail" in str(exc) or "1.1" in str(exc)
        assert seen_only == [set()]

        # Resume with ONLY block 1.1 edited: only={'1.1'} is re-examined, settled 1.2 is untouched, review passes.
        repaired_plan = plan_for(fresh, heading="2.1 Background", **ON)
        repaired_plan["body"][0][2].append(base_plan["body"][0][2][2])
        seen_only.clear()
        _, res = asyncio.run(review.enforce(
            repaired_plan, D, engine(lambda row: row["paragraph"]), grounded=True, max_repairs=0
        ))
        assert res["status"] == "passed"
        assert seen_only == [{"1.1"}]
        assert not saved.get(review.OPEN_SUBSTANCE)


def test_rewrite_renew_rejects_protected_sentence_and_cross_section_clone():
    import asyncio
    import copy
    from portal.pdf_engine import entailment, evidence, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON

    protected_block = (
        "Sensitivity of coefficient of performance to a marginal rise in one input at a time shows "
        "raising enthalpy at the compressor outlet decreases it substantially during steady operation."
    )
    other_section_block = (
        "Operational policies for digital personal data processing establish mandatory consent rules, "
        "explicit purpose limits, and strict retention boundaries for private platforms handling citizen "
        "records across commercial networks."
    )
    distinct = (
        "Excessive superheating downstream of the evaporator coil increases specific suction volume and "
        "raises compressor discharge temperatures toward lubrication breakdown thresholds. Liquid-line "
        "subcoolers mitigate throttling flash vapour without adding shaft work demand."
    )
    initial_draft = (
        "Initial draft paragraph summarizing cycle behavior across baseline design points and ambient "
        "conditions for seasonal cooling equipment without detailed component metrics."
    )
    plan = {
        "title": "Thermal Cycle Analysis",
        "abstract": [],
        "academicPlan": {"disciplines": ["engineering"], "sections": []},
        "body": [
            ["1. Governance", "", [("h", "1.1 Policies"), ("p", other_section_block)]],
            ["2. Results", "", [("h", "2.1 Sensitivity"), ("p", protected_block), ("p", initial_draft)]],
        ],
        "evidenceContract": evidence.seal({
            "academicVersion": 15,
            "coherence": pr.VERSION,
            "researchLedger": [],
            **ON,
        }),
    }
    d = {"kind": "caseStudy", "input": "Thermal Cycle Analysis", "notes": ""}
    inv = review.sections(plan, "caseStudy")
    sec = next(s for s in inv.values() if "2.2" in s["blocks"])
    finding = review._finding(sec, "2.2", "repetition", "major", "Repeats prior point.", initial_draft)

    copied_protected = (
        "Sensitivity of coefficient of performance to a marginal rise in one input at a time shows "
        "raising enthalpy at the compressor outlet decreases it substantially during steady operation. "
        "These thermodynamic responses guide component sizing margins."
    )
    cloned_cross = (
        "Operational policies for digital personal data processing establish mandatory consent rules, "
        "explicit purpose limits, and strict retention boundaries for private platforms handling citizen "
        "records across commercial networks and public services."
    )
    attempts = []

    async def fake_call(prompt, payload):
        attempts.append(copy.deepcopy(payload))
        if "PARAGRAPH" in prompt and "REPAIRED PARAGRAPH CHECK" not in prompt:
            n = len([a for a in attempts if "paragraphs" in a])
            if n == 1:
                return {"changes": {"2.2": copied_protected}}
            if n == 2:
                return {"changes": {"2.2": cloned_cross}}
            return {"changes": {"2.2": distinct}}
        return {"results": []}

    with entailment.scope(ON):
        out = asyncio.run(pr.rewrite(plan, d, fake_call, {"2.2": [finding]}, {}, None, {"2.1"}, [], inv))

    rw_calls = [a for a in attempts if "paragraphs" in a]
    assert len(rw_calls) == 3
    assert "repeats another paragraph" in rw_calls[1]["paragraphs"]["2.2"]["previousAttemptRejected"]
    assert "repeats" in rw_calls[2]["paragraphs"]["2.2"]["previousAttemptRejected"]
    assert out["2.2"] == distinct


def test_trim_overflow_pass2_trims_safe_repeated_numbers_and_two_sentence_block():
    from portal.pdf_engine import independent_review as review
    from tests.test_v15_pilot_recovery import OVERFLOW, plan_for, sources

    # Existing safety guards must still refuse unique numbers, unique citations, and protected blocks.
    assert review.trim_overflow(plan_for("First sentence here. Stands reach 12 m."), "caseStudy", OVERFLOW, sources(), set()) is None
    assert review.trim_overflow(plan_for("First sentence here. Second sentence [1]."), "caseStudy", OVERFLOW, sources(), set()) is None
    assert review.trim_overflow(
        plan_for("Mangrove stands shelter juvenile fish cleanly. Roots anchor coastal sediment along the shoreline."),
        "caseStudy", OVERFLOW, sources(), {"1.1"},
    ) is None

    # A 2-sentence unprotected paragraph with no unique numbers/citations trims via Pass 2.
    two_sent = (
        "Coastal surveys record seasonal salinity variation across brackish estuary basins. "
        "Field crews schedule routine monitoring visits across sheltered mangrove channels throughout the year."
    )
    trimmed = review.trim_overflow(plan_for(two_sent), "caseStudy", OVERFLOW, sources(), set())
    assert trimmed is not None
    assert trimmed["body"][0][2][1][1] == "Coastal surveys record seasonal salinity variation across brackish estuary basins."

    # A trailing sentence repeating numbers already present in a table on the same page trims safely via Pass 2.
    plan_with_table = plan_for(
        "Entropy measures average information content per symbol for a discrete memoryless source. "
        "Computed entropy equals 1.75 bits with a compressed payload of 1750 bits overall."
    )
    plan_with_table["body"][0][2].append(
        ("table", [["Metric", "Value"], ["Entropy", "1.75 bits"], ["Payload", "1750 bits"]], [100, 100], "Table")
    )
    trimmed_tbl = review.trim_overflow(plan_with_table, "caseStudy", OVERFLOW, sources(), set())
    assert trimmed_tbl is not None
    assert trimmed_tbl["body"][0][2][1][1] == (
        "Entropy measures average information content per symbol for a discrete memoryless source."
    )


def test_paragraph_repair_tight_groups_caps_words_and_rejects_long_rewrite():
    import asyncio
    import copy
    from portal.pdf_engine import entailment, evidence, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON

    short_draft = (
        "While compact, fixed code lengths still require extra bits compared with variable prefix coding across skewed symbols."
    )  # 17 words
    assert len(short_draft.split()) == 17
    plan = {
        "title": "Prefix Coding Analysis",
        "abstract": [],
        "academicPlan": {"disciplines": ["computing"], "sections": []},
        "body": [
            ["1. Intro", "", [("h", "1.1 Overview"), ("p", "Intro context sentence about prefix coding for digital text storage.")]],
            ["2. Background", "", [("h", "2.1 Theory"), ("p", "Theory context sentence about entropy bounds for discrete memoryless alphabets.")]],
            ["3. Scope", "", [("h", "3.1 Scope"), ("p", "Scope context sentence about four-symbol illustrative examples without headers.")]],
            ["4. Results", "", [("h", "4.1 Benefits"), ("p", short_draft)]],
        ],
        "evidenceContract": evidence.seal({
            "academicVersion": 15,
            "coherence": pr.VERSION,
            "researchLedger": [],
            **ON,
        }),
    }
    d = {"kind": "caseStudy", "input": "Prefix Coding Analysis", "notes": ""}
    inv = review.sections(plan, "caseStudy")
    sec = next(s for s in inv.values() if "4.1" in s["blocks"])
    finding = review._finding(sec, "4.1", "missing analysis", "major", "Explain the practical benefit.", short_draft)

    too_long = " ".join(["benefit"] * 50)
    concise = (
        "Variable prefix coding lowers storage demand for skewed symbol streams by assigning shorter "
        "binary strings to frequent characters."
    )  # 18 words
    seen = []

    async def fake_call(prompt, payload):
        seen.append(copy.deepcopy(payload))
        if "paragraphs" in payload:
            n = len([a for a in seen if "paragraphs" in a])
            return {"changes": {"4.1": too_long if n == 1 else concise}}
        return {"results": []}

    with entailment.scope(ON):
        out = asyncio.run(
            pr.rewrite(plan, d, fake_call, {"4.1": [finding]}, {}, None, set(), [], inv, tight_groups={4})
        )

    rw_calls = [a for a in seen if "paragraphs" in a]
    assert rw_calls[0]["paragraphs"]["4.1"]["targetWords"] == 22
    assert "pageTight" in rw_calls[0]["paragraphs"]["4.1"]
    assert "Shorten to about 22 words." in rw_calls[1]["paragraphs"]["4.1"]["previousAttemptRejected"]
    assert out["4.1"] == concise


def test_figure_caption_only_repair_preserves_data_and_prompt_guidance():
    from portal.pdf_engine import independent_review as review

    assert 'or {"caption":"..."} when only the caption is flagged' in review.REPAIR_PROMPT
    assert "revise the caption itself so every factual term matches the cited source passage" in review.REPAIR_PROMPT

    data = {
        "leftTitle": "Acute",
        "leftPoints": ["Protein synthesis inhibited [1]", "Membrane disruption observed [1]"],
        "rightTitle": "Adapted",
        "rightPoints": ["Protein synthesis recovered [1]", "Mitochondria remain intact [1]"],
    }
    block = ("fig", "compare", "Comparative indicators in potato tissue.", data)
    updated = review._replace(
        block,
        {"caption": "Comparative indicators in cultured potato cells under PEG treatment."},
        "caseStudy",
    )
    assert updated[0] == "fig"
    assert updated[1] == "compare"
    assert updated[2] == "Comparative indicators in cultured potato cells under PEG treatment."
    assert updated[3] == data


def test_flagged_figure_caption_requires_caption_revision():
    import asyncio
    import copy
    from portal.pdf_engine import entailment, evidence, independent_review as review
    from tests.test_v15_grounded_repair import job

    passage = (
        "We compared long-term adaptation versus short-term or shock response of potato "
        "( Solanum tuberosum ) cells to polyethylene glycol (PEG)-induced low water potential. "
        "Shock conditions strongly inhibited protein synthesis, which recovered in adapted cells. "
        "No appreciable gain in dry weight occurred in shocked cells."
    )
    src = {
        "citation": 1,
        "title": "Potato Cell Adaptation",
        "authors": ["Leone"],
        "year": 1994,
        "url": "https://doi.org/10.1000/leone1994",
        "passage": passage,
        "metadataStatus": "verified",
        "evidenceScope": "abstract only",
    }
    old_cap = "Comparative physiological indicators in potato tissue under sudden versus gradual osmotic shifts."
    new_cap = "Long-term adaptation versus short-term shock response of cultured potato cells under PEG-induced low water potential."
    fig_data = {
        "leftTitle": "Acute",
        "leftPoints": ["Protein synthesis inhibited [1]", "No dry weight gain [1]"],
        "rightTitle": "Adapted",
        "rightPoints": ["Protein synthesis recovered [1]", "Cells grow in PEG [1]"],
    }
    plan = {
        "title": "Osmosis Study",
        "abstract": [],
        "refs": ["Leone (1994). Potato Cell Adaptation. https://doi.org/10.1000/leone1994"],
        "academicPlan": {"disciplines": ["biology"], "sections": []},
        "body": [[
            "Results",
            "",
            [
                ("h", "1.1 Conclusion"),
                ("p", "This section concludes the proposed osmosis comparison without reporting measured student data. Figure 1 shows the comparison."),
                ("fig", "compare", old_cap, fig_data),
            ],
        ]],
        "evidenceContract": evidence.seal({
            "academicVersion": 15,
            "researchLedger": [src],
        }),
    }
    d = {"kind": "caseStudy", "input": "Osmosis in potato tissue", "notes": ""}

    # 1. Verify explicit figure-caption message when caption fails quote_supports_claim.
    inv = review.sections(plan, "caseStudy")
    sid = next(k for k, s in inv.items() if "1.2" in s["blocks"])
    raw_review = {
        "reviews": {
            sid: {
                "verdict": "pass",
                "assessment": "Reviewed section content accurately.",
                "claims": [
                    {
                        "statement": "1.1#1",
                        "basis": "scope",
                        "citation": None,
                        "quote": "",
                    },
                    {
                        "statement": "1.2#1",
                        "basis": "published",
                        "citation": "1",
                        "quote": "We compared long-term adaptation versus short-term or shock response of potato ( Solanum tuberosum ) cells to polyethylene glycol (PEG)-induced low water potential.",
                    },
                ],
                "findings": [],
            }
        }
    }
    sources = {"1": src}
    validated, errs = review._validate_reviews(copy.deepcopy(raw_review), inv, sources, d, None, False)
    assert not errs
    cap_findings = [f for f in validated[sid]["findings"] if f.get("block") == "1.2"]
    assert cap_findings and "figure caption" in cap_findings[0]["message"].lower()

    seen_repairs = []

    async def fake_call(prompt, payload):
        if "statements" in payload:
            return {
                "results": [
                    {"id": s["id"], "correct": True, "evidence": "", "reason": ""}
                    for s in payload["statements"]
                ]
            }
        if prompt == review.REPAIR_PROMPT:
            seen_repairs.append(copy.deepcopy(payload))
            if len(seen_repairs) == 1:
                # First repair modifies data only and leaves flagged caption untouched -> must be rejected.
                return {
                    "changes": {
                        "1.2": {
                            "caption": old_cap,
                            "data": {**fig_data, "leftTitle": "Osmotic Shock"},
                        }
                    }
                }
            # Second repair revises caption only -> must succeed and preserve data.
            return {"changes": {"1.2": {"caption": new_cap}}}
        return copy.deepcopy(raw_review)

    # Verify full repair loop rejects unchanged caption and accepts revised caption.
    with job(), entailment.scope({}):
        out_plan, final_res = asyncio.run(review.enforce(copy.deepcopy(plan), d, fake_call, grounded=True, max_repairs=2))
    assert final_res["status"] == "passed"
    assert len(seen_repairs) == 2
    assert seen_repairs[0].get("mustReviseCaption") == {"1.2": old_cap}
    assert "left the flagged caption unchanged" in seen_repairs[1].get("previousRepairRejected", "")
    assert out_plan["body"][0][2][2][2] == new_cap


def test_standard_laws_normalizes_curly_apostrophe():
    from portal.pdf_engine import evidence

    laws = evidence.standard_laws("Ohm\u2019s law and resistor networks")
    names = {row["name"] for row in laws}
    assert "Ohm's law" in names
    assert any(row["equation"] == "V = I R" and "OpenStax" in row["source"] for row in laws)

    newton = evidence.standard_laws("Newton\u2018s second law of motion")
    assert any(row["name"] == "Newton's second law" for row in newton)


def test_broader_scholarly_sources_coordinate_subjects_and_possessive_query(monkeypatch):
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
                                "title": ["Optimal resistor networks"],
                                "DOI": "10.1112/mtk.12278",
                                "abstract": "Analyzes optimal linear resistor networks connecting boundary terminals with equivalent resistance bounds and dissipation calculations.",
                            },
                            {
                                "title": ["The Sponge Resistor Model for Ohm's Law"],
                                "DOI": "10.1119/1.4872404",
                                "abstract": "Presents a classroom analog illustrating Ohm's law, resistance, voltage drop, and current flow in simple circuits.",
                            },
                            {
                                "title": ["Judicial Review in Constitutional Law"],
                                "DOI": "10.1000/unrelated-law",
                                "abstract": "Discusses judicial review and statutory interpretation across constitutional courts and administrative agencies.",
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
    results = asyncio.run(research.broader_scholarly_sources("Ohm\u2019s law and resistor networks"))
    assert "Ohm's law" in crossref_queries
    titles = [t for t, _, _ in results]
    assert "Optimal resistor networks" in titles
    assert "The Sponge Resistor Model for Ohm's Law" in titles
    assert "Judicial Review in Constitutional Law" not in titles


def test_renew_rejects_paragraph_combining_multiple_same_section_siblings():
    import asyncio
    import copy
    from portal.pdf_engine import entailment, evidence, independent_review as review, paragraph_repair as pr
    from tests.test_v15_meaning_recovery import ON

    sib1 = (
        "Medieval devotional poets composed hymns in regional vernacular tongues rather than "
        "liturgical Sanskrit, enabling broad participation across agrarian guilds, artisan "
        "households, and coastal trading networks during expanding temple patronage, royal "
        "endowments, urban festival processions, and village granary assemblies."
    )
    sib2 = (
        "Hagiographical anthologies preserved oral dialogues challenging hereditary purity rules, "
        "highlighting female mystics, marginalized weavers, and itinerant singers who cultivated "
        "egalitarian fellowships centered on direct spiritual devotion, public kitchens, "
        "shared pilgrimage routes, seasonal recitations, and communal musical performances."
    )
    combined = (
        "Devotional poets composed regional vernacular hymns instead of liturgical Sanskrit across "
        "agrarian guilds and artisan households. Their anthologies preserved oral dialogues "
        "challenging hereditary purity rules while highlighting marginalized weavers, female "
        "mystics, and egalitarian fellowships."
    )
    distinct = (
        "Manuscript circulation relied on monastic copying rooms, palm-leaf preservation methods, "
        "and seasonal pilgrimage fairs where scribes standardized metres, musical talas, and "
        "marginal glosses across distant kingdoms over several centuries."
    )
    w = set(pr.concept_tokens(combined))
    s1 = set(pr.concept_tokens(sib1))
    s2 = set(pr.concept_tokens(sib2))
    assert len(w) >= 15
    assert max(len(w & s1) / len(w), len(w & s1) / len(s1)) < 0.55
    assert max(len(w & s2) / len(w), len(w & s2) / len(s2)) < 0.55
    assert len(w & (s1 | s2)) / len(w) >= 0.72

    plan = {
        "title": "Vernacular Devotional Poetry",
        "abstract": [],
        "academicPlan": {"disciplines": ["humanities"], "sections": []},
        "body": [[
            "5. Advantages",
            "",
            [
                ("h", "5.1 Social Reach"),
                ("p", sib1),
                ("p", sib2),
                ("p", combined),
            ],
        ]],
        "evidenceContract": evidence.seal({
            "academicVersion": 15,
            "coherence": pr.VERSION,
            "researchLedger": [],
            **ON,
        }),
    }
    d = {"kind": "caseStudy", "input": "Vernacular Devotional Poetry", "notes": ""}
    inv = review.sections(plan, "caseStudy")
    sec = next(s for s in inv.values() if "1.3" in s["blocks"])
    finding = review._finding(sec, "1.3", "repetition", "major", "Repeats points from 1.1 and 1.2.", combined)

    calls = []

    async def fake_call(prompt, payload):
        calls.append(copy.deepcopy(payload))
        if "PARAGRAPH" in prompt and "REPAIRED PARAGRAPH CHECK" not in prompt:
            if len([c for c in calls if "paragraphs" in c]) == 1:
                return {"changes": {"1.3": combined}}
            return {"changes": {"1.3": distinct}}
        return {"results": []}

    with entailment.scope(ON):
        out = asyncio.run(pr.rewrite(plan, d, fake_call, {"1.3": [finding]}, {}, None, set(), [], inv))

    rewrite_calls = [c for c in calls if "paragraphs" in c]
    assert len(rewrite_calls) >= 2
    rejected_msg = rewrite_calls[1]["paragraphs"]["1.3"].get("previousAttemptRejected", "")
    assert "across other paragraphs in this section" in rejected_msg
    assert out["1.3"] == distinct


def test_m56_registry_author_and_reference_text_hygiene():
    from portal.pdf_engine import research_ledger as rl

    # Honorifics stripped from family/name/given; ALL-CAPS surnames title-cased; valid counterexamples kept.
    assert rl.registry_author({"given": "Anita", "family": "Iyer"}) == "Iyer"
    assert rl.registry_author({"given": "Dr. Meera", "family": "S"}) == "Meera S"
    assert rl.registry_author({"given": "Tore", "family": "HELSTRUP"}) == "Helstrup"
    assert rl.registry_author({"name": "Prof. K. DIXIT"}) == "K. Dixit"
    assert rl.registry_author({"name": "NASA"}) == "NASA"

    raw = "Dr. HELSTRUP (2024). MARINE ACOUSTICS AND IEEE SENSORS FOR CRISPR,ARRAYS?. https://doi.org/10.1000/ABC_DEF"
    cleaned = rl.clean_reference_text(raw)
    assert cleaned.startswith("Helstrup (2024).")
    assert "IEEE" in cleaned and "CRISPR" in cleaned
    assert ", Arrays?" in cleaned
    assert "?." not in cleaned
    assert "https://doi.org/10.1000/ABC_DEF" in cleaned

    bib = rl.bibliography({
        "authors": ["Sorensen"],
        "year": 2023,
        "title": '"GDPR COMPLIANCE IN CLOUD,ANALYTICS FOR SQL DATABASES',
        "url": "https://doi.org/10.1000/cloud",
    })
    assert "GDPR" in bib and "SQL" in bib
    assert "Cloud, Analytics" in bib
    assert not bib.startswith('"') and '"GDPR' not in bib


def test_m56_display_notation_powers_pi_si_note_and_url_counterexample():
    from portal.pdf_engine.display_consistency import display_notation

    url = "https://example.org/data?x=10^(-8)&pi=3.141592653589793"
    sample = (
        f"Constants h = 6.626×10^(-34) J·s, mass = 6.02×10^(-8) kg, count = 2.75×10^12, "
        f"pi = 3.141592653589793, flow = 15.657 / s. "
        f"Inputs given in prefixed or non-SI units (such as nm or eV) are substituted in SI units. {url}"
    )
    out = display_notation(sample)
    assert "10⁻³⁴" in out and "10⁻⁸" in out and "10¹²" in out
    assert "10^(-" not in out.replace(url, "")
    assert "3.1416" in out and "3.141592653589793" not in out.replace(url, "")
    assert "15.657\u00a0/\u00a0s" in out
    assert "nm or eV" not in out
    assert "coherent SI units before substitution." in out
    assert url in out


def test_m56_discipline_aware_table_titles_with_engineering_counterexample():
    from portal.pdf_engine.display_consistency import normalize_generated_display

    marine_plan = {
        "academicPlan": {"disciplines": ["marine ecology"]},
        "abstract": [],
        "body": [[
            "4. Discussion", "",
            [("table", [["Issue", "Response"], ["Drift", "Recalibrate"]], [0.4, 0.6], "Engineering Challenges and Technical Mitigations")],
        ]],
        "refs": ["Prof. DIXIT (2022). CORAL REEF ACOUSTICS. https://doi.org/10.1000/coral"],
    }
    normalize_generated_display(marine_plan)
    assert marine_plan["body"][0][2][0][3] == "Key Challenges and Practical Mitigations"
    assert marine_plan["refs"][0].startswith("Dixit (2022). Coral Reef Acoustics.")

    civil_plan = {
        "academicPlan": {"disciplines": ["civil engineering"]},
        "abstract": [],
        "body": [[
            "4. Discussion", "",
            [("table", [["Issue", "Response"], ["Load", "Brace"]], [0.4, 0.6], "Engineering Challenges and Technical Mitigations")],
        ]],
    }
    normalize_generated_display(civil_plan)
    assert civil_plan["body"][0][2][0][3] == "Engineering Challenges and Technical Mitigations"


def test_m56_analysis_chain_catches_radian_trig_prefixed_unit_mismatch():
    from portal.pdf_engine import analysis_chain as ac

    spec = {
        "type": "chain",
        "assumptions": "Steady-state balanced industrial load.",
        "inputs": {
            "pLoad": {"meaning": "Active load power", "value": 80, "unit": "kW"},
            "pfInit": {"meaning": "Initial power factor", "value": 0.75, "unit": "1"},
            "pfTarget": {"meaning": "Target power factor", "value": 0.96, "unit": "1"},
        },
        "steps": [
            {"label": "Initial phase angle", "symbol": "phiInit", "expression": "acos(pfInit)", "unit": "rad"},
            {"label": "Target phase angle", "symbol": "phiTarget", "expression": "acos(pfTarget)", "unit": "rad"},
            {"label": "Reactive compensation", "symbol": "qComp", "expression": "pLoad * (tan(phiInit) - tan(phiTarget))", "unit": "var"},
        ],
        "checks": [],
    }
    solved = ac.solve(spec)
    joined = " ".join(solved["paragraphs"])
    # Must substitute coherent 80000 W (NOT raw 80 kW) so printed arithmetic equals ~47221 var!
    assert "80000" in joined
    assert "nm or eV" not in joined
    assert "coherent SI units and substituted in SI units." in joined


def test_m56_architecture_v2_fits_long_unseen_node_labels_without_clipping():
    import pymupdf
    from reportlab.pdfgen import canvas
    from io import BytesIO
    from portal.pdf_engine.graphics import graphic

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=(500, 260))
    payload = {
        "title": "Acoustic Sonar Pipeline",
        "nodes": [
            {"id": "tx", "label": "Acoustic Transducer Unit"},
            {"id": "mem", "label": "Semi-permeable Membrane"},
            {"id": "dsp", "label": "Matched Filter Stage"},
            {"id": "out", "label": "Range Profile Output"},
        ],
        "edges": [
            {"from": "tx", "to": "mem", "type": "flow"},
            {"from": "mem", "to": "dsp", "type": "data"},
            {"from": "dsp", "to": "out", "type": "relation"},
        ],
        "legend": {"flow": "Signal Path", "data": "Echo Samples", "relation": "Output Link"},
    }
    graphic(c, "architecture", 20, 20, 460, 210, payload)
    c.save()
    doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    text = " ".join(doc[0].get_text("text").split())
    assert "Acoustic Transducer Unit" in text
    assert "Semi-permeable Membrane" in text
    assert "Signal Path" in text and "Echo Samples" in text


def test_m56_research_skips_duplicate_bare_openstax_textbook(monkeypatch):
    import asyncio
    from portal.pdf_engine import planner, research

    async def fake_cached(*args, **kwargs):
        return [{
            "text": "Ohm's law relates voltage, current, and resistance.",
            "annotations": [{
                "type": "url_citation",
                "title": "Samuel J. Ling, William Moebs, Jeff Sanny (2016). Electrical Current, in University Physics Volume 2 (OpenStax).",
                "url": "https://openstax.org/books/university-physics-volume-2/pages/9-1-electrical-current",
            }],
        }]

    async def fake_scholarly(topic, retry=False, recover=False):
        return [
            ("Resistor Networks Analysis", "https://doi.org/10.1000/rn1", "Series and parallel resistor analysis with equivalent resistance bounds."),
            ("Thermal Noise in Resistors", "https://doi.org/10.1000/rn2", "Johnson-Nyquist noise across passive resistive elements at room temperature."),
        ]

    monkeypatch.setattr(planner, "_cached_call", fake_cached)
    monkeypatch.setattr(planner, "scholarly_sources", fake_scholarly)
    monkeypatch.setattr(research, "broader_scholarly_sources", fake_scholarly)

    found, _, _ = asyncio.run(planner.discover_sources("Ohm's law and resistor networks", kind="mini"))
    titles = [t for t, _ in found]
    assert not any(t.strip() == "OpenStax, University Physics Volume 2." for t in titles)
    assert any("openstax" in t.lower() and "electrical current" in t.lower() for t in titles)


def test_phase_a_strips_spurious_feedback_loop_on_passive_circuit_and_keeps_pid():
    from portal.pdf_engine.display_consistency import normalize_generated_display

    passive_plan = {
        "title": "Passive Ladder Network Reduction",
        "generatedFor": {"input": "Series-parallel DC resistor ladder reduction"},
        "academicPlan": {"method": "Stepwise network reduction in a closed circuit using Ohm's law."},
        "abstract": [],
        "body": [[
            "3. Analysis", "",
            [
                ("p", "Current travels around the closed circuit from the DC source through the resistors to ground."),
                ("fig", "architecture", "Architecture showing feedback return path to source.", {
                    "title": "Ladder Network",
                    "nodes": [
                        {"id": "src", "label": "DC Supply"},
                        {"id": "ser", "label": "Series Stage"},
                        {"id": "par", "label": "Parallel Branch"},
                        {"id": "gnd", "label": "Ground Return"},
                    ],
                    "edges": [
                        {"from": "src", "to": "ser", "type": "power"},
                        {"from": "ser", "to": "par", "type": "flow"},
                        {"from": "par", "to": "gnd", "type": "flow"},
                        {"from": "gnd", "to": "src", "type": "feedback"},
                    ],
                }),
            ],
        ]],
    }
    normalize_generated_display(passive_plan)
    fig_block = passive_plan["body"][0][2][1]
    assert not any(e.get("type") == "feedback" for e in fig_block[3]["edges"])
    assert "feedback" not in fig_block[2].lower()

    # Valid counterexample: closed-loop PID controller keeps its feedback edge.
    pid_plan = {
        "title": "PID Temperature Controller",
        "generatedFor": {"input": "Closed-loop PID control of a thermal chamber"},
        "academicPlan": {"method": "Proportional-integral-derivative closed-loop feedback control using a thermistor sensor."},
        "abstract": [],
        "body": [[
            "3. Analysis", "",
            [
                ("p", "The measured temperature feeds back continuously to compute the error signal."),
                ("fig", "architecture", "Closed-loop feedback control architecture.", {
                    "title": "PID Loop",
                    "nodes": [
                        {"id": "ctrl", "label": "PID Controller"},
                        {"id": "heat", "label": "Heater Coil"},
                        {"id": "sens", "label": "Thermistor"},
                    ],
                    "edges": [
                        {"from": "ctrl", "to": "heat", "type": "power"},
                        {"from": "heat", "to": "sens", "type": "flow"},
                        {"from": "sens", "to": "ctrl", "type": "feedback"},
                    ],
                }),
            ],
        ]],
    }
    normalize_generated_display(pid_plan)
    pid_fig = pid_plan["body"][0][2][1]
    assert any(e.get("type") == "feedback" for e in pid_fig[3]["edges"])


def test_phase_a_display_notation_typos_preserve_urls():
    from portal.pdf_engine.display_consistency import display_notation

    text = (
        "Informational self-determination requires a accessible framework to develop development models "
        "without parasitical expenses manifolds. See https://example.org/self-determination/parasitical."
    )
    out = display_notation(text)
    assert "self-determination" in out
    assert "\u2011" not in out
    assert "an accessible" in out
    assert "develop models" in out
    assert "parasitic " in out
    assert "expenses manifold." in out
    # URLs must remain completely untouched
    assert "https://example.org/self-determination/parasitical." in out
    assert display_notation("A accessible method") == "An accessible method"


def test_phase_a_audit_allows_python_power_in_mono_and_flags_bold_in_prose():
    import pymupdf
    from reportlab.pdfgen import canvas
    from io import BytesIO
    from scripts.audit_academic_exports import raw_markup_issues

    # Case 1: valid Python exponentiation in monospace code span
    buf_code = BytesIO()
    c = canvas.Canvas(buf_code, pagesize=(400, 200))
    c.setFont("Courier", 10)
    c.drawString(40, 140, "prob = (1 - math.exp(-k * n / m)) ** k")
    c.drawString(40, 120, "x = p**2")
    c.save()
    doc = pymupdf.open(stream=buf_code.getvalue(), filetype="pdf")
    assert raw_markup_issues(doc[0]) == []

    # Case 2: stray markdown ** in prose MUST still be flagged
    buf_prose = BytesIO()
    c = canvas.Canvas(buf_prose, pagesize=(400, 200))
    c.setFont("Helvetica", 10)
    c.drawString(40, 140, "This is **bold** markdown text.")
    c.save()
    doc2 = pymupdf.open(stream=buf_prose.getvalue(), filetype="pdf")
    assert raw_markup_issues(doc2[0]) == ["**", "**"]


def test_phase_a_superscript_minus_roundtrip_and_rich_sup_guard():
    import pymupdf
    from io import BytesIO
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import ParagraphStyle
    from portal.pdf_engine import quality_gate as qg, report as rep
    from portal.pdf_engine.display_consistency import display_notation

    raw = "Planck constant h = 6.6261×10^(-34) J·s and rate k = 2.5×10^(-8) s⁻¹."
    rich = display_notation(raw)
    assert "10⁻³⁴" in rich and "10⁻⁸" in rich
    # Table-cell mode keeps ASCII caret form so self.txt() never hits missing U+207B/U+2070 glyphs.
    assert display_notation("10^(-8)", rich_sup=False) == "10^(-8)"

    # Round-trip through _rich_math_html + Liberation Serif matches quality_gate._norm_key
    rep.require_glyphs(rep._strip_sub_sup_for_glyphs(rich), "Ser")
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=(500, 120))
    para = Paragraph(rep._rich_math_html(rich), ParagraphStyle("t", fontName="Ser", fontSize=11, leading=15))
    _, h = para.wrap(440, 100)
    para.drawOn(c, 30, 80 - h)
    c.save()
    doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    extracted = doc[0].get_text()
    assert qg._norm_key(rich) in qg._norm_key(extracted)


def test_phase_b_coherent_preserves_nm_for_moments_and_joule_for_energy():
    from portal.pdf_engine import analysis_chain as ac

    # Unseen cantilever beam bending moment in kN*m -> coherent SI must be N·m (not J)
    beam_spec = {
        "type": "chain",
        "assumptions": "Linear elastic cantilever beam under tip point load.",
        "inputs": {
            "P": {"meaning": "Tip point load", "value": 12, "unit": "kN"},
            "L": {"meaning": "Cantilever span", "value": 2.5, "unit": "m"},
        },
        "steps": [
            {"label": "Root bending moment", "symbol": "Mroot", "expression": "P * L", "unit": "kN*m"},
        ],
        "checks": [],
    }
    solved = ac.solve(beam_spec)
    joined = " ".join(solved["paragraphs"])
    assert "N·m" in joined
    assert "30000 J" not in joined

    # Direct _coherent check: torque stays N·m, photon/capacitor energy stays J
    q_torque = ac.registry().Quantity(45, "N*m")
    assert ac._coherent(q_torque, "N*m", "shaft torque") == (45.0, "N·m")
    q_energy = ac.registry().Quantity(2.0, "eV")
    mag_j, unit_j = ac._coherent(q_energy, "eV", "photon energy")
    assert unit_j == "J" and abs(mag_j - 3.204353e-19) < 1e-22

    # LLM-declared unit="J" on flexural strength renders as N·m; kinetic energy stays J
    mixed_spec = {
        "type": "chain",
        "assumptions": "Illustrative beam and moving mass.",
        "inputs": {
            "F": {"meaning": "Force", "value": 100, "unit": "N"},
            "d": {"meaning": "Lever arm", "value": 2, "unit": "m"},
        },
        "steps": [
            {"label": "Nominal flexural strength", "symbol": "Mn", "expression": "F * d", "unit": "J"},
            {"label": "Kinetic energy", "symbol": "Ek", "expression": "F * d", "unit": "J"},
        ],
        "checks": [],
    }
    mixed_text = " ".join(ac.solve(mixed_spec)["paragraphs"])
    assert "Mn = F × d = 100 × 2 = 200 N·m." in mixed_text
    assert "Ek = F × d = 100 × 2 = 200 J." in mixed_text


def test_phase_b_prompts_and_reference_url_spacing():
    from portal.pdf_engine import analysis_validity, code_evidence, independent_review
    from portal.pdf_engine.research_ledger import clean_reference_text

    assert "explicitly requested output" in analysis_validity.METHOD_PROMPT
    assert "stress-block depth" in analysis_validity.METHOD_PROMPT
    assert "empty inputs" in code_evidence.SANDBOX_RULES
    assert "amortized" in independent_review.TECHNICAL_PROMPT
    assert "empty input" in independent_review.TECHNICAL_PROMPT

    fixed = clean_reference_text(
        "Baggini, Ricciardelli (2025). Are Item Order and Serial Position Different Processes?https://doi.org/10.3390/brainsci15111179"
    )
    assert "Processes? https://doi.org/10.3390/brainsci15111179" in fixed
    # Valid spaced reference remains unchanged
    clean = "Helstrup (1984). Serial position phenomena. https://doi.org/10.1111/j.1467-9450.1984.tb01006.x"
    assert clean_reference_text(clean) == clean


def test_aci_ductility_check_rejects_stress_block_depth_ratio_0375():
    import pytest
    from portal.pdf_engine import analysis_chain as ac

    base_inputs = {
        "As": {"meaning": "Steel area", "value": 900, "unit": "mm^2"},
        "fy": {"meaning": "Yield strength", "value": 420, "unit": "MPa"},
        "fc": {"meaning": "Concrete strength", "value": 28, "unit": "MPa"},
        "b": {"meaning": "Beam width", "value": 300, "unit": "mm"},
        "d": {"meaning": "Effective depth", "value": 500, "unit": "mm"},
        "beta1": {"meaning": "Stress-block factor", "value": 0.85, "unit": "1"},
    }
    wrong = {
        "type": "chain",
        "assumptions": "Singly reinforced rectangular beam.",
        "inputs": base_inputs,
        "steps": [
            {"label": "Whitney stress block depth", "symbol": "a", "expression": "(As * fy) / (0.85 * fc * b)", "unit": "mm"},
        ],
        "checks": [{"label": "Ductility limit", "left": "a / d", "relation": "<=", "right": 0.375}],
    }
    with pytest.raises(ValueError, match="neutral-axis depth ratio c / d"):
        ac.solve(wrong)

    # Valid counterexample: compute neutral-axis depth c = a / beta1 and check c / d <= 0.375
    valid = {
        "type": "chain",
        "assumptions": "Singly reinforced rectangular beam.",
        "inputs": base_inputs,
        "steps": [
            {"label": "Whitney stress block depth", "symbol": "a", "expression": "(As * fy) / (0.85 * fc * b)", "unit": "mm"},
            {"label": "Neutral-axis depth", "symbol": "c", "expression": "a / beta1", "unit": "mm"},
        ],
        "checks": [{"label": "Tension-controlled ductility limit", "left": "c / d", "relation": "<=", "right": 0.375}],
    }
    out = ac.solve(valid)
    assert any("c / d ≤ 0.375" in p for p in out["paragraphs"])


def test_offline_dedup_adjacent_sentences_and_continued_headings():
    from portal.pdf_engine.display_consistency import normalize_generated_display

    dup_sent = "Prefix-free binary codes guarantee unambiguous sequential decoding without delimiters."
    plan = {
        "title": "Adaptive Wavelet Compression",
        "abstract": [],
        "body": [
            [
                "7. Results & Benefits", "",
                [
                    ("h", "7.1 Results"),
                    ("p", f"{dup_sent} {dup_sent} Bitrate drops linearly under smooth signals."),
                    ("h", "7.2 Benefits"),
                    ("p", "Decoder state stays bounded across streaming frames."),
                ],
            ],
            [
                "7. Results & Benefits (continued)", "",
                [
                    ("h", "7.1 Results"),
                    ("p", "Continued numerical sensitivity shows smooth error decay."),
                    ("h", "7.2 Benefits"),
                    ("p", "Memory footprint remains constant for fixed window width."),
                    ("h", "7.3 Deployment Notes"),
                    ("p", "Streaming encoders require deterministic ring buffers."),
                ],
            ],
        ],
    }
    normalize_generated_display(plan)
    p0 = plan["body"][0][2][1][1]
    assert p0.count(dup_sent) == 1
    assert "Bitrate drops linearly" in p0
    # Continued page drops repeated 7.1/7.2 while keeping distinct 7.3 heading
    cont_heads = [b[1] for b in plan["body"][1][2] if b[0] == "h"]
    assert cont_heads == ["7.3 Deployment Notes"]
    # Non-duplicate headings on first page stay intact
    first_heads = [b[1] for b in plan["body"][0][2] if b[0] == "h"]
    assert first_heads == ["7.1 Results", "7.2 Benefits"]





