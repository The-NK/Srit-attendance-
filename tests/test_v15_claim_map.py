"""Preflight DEPMAP: the claim dependency map in review, repair and both exports."""

import copy
import io
import json
import zipfile

import pymupdf
import pytest

from portal.pdf_engine import (claim_export, claim_export_check as check, claim_map, claim_tracker,
                               evidence, finding_ledger as fl, independent_review as review,
                               paired_export, publication, reliability)
from scripts import bench_critical_path as bench
from tests.test_v15_critical_path import Transport, clean_env, enforce  # noqa: F401
from tests.test_v15_grounded_repair import job
from tests.test_v15_preflight_mutations import BODY, D, FAITHFUL, PASSAGE, analysed, chain, report, source
from tests.test_v15_systemic_reliability import marked

FIG = ["fig", "flow", "Path of rainwater.", ["Roof", "Gutter", "Cistern"]]
POINTER = "Figure 1 shows how rainwater travels from the roof into the cistern."


def reseal(plan, **changes):
    plan = copy.deepcopy(plan)
    plan["evidenceContract"] = evidence.seal(dict(evidence.trusted(plan["evidenceContract"]), **changes))
    return plan


def find(mapping, kind=None, origin=None):
    return [k for k, r in mapping["dependencies"].items()
            if (kind is None or r["kind"] == kind) and (origin is None or r.get("origin") == origin)]


def claim_with(mapping, words):
    return next(c for c, r in mapping["claims"].items() if words in r["text"])


def cited(*extra):
    return report(FAITHFUL, *extra, ledger=[source(1, PASSAGE)])


# ------------------------------------------------------------------ identity and grounding

def test_ids_survive_revision_reordering_and_renumbering():
    plan = cited(POINTER, FIG)
    first = claim_map.build(plan, D)
    cid, pid, fid = claim_with(first, "sediment"), claim_with(first, "travels"), find(first, "figure")[0]

    revised = copy.deepcopy(plan)
    revised["body"][1][2][1][1] = FAITHFUL.replace("fell after", "declined once")
    second = claim_map.build(revised, D, previous=first)
    assert "declined" in second["claims"][cid]["text"]
    assert claim_map.invalidated(first, second) == [cid]

    moved = copy.deepcopy(plan)
    moved["body"].insert(1, ["2. Site", "", [["fig", "flow", "Survey steps.", ["Walk", "Measure", "Record"]]]])
    moved["body"][2][0] = "3. Collection design"
    moved["body"][2][2][2][1] = POINTER.replace("Figure 1", "Figure 2")
    third = claim_map.build(moved, D, previous=first)
    assert third["claims"][pid]["location"] == "3.2" and third["dependencies"][fid]["label"] == "Figure 2"
    assert claim_map.invalidated(first, third) == []

    other = copy.deepcopy(plan)
    other["body"][1][2][1][1] = "Municipal tariffs shape household investment decisions in cities [1]."
    assert cid not in claim_map.build(other, D, previous=first)["claims"]


def test_links_come_from_structured_plan_data():
    plan = analysed("For example, a school roof in Mysuru collects monsoon runoff.",
                    "The proposed survey compares cistern sizing across villages.")
    plan["academicPlan"].update(
        method="Compare cistern sizing across villages using rainfall records.",
        sections=[dict(id="1.0", page=1, heading="Collection design", sources=[],
                       objective="Explain how gutters and downpipes are arranged.",
                       example="A school roof in Mysuru collecting monsoon runoff")])
    m = claim_map.build(plan, D)
    assert find(m, "assumption", "analysisSpec.assumptions")
    assert find(m, "illustrative", "academicPlan.sections.example")
    assert find(m, "proposed", "academicPlan.method")
    assert not find(m, origin="wording")
    loose = claim_map.build(report("We assume steady inflow."), D)
    assert find(loose, "assumption", "wording")


def test_each_kind_of_change_invalidates_only_its_dependents():
    spec = chain(cost={"value": 40, "unit": "INR", "meaning": "fixed fee"})
    spec["steps"].append({"symbol": "fee", "label": "Annual fee", "expression": "cost * 2", "unit": "INR"})
    plan = report(FAITHFUL, POINTER, FIG, "The harvested volume is 90 m3 each year.",
                  "The annual fee comes to 80 INR.", spec=spec, ledger=[source(1, PASSAGE)])
    first = claim_map.build(plan, D)
    src, vol, fee, ptr = (claim_with(first, w) for w in ("sediment", "harvested", "annual fee", "travels"))

    def lost(after):
        return set(claim_map.invalidated(first, claim_map.build(after, D, previous=first)))

    assert lost(plan) == set()
    assert lost(reseal(plan, researchLedger=[source(1, PASSAGE + " Later surveys agreed.")])) == {src}
    assert lost(reseal(plan, analysisSpec=dict(spec, assumptions="Half of the rainfall evaporates."))) == {vol, fee}
    step = copy.deepcopy(spec)
    step["steps"][1]["expression"] = "cost + cost"
    assert lost(reseal(plan, analysisSpec=step)) == {fee}
    drawn = copy.deepcopy(plan)
    drawn["body"][1][2][3][3] = ["Roof", "Filter", "Cistern"]
    assert lost(drawn) == {ptr}


# ------------------------------------------------------------------ production review path

class Model(bench.Model):
    """Accepts tables and can flag one once."""

    def __init__(self, plan, flagged=(), table=None):
        super().__init__(plan, flagged)
        self.table = table

    def __call__(self, prompt, payload):
        name = bench.stage(prompt)
        if name == "repair" and self.table in payload["blocks"]:
            fixed = copy.deepcopy(payload["blocks"][self.table])
            fixed["rows"][1][1] = "Sheltered valley"
            return {"changes": {self.table: fixed}}
        if name != "review":
            return super().__call__(prompt, payload)
        view = copy.deepcopy(payload)
        for s in view["sections"].values():
            s["blocks"] = {k: v for k, v in s["blocks"].items() if isinstance(v, str)}
        out = super().__call__(prompt, view)
        for sid, s in payload["sections"].items():
            if self.table in s["blocks"] and s["blocks"][self.table]["rows"][1][1] == "Open ridge":
                out["reviews"][sid].update(verdict="fail", findings=[dict(
                    block=self.table, severity="major", category="technical error", evidence="Open ridge",
                    message="The habitat named for this species is reversed.")])
        return out


@pytest.fixture
def draft(monkeypatch):
    monkeypatch.setattr(review, "deterministic", lambda *a, **k: [])
    monkeypatch.setattr(review, "validate_content", lambda p, d: p)
    plan, d = bench.fixture(13)
    return marked(plan), d


def test_map_is_persisted_with_verifiers_and_bound_to_the_approval(draft):
    plan, d = draft
    with job() as saved:
        out, result = enforce(plan, d, Transport(Model(plan)))
        held = saved.get(claim_tracker.SAVED)
    m = claim_tracker.approved(out)
    assert m and held["map"]["claims"].keys() == m["claims"].keys()
    assert result["claimMap"]["digest"] == m["digest"]
    for k in find(m, "source"):
        assert {"entailment", "claim_guards", "independent_review", "deterministic"} <= set(m["dependencies"][k]["consumedBy"])
    assert all(r["consumedBy"] for r in m["dependencies"].values())
    assert all(set(r["consumedBy"]) == set(r["dependsOn"]) for r in m["claims"].values())

    publication.seal(out, result, "o", "d")
    assert publication.sealed(out, "o", "d") and check.approved_map(out) == m
    stripped = copy.deepcopy(out)
    del stripped["independentReview"]["claimMap"]
    assert not publication.sealed(stripped, "o", "d")
    forged = copy.deepcopy(out)
    forged["independentReview"]["claimMap"]["claims"].popitem()
    assert not publication.sealed(forged, "o", "d")
    with pytest.raises(ValueError, match="signature"):
        check.approved_map(forged)
    edited = copy.deepcopy(out)
    edited["title"] = "Another title"
    with pytest.raises(ValueError, match="different content"):
        check.approved_map(edited)


def test_repair_offers_dependents_and_rereads_only_them(draft):
    plan, d = draft
    plan["body"][0][2].insert(3, ["table", [["Species", "Habitat"], ["Fern", "Open ridge"], ["Moss", "Stream bank"],
                                            ["Reed", "Marsh edge"]], [0.5, 0.5], "Habitats of species"])
    group, i = review._locate(plan, "3.1")
    group[i] = ["p", group[i][1] + " Table 1 lists the habitat of each species."]
    transport = Transport(Model(plan, table="1.3"))
    with job():
        out, result = enforce(plan, d, transport)
    (payload,) = transport.of("repair")
    assert list(payload["dependentClaims"]) == ["3.1"]
    total = len(review.sections(plan, d["kind"]))
    assert sorted(transport.reviewed()[total:]) == ["s1.0", "s3.0"]
    m = claim_tracker.approved(out)
    dependent = claim_with(m, "Table 1")
    assert result["history"][0]["claims"]["dependents"] == [dependent]
    step = m["trace"][-1]
    assert step["reread"] == ["s3.0"] and dependent in step["invalidated"] and step["reused"] > 10


def test_changed_source_rereads_dependents_and_reuses_the_rest(draft):
    plan, d = draft
    inventory = review.sections(plan, d["kind"])
    with job():
        first, _ = enforce(plan, d, Transport(Model(plan)))
        ledger = copy.deepcopy(evidence.trusted(plan["evidenceContract"])["researchLedger"])
        ledger[0]["passage"] += " " + bench.sentence(7777)
        changed = reseal(plan, researchLedger=ledger)
        again = Transport(Model(changed))
        out, result = enforce(changed, d, again)
    touched = {sid for sid, s in inventory.items() if any("[1]" in v for v in s["blocks"].values())}
    assert touched <= set(again.reviewed())
    kept = set(result["claimMap"]["reusedSections"])
    assert kept and not kept & touched and not kept & set(again.reviewed())
    before, after = claim_tracker.approved(first), claim_tracker.approved(out)
    assert before["claims"].keys() == after["claims"].keys()
    assert after["trace"][0]["step"] == "resume" and after["trace"][0]["changed"]


def test_reuse_is_refused_after_open_findings_or_a_new_scope(draft):
    plan, d = draft
    ledger = copy.deepcopy(evidence.trusted(plan["evidenceContract"])["researchLedger"])
    ledger[0]["passage"] += " " + bench.sentence(7777)
    changed = reseal(plan, researchLedger=ledger)
    with job() as saved:
        enforce(plan, d, Transport(Model(plan)))
        held = saved.get(claim_tracker.SAVED)
        saved.put(claim_tracker.SAVED, dict(held, open=True))
        _, result = enforce(changed, d, Transport(Model(changed)))
        assert result["claimMap"]["reusedSections"] == []
        saved.put(claim_tracker.SAVED, held)
        scoped = dict(changed, academicPlan={"method": "A different method."})
        _, result = enforce(scoped, d, Transport(Model(scoped)))
        assert result["claimMap"]["reusedSections"] == []


def test_changed_analysis_rereads_quantitative_sections_only():
    plan = report("The harvested volume is 90 m3 each year.", spec=chain())
    plan["body"].insert(2, ["3. Upkeep", "", [["p", "Households clear leaves from screens before each storm arrives."]]])
    inventory = review.sections(plan, D["kind"])
    passed = {sid: dict(verdict="pass", claims=[], findings=[]) for sid in inventory}

    def tracker(p):
        contract, sources, analysis = review.source_evidence(p, D)
        t = claim_tracker.start(p, D, contract, sources, analysis, fl.Ledger("b"), review.checkpoints.current.get())
        t.begin(p)
        return t
    with job(), reliability.scope(evidence.trusted(plan["evidenceContract"])), claim_tracker.scope():
        tracker(plan).record(plan, passed, [], [], set())
        t = tracker(reseal(plan, analysisSpec=dict(chain(), assumptions="Half of the rainfall evaporates.")))
        assert t.forced == {"s2.0"}
        assert claim_tracker.reused("s2.0", inventory) is None
        assert claim_tracker.reused("s3.0", inventory)["verdict"] == "pass"


# ------------------------------------------------------------------ exports

@pytest.fixture(scope="module")
def exported():
    from pathlib import Path
    from portal import report_docx, routes_assignments as routes
    from portal.pdf_engine import planner, report as pdf

    seed = json.loads((Path(__file__).parents[1] / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))
    from scripts.preflight_report_matrix import FORM
    d = routes._prepare_render_input(
        {"reportType": "caseStudy", "pinnedTemplate": seed, "draft": {**FORM, "totalPages": 6}, "files": []}, "modern")
    plan = planner.build_offline_example(d)
    plan["evidenceContract"] = evidence.seal(dict(evidence.build_contract(d), academicVersion=15))
    claims = {}
    inventory = review.sections(plan, d["kind"])
    for sid, s in inventory.items():
        claims[sid] = dict(verdict="pass", findings=[], claims=[
            dict(block=k, claim=v.split(". ")[0], basis="foundational") for k, v in s["blocks"].items() if isinstance(v, str)])
    t = claim_tracker.Tracker(plan, d, *review.source_evidence(plan, d), fl.Ledger("b"), None)
    t.record(plan, claims, [], [], set())
    plan["independentReview"] = dict(status="passed", contentHash=review.content_digest(plan))
    t.approve(plan, plan["independentReview"])
    raw = pdf.render(d, plan, template=seed), report_docx.build(d, plan, seed, "modern")
    snapshot = {"input": d, "plan": plan, "template": seed}
    pdfs, docs = paired_export.pair(snapshot, {"modern": raw[0]})
    return snapshot, raw, (pdfs["modern"], docs["modern"])


def test_exports_carry_ids_without_changing_layout(exported):
    snapshot, (pdf, docx), (pdf2, docx2) = exported
    m = check.approved_map(snapshot["plan"])
    assert len(m["claims"]) >= 5
    assert check.check(pdf2, "pdf", m) == [] and check.check(docx2, "docx", m) == []
    assert pdf2.startswith(pdf)
    with pymupdf.open(stream=pdf) as a, pymupdf.open(stream=pdf2) as b:
        assert len(a) == len(b) and a.metadata == b.metadata
        for x, y in zip(a, b):
            assert x.read_contents() == y.read_contents() and x.rect == y.rect
    with zipfile.ZipFile(io.BytesIO(docx)) as a, zipfile.ZipFile(io.BytesIO(docx2)) as b:
        assert set(b.namelist()) - set(a.namelist()) == {"docProps/custom.xml"}
        for name in a.namelist():
            if name.startswith("word/"):
                assert a.read(name) == b.read(name), name


def test_independent_check_refuses_mismatched_exports(exported, monkeypatch):
    snapshot, (pdf, docx), (pdf2, docx2) = exported
    m = check.approved_map(snapshot["plan"])
    assert check.check(pdf, "pdf", m) and check.check(docx, "docx", m)
    other = copy.deepcopy(m)
    other["claims"].popitem()
    assert "differs" in check.check(pdf2, "pdf", other)[0] and "differs" in check.check(docx2, "docx", other)[0]

    blank = pymupdf.open()
    blank.new_page().insert_text((72, 72), "An unrelated document.")
    swapped = claim_export.stamp_pdf(blank.tobytes(), claim_export.manifest(m))
    assert "approved statements" in check.check(swapped, "pdf", m)[0]

    monkeypatch.setattr(claim_export, "stamp_pdf", lambda data, text: data)
    with pytest.raises(ValueError, match="no claim map"):
        paired_export.pair(snapshot, {"modern": pdf})


# ------------------------------------------------------------------ fail closed, rewrite, CLI, audit

def test_map_failure_is_retried_then_withholds_approval(draft, monkeypatch):
    plan, d = draft
    real, calls = claim_map.build, []

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise KeyError("transient")
        return real(*a, **k)
    monkeypatch.setattr(claim_map, "build", flaky)
    with job():
        out, _ = enforce(plan, d, Transport(Model(plan)))
    assert claim_tracker.approved(out)

    def broken(*a, **k):
        raise KeyError("permanent")
    monkeypatch.setattr(claim_map, "build", broken)
    with job(), pytest.raises(review.RecoverableAcademicError, match="not approved"):
        enforce(plan, d, Transport(Model(plan)))


def test_rewrite_sees_the_claims_that_rest_on_its_paragraph(draft):
    plan, d = draft
    group, i = review._locate(plan, "1.1")
    parts = group[i][1].split(". ")
    group[i] = ["p", ". ".join([parts[0], "The colony holds 470 nesting pairs", *parts[2:]])]
    plan["body"][-1][2][0][1] += " The 470 nesting pairs need protection."
    transport = Transport(Model(plan, ["1.1", "2.1"]))
    with job():
        enforce(plan, d, transport)
    asked = {k: v for p in transport.of("rewrite") for k, v in p["paragraphs"].items()}
    assert asked["1.1"]["dependentClaims"]["statements"] == ["The 470 nesting pairs need protection."]
    assert "dependentClaims" not in asked["2.1"]


def test_one_missing_statement_is_refused(exported):
    snapshot, _, (pdf, docx) = exported
    m = check.approved_map(snapshot["plan"])
    for kind, data in (("pdf", pdf), ("docx", docx)):
        _, text = (check._read_pdf if kind == "pdf" else check._read_docx)(data)
        lost, checked = check.missing(m, text)
        assert not lost and checked >= 5
        other = copy.deepcopy(m)
        cid = next(c for c, r in other["claims"].items() if r["kind"] == "p")
        other["claims"][cid]["text"] += " and an invented ending"
        assert check.missing(other, text)[0] == [cid]


def test_stamped_pdf_keeps_its_pages_and_audit(exported):
    from portal.pdf_engine.quality_gate import audit_pdf_bytes
    from portal.pdf_engine.report import get_pdf_page_count

    snapshot, (pdf, _), (pdf2, _) = exported
    assert get_pdf_page_count(pdf2) == get_pdf_page_count(pdf) == 6
    kw = dict(expected_pages=6, kind="caseStudy", style="modern", plan=snapshot["plan"], photo_pages=0, strict_fill=True)
    before = audit_pdf_bytes(pdf, **kw)
    assert before["ok"] and audit_pdf_bytes(pdf2, **kw) == before


def test_cli_resume_stamps_its_exports(exported, tmp_path, monkeypatch):
    import asyncio
    from portal.pdf_engine import checkpoints, resume

    snapshot, (pdf, _), _ = exported
    plan = copy.deepcopy(snapshot["plan"])

    async def nothing():
        return None

    async def build(d):
        return {k: v for k, v in plan.items() if k != "independentReview"}

    async def approve(p, d, call, **kw):
        return plan, dict(plan["independentReview"])
    monkeypatch.setattr(checkpoints.db, "get_db_path", lambda: tmp_path / "t.db")
    monkeypatch.setattr(resume, "refresh_models", nothing)
    monkeypatch.setattr(resume, "build_plan_async", build)
    monkeypatch.setattr(review, "enforce", approve)
    monkeypatch.setattr(resume, "_render_binaries_sync", lambda d, p, styles, t: ({s: pdf for s in styles},))
    source, out = tmp_path / "in.json", tmp_path / "out"
    source.write_text(json.dumps({"source": "ai", "input": "x", "kind": "caseStudy", "pages": 6}))
    monkeypatch.setattr("sys.argv", ["resume", str(source), "--job-id", "cli", "--output", str(out)])
    asyncio.run(resume.main())
    m = check.approved_map(plan)
    files = list(out.iterdir())
    assert len(files) == 3 and all(check.check(f.read_bytes(), "pdf", m) == [] for f in files)