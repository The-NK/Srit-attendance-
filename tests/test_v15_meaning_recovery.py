"""Meaning-based support, foundational evidence, sensitivity, diagram semantics, tiered routing and auditing."""

import asyncio
import copy

import httpx
import pytest

from portal import model_tiers as mt
from portal.gemini_router import MODELS, Router
from portal.pdf_engine import (academic_plan, analysis_chain, background_sources as bg, diagram_semantics as ds, entailment, evidence, independent_review as review,
                               paragraph_repair as pr, planner, research_expansion as rx, substance_audit as sa)
from tests import test_v15_research_expansion as research
from tests.test_router_capacity import daily, run, scripted, status
from tests.test_v15_effect_claims import SPRING
from tests.test_v15_grounded_repair import answer, job
from tests.test_v15_paragraph_repair import COPIED, D, REWORDED, chain, official, plan_for, sources

ON = {"entailment": entailment.VERSION}


def judge(bad=(), calls=None):
    """A scripted judge that rejects claims containing any word in ``bad``."""
    async def call(prompt, payload):
        assert prompt == entailment.PROMPT
        if calls is not None:
            calls.append(payload)
        return {"results": [
            dict(id=c["id"], supported=not any(w in c["claim"] for w in bad), evidence=[1],
                 reason="The source states the opposite direction.") for c in payload["claims"]]}
    return call


def src(passage, url="https://doi.org/10.1234/z"):
    return {"1": dict(title="Source", url=url, passage=passage, metadataStatus="verified",
                      evidenceScope="abstract only")}


# ---------------------------------------------------------------- entailment

@pytest.mark.parametrize("passage, faithful, reversed_", [
    ("Raising interest rates reduced household borrowing across the surveyed provinces.",
     "Families in the studied regions took on fewer loans after credit became dearer [1].",
     "Raising interest rates increased household borrowing across the surveyed provinces [1]."),
    ("Cooling the reactor slowed the decomposition of the catalyst in every trial.",
     "Lower temperatures made the catalyst break down more gradually in all runs [1].",
     "Cooling the reactor increased the decomposition of the catalyst in every trial [1]."),
])
def test_meaning_decides_support_instead_of_shared_words(passage, faithful, reversed_):
    s = src(passage)
    assert review.supporting_passage_quote(reversed_, s["1"])  # Word overlap accepts the reversal.
    with entailment.scope(ON):
        asyncio.run(entailment.judge([faithful, reversed_], s, judge(["increased"])))
        assert review.supporting_passage_quote(faithful, s["1"]) == passage
        assert review.quote_supports_claim(faithful, passage, s["1"])
        assert not review.supporting_passage_quote(reversed_, s["1"])
        assert not review.quote_supports_claim(reversed_, passage, s["1"])
        assert "opposite direction" in review._claim_scope_issue(reversed_, s, False, None, "")[1]
        # A reviewer quoting part of the sentence gets the same verdict.
        assert entailment.verdict(" ".join(faithful.split()[:7]), s["1"])["ok"]
    assert entailment.verdict(faithful, s["1"]) is None


def test_numbers_must_appear_in_the_supporting_sentences():
    s = src("Output at the northern mill rose by 1,200 tonnes after the overhaul. Wages were unchanged.")
    good = "After the overhaul the northern mill produced 1200 tonnes more [1]."
    bad = "After the overhaul the northern mill produced 2700 tonnes more [1]."
    with entailment.scope(ON):
        asyncio.run(entailment.judge([good, bad], s, judge()))
        assert entailment.verdict(good, s["1"])["ok"] and not entailment.verdict(bad, s["1"])["ok"]


def test_verdicts_are_saved_and_reused():
    calls = []
    with job() as saved:
        for _ in range(2):
            with entailment.scope(ON):
                asyncio.run(entailment.judge([REWORDED], sources(), judge(calls=calls)))
        assert saved.get(entailment.SAVED)
    assert len(calls) == 1


def test_omitted_claim_is_judged_again_on_its_own():
    calls = []

    async def call(prompt, payload):
        calls.append([claim["id"] for claim in payload["claims"]])
        rows = []
        for claim in payload["claims"]:
            if len(calls) <= 2 and "Cooling" in claim["claim"]:
                continue
            sentence = 2 if "Cooling" in claim["claim"] or "catalyst" in claim["claim"] else 1
            evidence = ["2"] if sentence == 2 else [1]
            rows.append(dict(id=claim["id"], supported=True, evidence=evidence, reason=""))
        return {"results": rows}

    faithful = "Families in the studied regions took on fewer loans after credit became dearer [1]."
    other = "Cooling the reactor slowed the decomposition of the catalyst in every trial [1]."
    s = src(
        "Raising interest rates reduced household borrowing across the surveyed provinces. "
        "Cooling the reactor slowed the decomposition of the catalyst in every trial."
    )
    with entailment.scope(ON):
        asyncio.run(entailment.judge([faithful, other], s, call))
        assert entailment.verdict(faithful, s["1"])["ok"]
        assert entailment.verdict(other, s["1"])["ok"]
    assert len(calls) >= 3
    assert any(len(ids) == 1 for ids in calls)


@pytest.mark.parametrize("reply", [None, {"results": "x"}, {"results": [{"id": "c0", "supported": "yes"}]},
                                   {"results": [{"id": "c0", "supported": True, "evidence": [99]}]}])
def test_incomplete_judgement_fails_closed(reply):
    async def call(prompt, payload):
        return reply
    with entailment.scope(ON), pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(entailment.judge([REWORDED], sources(), call))


def test_official_series_and_legacy_contracts_keep_their_checks():
    async def never(prompt, payload):
        raise AssertionError("not judged")
    with entailment.scope(ON):
        asyncio.run(entailment.judge(["In 1990, forest area in Peru was 60.5% of land area [1]."], official(), never))
    with entailment.scope({"coherence": 1}):
        asyncio.run(entailment.judge([REWORDED], sources(), never))


def test_each_sentence_keeps_its_citation():
    text = "Shelter protects seedlings [1]. Cooperatives guard them [1]."
    assert planner._sanitize_citations(text, 2).count("[1]") == 1
    token = evidence.active.set(dict(ON))
    try:
        assert planner._sanitize_citations(text, 2).count("[1]") == 2
    finally:
        evidence.active.reset(token)


# ---------------------------------------------------------------- repair and substance

def test_meaning_prompts_drop_the_shared_word_rule():
    assert "keepTerms" not in pr.MEANING_REWRITE_PROMPT and "keepTerms" not in pr.MEANING_BALANCE_RULES
    assert "keep terms" not in pr.MEANING_WRITING_RULES
    rows = [dict(id="0.0", requirement="Body", heading="Seedlings", objective="Seedlings", sources=[1], example="")]
    given = pr.allocate({"sections": rows}, {"entries": research_rows()}, meaning=True)
    assert given["0.0"] and not any("keep terms" in x for x in given["0.0"])


def research_rows():
    return [dict(s, citation=int(n)) for n, s in sources().items()]


def engine(rewrite, defects=(), bad=(), unfaithful=()):
    async def call(prompt, payload):
        if prompt == entailment.PROMPT:
            return await judge(bad)(prompt, payload)
        if prompt == pr.SUBSTANCE_PROMPT:
            return {"defects": list(defects(payload) if callable(defects) else defects)}
        if prompt == pr.MEANING_REWRITE_PROMPT:
            return {"changes": {k: rewrite(row) for k, row in payload["paragraphs"].items()}}
        if prompt == review.REPAIR_PROMPT:
            blocks = payload.get("blocks") or {}
            return {"changes": {
                k: rewrite({"paragraph": value if isinstance(value, str) else str(value)})
                for k, value in blocks.items()
            }}
        if prompt == pr.FIDELITY_PROMPT:
            return {"results": [dict(id=s["id"], correct=not any(w in s["text"] for w in unfaithful),
                                     reason="It distorts the source.") for s in payload["statements"]]}
        return answer(payload)
    return call


GOOD = REWORDED + " Sheltered ground is therefore the safer choice for a first planting."


def test_review_repairs_a_distortion_found_by_meaning():
    wrong = "Along the outer estuary, seedlings on sheltered tidal mudflats survive monsoon storms less often than those exposed to open waves [1]."
    seen = []
    with job():
        plan, result = asyncio.run(review.enforce(
            plan_for(wrong, **ON), D, engine(lambda row: seen.append(row) or GOOD, bad=["less often"]), grounded=True))
    assert result["status"] == "passed" and plan["body"][0][2][1][1] == GOOD
    assert "keepTerms" not in seen[0]["sourceMaterial"][0]


def test_repeated_failure_changes_strategy_and_never_installs_distortion():
    seen = []
    bad = REWORDED + " Sheltered ground therefore guarantees a full harvest every year."
    plan = plan_for(COPIED, **ON)
    inv = review.sections(plan, "caseStudy")
    f = pr.findings(plan, D, inv, sources(), None, set())
    with entailment.scope(ON):
        out = asyncio.run(pr.rewrite(plan, D, engine(lambda row: seen.append(dict(row)) or bad,
                                                     unfaithful=["guarantees"]),
                                     {"1.1": f}, sources(), None, set(), [], inv))
    assert out == {}
    assert seen[2]["strategy"] == "rebuild" and "previousAttempt" not in seen[2]


def test_substance_review_ignores_out_of_scope_defects():
    plan = plan_for(GOOD, **ON)
    rows = [dict(block="1.1", kind="empty", evidence="", reason="The paragraph says nothing specific."),
            dict(block="3.1", kind="repetition", evidence="", reason="Restates the body."),
            dict(block="2.1", kind="diagram", evidence="", reason="Not a figure."),
            dict(block="9.9", kind="empty", evidence="", reason="Unknown."),
            dict(block="2.1", kind="style", evidence="", reason="Dull.")]
    call = engine(None, rows)
    found = asyncio.run(pr.substance_findings(plan, D, call, set(), None))
    assert [(f["block"], f["category"]) for f in found] == [("1.1", "incoherent paragraph")]
    assert not asyncio.run(pr.substance_findings(plan, D, call, {"1.1"}, None))
    assert not asyncio.run(pr.substance_findings(plan, D, call, set(), None, only={"2.1"}))

    async def broken(prompt, payload):
        return {}
    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(pr.substance_findings(plan, D, broken, set(), None))


def test_unresolved_substance_defect_blocks_acceptance():
    defect = dict(block="1.1", kind="empty", evidence="", reason="The paragraph says nothing specific.")
    with job(), pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(review.enforce(plan_for(GOOD, **ON), D, engine(lambda row: row["paragraph"], [defect]),
                                   grounded=True))


# ---------------------------------------------------------------- sensitivity

def test_sensitivity_is_recomputed_by_the_server():
    spec = dict(copy.deepcopy(SPRING), sensitivity={"output": "fn", "inputs": ["kS", "mS", "F", "nope"]})
    out = analysis_chain.solve(spec)
    assert {r["input"]: r["percent"] for r in out["sensitivity"]} == {"kS": 4.9, "mS": -4.7}
    assert "increases it by 4.9%" in out["paragraphs"][-1] and "4.7%" in analysis_chain.evidence_text(out)
    assert analysis_chain.has_sensitivity(out) and not analysis_chain.has_sensitivity(analysis_chain.solve(SPRING))
    assert "sensitivity" not in analysis_chain.solve(SPRING)


def test_sensitivity_skips_fixed_inputs_and_invalid_cases():
    spec = chain({"g": (3, "calibration constant"), "c": (5, "fare per passenger"), "k": (80, "daily trips")},
                 [("r", "Revenue", "c * k"), ("s", "Surplus", "r - 50 * g")])
    spec["sensitivity"] = {"output": "r", "inputs": ["g", "c"]}
    assert [r["input"] for r in analysis_chain.solve(spec)["sensitivity"]] == ["c"]
    spec["checks"] = [{"left": "r", "relation": "<=", "right": 420, "label": "Revenue cap"}]
    assert "sensitivity" not in analysis_chain.solve(spec)
    spec["sensitivity"] = {"output": ["r"], "inputs": "c"}
    assert "sensitivity" not in analysis_chain.solve(spec)


# ---------------------------------------------------------------- diagrams

def graph(labels, kind="data"):
    nodes = [{"id": f"n{i}", "label": x} for i, x in enumerate(labels)]
    edges = [{"from": f"n{i}", "to": f"n{i + 1}", "type": kind} for i in range(len(labels) - 1)]
    return {"nodes": nodes, "edges": edges + [{"from": f"n{len(labels) - 1}", "to": "n0", "type": "feedback"}]}


@pytest.mark.parametrize("subject, method, prose, ok", [
    ("Motor speed regulation", "Closed-loop control of speed", "", True),
    ("Blood glucose", "Describe insulin release", "Negative feedback restores the glucose level.", True),
    ("Root finding", "Iterate until convergence", "", True),
    ("Traffic signals", "Fixed-time signal plan", "Adaptive systems use feedback.", False),
    ("Sediment transport", "Trace pathways", "Unlike feedback systems, sediment moves downstream.", False),
    ("Brewing", "Describe the stages", "Malt is mashed and then boiled.", False),
])
def test_feedback_needs_a_loop_in_the_method(subject, method, prose, ok):
    data = graph(["Feed stage", "Middle stage", "Final stage"])
    out, removed = ds.correct_edges(data, subject, method, prose)
    assert removed is not ok and any(e["type"] == "feedback" for e in out["edges"]) is ok
    assert data["edges"][-1]["type"] == "feedback"


def test_structural_links_carry_load_and_captions_follow():
    out, _ = ds.correct_edges(graph(["Roof slab", "Steel column", "Footing"], "flow"), "Frames", "", "")
    assert out["edges"][0]["type"] == "load"
    out, _ = ds.correct_edges(graph(["Water tank", "Steel column", "Footing"], "flow"), "Tanks", "", "")
    assert out["edges"][0]["type"] == "flow"
    assert "feedback" not in ds.caption_without_loop("A feedback loop links the parts.", out)
    assert ds.caption_without_loop("Loads pass to the footing.", out) == "Loads pass to the footing."
    assert ds.label_issue(["Input", "Mashing"]) and not ds.label_issue(["Mashing", "Boiling"])


# ---------------------------------------------------------------- research

PROSE = [
    "Municipal councils in coastal towns organised drainage through ward committees elected by residents.",
    "Landlords paid a levy that financed the upkeep of public latrines near the central markets.",
    "Inspectors visited compounds each quarter and recorded whether refuse was stored safely away from wells.",
    "Tenants formed associations to bargain with officials over the timing of waste collection rounds.",
    "Engineers preferred lined channels because earthen drains collapsed during the long rainy season.",
    "Schools taught hygiene alongside arithmetic, and teachers reported outbreaks to district health officers.",
    "Market traders contributed labour on Saturdays to clear gutters before the heaviest storms arrived.",
    "Inland villages relied on shallow pits that contaminated groundwater when settlements grew denser.",
    "Colonial ordinances separated European quarters from African neighbourhoods in the name of public health.",
    "After independence, national ministries transferred responsibility for refuse disposal to elected assemblies.",
    "Private contractors entered the sector when municipal budgets could no longer cover vehicle repairs.",
    "Women carried most of the burden of fetching water and disposing of household waste in crowded wards.",
    "Tariffs based on property values raised more revenue than flat charges levied on every dwelling.",
    "Composting schemes turned organic refuse into fertiliser sold to farmers on the urban fringe.",
    "Informal collectors recovered plastics and metals that formal services had left in open dumps.",
    "Flood maps guided planners who chose where new sewers would protect the largest number of homes.",
    "Training programmes for masons spread the use of ventilated pits suited to sandy coastal soils.",
]


def library(request):
    url, q = str(request.url), request.url.params
    body = "\n".join(a + " " + b for a, b in zip(PROSE[::2], PROSE[1::2]))
    if url.endswith("release.json"):
        return httpx.Response(200, json={"archiveUrl": "/apps/archive/1", "books": {"b1": {"defaultVersion": "v1"}}})
    if "/cms/" in url:
        return httpx.Response(200, json={"items": [{"title": "Introduction to Sociology 3e", "cnx_id": "b1",
            "publish_date": "2021-06-03", "authors": [{"value": {"name": "Tonja Conerly, San Jacinto", "senior_author": True}}]}]})
    if url.endswith("b1@v1.json"):
        return httpx.Response(200, json={"slug": "sociology", "tree": {"title": "Book", "contents": [
            {"title": "20 Population", "contents": [{"id": "p1@", "slug": "20-2-urbanization",
             "title": "20.2 Urbanization", "toc_target_type": "numbered-section"}]}]}})
    if url.endswith(":p1.json"):
        return httpx.Response(200, json={"content": "".join(f"<p>{p}</p>" for p in PROSE) + "<figure><p>Hidden.</p></figure>"})
    if "wikipedia" in url:
        page = {"title": "Sanitation", "extract": (body + "\n") * 3, "revisions": [{"timestamp": "2026-01-01"}]}
        if q["prop"] == "extlinks":
            page = {"extlinks": [{"url": "https://doi.org/10.1234/a"}, {"url": "https://example.com"}]}
        return httpx.Response(200, json={"query": {"pages": [page]}})
    return research.handler(request)


def fetch(fn, *args):
    bg._cache.clear()

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(library)) as client:
            return await fn(client, *args)
    return asyncio.run(go())


CHOICE = {"book": "Introduction to Sociology 3e", "section": "urbanization"}


def test_textbook_sections_become_evidence():
    [e] = fetch(bg.textbook, CHOICE, research.TOPIC)
    assert e["type"] == bg.TEXTBOOK_TYPE and e["authors"] == ["Tonja Conerly"] and e["year"] == 2021
    assert e["url"] == "https://openstax.org/books/sociology/pages/20-2-urbanization"
    assert fetch(bg.textbook, {"book": "Unlisted", "section": "x"}, "") == []
    assert fetch(bg.textbook, dict(CHOICE, section="quantum"), "") == []
    assert fetch(bg.textbook, "nonsense", "") == []
    assert not bg.section_matches("artificial intelligence", "8.5 Data Warehousing, Data Lakes, and Business Intelligence")
    assert not bg.section_matches("autonomous systems", "6.5 File Systems")
    assert not bg.section_matches("intelligent agents", "13.4 Towards Intelligent Autonomous Networked Super Systems")
    assert bg.section_matches("urbanization", "20.2 Urbanization", "20 Population")


def test_background_passages_keep_context_and_drop_unusable_text():
    text = bg.passages([" ".join([PROSE[0], "They met every month in the town hall near the harbour.",
                                  "Coverage reached 45% of households in the district.",
                                  "Imagine that you live in a crowded coastal town.", PROSE[1]])], "drainage")
    assert "They met every month" in text and "45%" not in text and "Imagine" not in text
    assert bg.passages(["However, the councils refused to fund the new drains."], "drains") == ""
    assert "Hidden" not in " ".join(bg.textbook_paragraphs("<p>Kept text.</p><figure><p>Hidden.</p></figure>"))


def test_overviews_lead_to_cited_works_and_are_cited_only_on_request(monkeypatch):
    monkeypatch.delenv("SRIT_REFERENCE_OVERVIEWS", raising=False)
    assert fetch(bg.overview, "Sanitation", research.TOPIC) == (None, ["10.1234/a"])
    monkeypatch.setenv("SRIT_REFERENCE_OVERVIEWS", "1")
    entry, dois = fetch(bg.overview, "Sanitation", research.TOPIC)
    assert entry["type"] == bg.OVERVIEW_TYPE and dois == ["10.1234/a"]


def planned(**extra):
    async def call(prompt, payload):
        if prompt == rx.PLAN_PROMPT:
            return dict(await research.model(prompt, payload), **extra)
        if prompt == rx.SCREEN_PROMPT:
            return {"results": [dict(id=c["id"], fit="core", credible=True, aspect=c["title"])
                                for c in payload["candidates"]]}
        return await research.model(prompt, payload)
    return call


def test_expansion_admits_one_textbook(monkeypatch):
    bg._cache.clear()
    out = research.expand(planned(textbook=CHOICE, overview="Sanitation"), library)
    kinds = [e["type"] for e in out["entries"]]
    assert kinds.count(bg.TEXTBOOK_TYPE) == 1 and len(kinds) == 5 and bg.OVERVIEW_TYPE not in kinds
    bg._cache.clear()
    monkeypatch.setenv("SRIT_REFERENCE_OVERVIEWS", "1")
    out = research.expand(planned(overview="Sanitation"), library)
    assert [e["type"] for e in out["entries"]].count(bg.OVERVIEW_TYPE) == 1 and len(out["entries"]) <= 5
    bg._cache.clear()
    out = research.expand(planned(textbook=CHOICE, overview="Sanitation"))  # Services unavailable.
    assert len(out["entries"]) == 5


def test_independent_authors_and_foundational_works_come_first():
    rows = [dict(authors=[a], fit=f, n=i) for i, (a, f) in enumerate(
        [("Rao", "core"), ("Rao", "core"), ("Berg", "core"), ("Li", "supporting")])]
    assert [r["n"] for r in rx.diversify(rows)] == [0, 2, 1, 3]
    base = dict(abstract="Pumps move water.", cited=20, venue="J", url="https://doi.org/10.1234/p", title="Pumps")
    assert rx.rank(dict(base, foundational=True), "pumps") > rx.rank(base, "pumps")


# ---------------------------------------------------------------- routing

CAPABLE = [m for m in MODELS if not mt.is_light(m)]
LIGHT = [m for m in MODELS if mt.is_light(m)]


def route(router, prompt, post, keys=("synthetic-a",)):
    with mt.scope(prompt):
        return asyncio.run(run(router, list(keys), post))


def test_stages_go_to_suitable_models(monkeypatch):
    monkeypatch.delenv("SRIT_REQUIRE_CAPABLE_MODELS", raising=False)
    mt.reset()
    post, _ = scripted({})
    assert route(Router(), entailment.PROMPT, post)[2] == CAPABLE[0]
    assert route(Router(), rx.PLAN_PROMPT, post)[2] == LIGHT[0]
    assert mt.classify("anything else") == ("other", mt.CAPABLE)
    assert mt.classify(pr.SUBSTANCE_PROMPT)[1] == mt.classify(rx.SCREEN_PROMPT)[1] == mt.CAPABLE
    used = mt.usage()
    assert used["entailment-check"]["succeeded"] == 1 and used["research-plan"]["models"] == {LIGHT[0]: 1}
    assert mt.tier() is None and mt.budget() == (25.0, 60.0)


def test_fallback_to_light_models_only_outside_strict_mode(monkeypatch):
    monkeypatch.delenv("SRIT_REQUIRE_CAPABLE_MODELS", raising=False)
    post, _ = scripted({m: daily for m in CAPABLE})
    assert route(Router(), entailment.PROMPT, post)[2] in LIGHT
    post, _ = scripted({m: (lambda: status(503)) for m in CAPABLE})
    assert route(Router(), entailment.PROMPT, post)[2] in LIGHT
    monkeypatch.setenv("SRIT_REQUIRE_CAPABLE_MODELS", "1")
    router = Router()
    post, calls = scripted({m: daily for m in CAPABLE})
    assert route(router, entailment.PROMPT, post)[0].status_code == 429
    assert not any(m in LIGHT for m, _ in calls)
    with mt.scope(entailment.PROMPT):
        assert router.daily_exhausted(["synthetic-a"])


def test_tiered_routing_reaches_a_late_key():
    keys = [f"synthetic-{i}" for i in range(12)]
    post, _ = scripted({(CAPABLE[0], k): daily for k in keys[:10]})
    _, _, model, key = route(Router(), entailment.PROMPT, post, keys)
    assert (model, key) == (CAPABLE[0], keys[10])


# ---------------------------------------------------------------- scorecard

def report(*sections, title="Harbour dredging"):
    return {"title": title, "body": [[h, "", [["h", h], ["p", t]]] for h, t in sections]}


POINT = "Regular dredging of the outer channel keeps fishing harbours open through severe winter storms."


OTHER = "Displaced silt smothers seagrass meadows downstream of disposal grounds near oyster farms."


def test_audit_detects_restated_and_empty_prose():
    weak = report(("Practice", POINT + " This underscores the importance of careful planning."),
                  ("Effects", POINT.replace("Regular", "Frequent") + " " + OTHER), ("Costs", OTHER.replace("Displaced", "Shifted") + " Dredging plays a crucial role in ports."))
    assert len(sa.audit(weak)["technical_depth"]) == 2
    sound = report(("Practice", POINT), ("Effects", "Displaced silt smothers seagrass meadows downstream of disposal grounds."),
                   ("Conclusion", POINT))
    assert sa.audit(sound) == {}


def test_audit_detects_role_diagram_copy_and_model_flaws():
    plan = report(("Benefits", "Volunteers count seedlings on each plot in March."), ("Planting", COPIED))
    plan["body"][0][2].append(["fig", "architecture", "Seedling handling stages", graph(["Nursery", "Creek", "Plot"])])
    bad = chain({"a": (3, "hits"), "b": (2, "trials")}, [("p", "Probability of a hit", "a / b"), ("q", "Half share", "p / 2")])
    found = sa.audit(plan, {"researchLedger": research_rows(), "analysisSpec": bad})
    assert set(found) == {"academic_presentation", "diagrams_and_charts", "research_and_references", "numerical_accuracy"}


def test_scorecard_applies_the_audit():
    import io
    from reportlab.pdfgen.canvas import Canvas
    from portal.pdf_engine.scorecard import assess

    out = io.BytesIO()
    c = Canvas(out)
    c.drawString(72, 720, "Text.")
    c.save()
    layout = dict(ok=True, pages=1, errors=[], warnings=[], bodyPages=[], page_metrics=[])
    filler = " This underscores the importance of careful planning."
    a = report(("Practice", POINT), ("Effects", "Displaced silt smothers seagrass meadows downstream."))
    b = report(("Practice", POINT + filler), ("Effects", "Displaced silt smothers seagrass meadows downstream." + filler))
    score = [assess(out.getvalue(), kind="seminar", plan=p, audit=layout)["scores"]["technical_depth"] for p in (a, b)]
    assert score[1] < score[0]
