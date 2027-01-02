"""Section 9 mutation classes that tests/test_v15_preflight_mutations.py does not cover, and the full map.

Each case runs the unmutated control, one mutation refused by a production detector for its specific
reason, and a corrected control. Fixtures are synthetic.
"""

import ast
import copy
import json
import os
import re
from pathlib import Path

import pymupdf
import pytest

from portal.pdf_engine import (
    academic_plan, cache, code_boundaries, code_recovery, consistency_guards, evidence, publication,
    quality_gate,
)

ROOT = Path(__file__).resolve().parent.parent
CLASSES = ["verified number", "sign", "unit", "cited passage", "evidence scope", "reference ID", "assertion",
           "breaker reset", "table total", "arrow", "figure caption", "conclusion", "section order",
           "page boundary", "review revision", "owner association", "artifact identity"]


def test_this_module_runs_the_production_pipeline():
    assert os.environ["SRIT_ACADEMIC_PIPELINE"] == "1" and publication.required()


# ------------------------------------------------------------------ assertion

VOLUME = "def volume(area, depth):\n    return area * depth\n"


def test_assertion_mutation_is_refused():
    good = VOLUME + "assert volume(120, 0.75) == 90\nassert volume(0, 2) == 0"
    assert academic_plan.code_issue(good, None, planning=True) == ""
    bad = good.replace("== 90", "== 95")
    assert "An assertion in the code sample failed. The check compared 90.0 with 95." in \
        academic_plan.code_issue(bad, None, planning=True)
    fixed = bad.replace("volume(120, 0.75) == 95", "volume(100, 0.95) == 95")
    assert academic_plan.code_issue(fixed, None, planning=True) == ""


@pytest.mark.parametrize("bad,why", [
    ("assert volume(120, 0.75) != 90", "An assertion in the code sample failed"),
    ("assert True\nvolume(120, 0.75)", "Add an assertion that checks the result"),
    ("assert volume(120, 0.75) == volume(120, 0.75)", "every assertion still passes"),
    ("assert (volume(120, 0.75) == 95, 'wrong')", "every assertion still passes"),
])
def test_assertion_variants_are_refused(bad, why):
    assert academic_plan.code_issue(VOLUME + "assert volume(120, 0.75) == 90", None, planning=True) == ""
    assert why in academic_plan.code_issue(VOLUME + bad, None, planning=True)
    assert academic_plan.code_issue(VOLUME + "assert volume(8, 2) == 16", None, planning=True) == ""


# ------------------------------------------------------------------ breaker reset

RESET = "        st['n'] = 0 if ok else st['n']\n"
BREAKER = ("def breaker(ok, st):\n"
           "    if st['s'] == 'OPEN': return 'REJECTED'\n"
           "    if st['s'] == 'HALF':\n"
           "        st['s'] = 'CLOSED' if ok else 'OPEN'\n" + RESET +
           "        return 'RECOVERED' if ok else 'REOPENED'\n"
           "    st['n'] += 0 if ok else 1\n"
           "    if st['n'] >= 3: st['s'] = 'OPEN'; return 'OPENED'\n"
           "    return 'SUCCESS' if ok else 'FAILURE'\n"
           "st = {'s': 'CLOSED', 'n': 0}\n"
           "assert breaker(True, st) == 'SUCCESS'\n"
           "assert [breaker(False, st) for i in range(3)][-1] == 'OPENED'\n"
           "st['s'] = 'HALF'\n"
           "assert breaker(True, st) == 'RECOVERED'")
STALE = BREAKER.replace(RESET, "")
KEPT = r"needs 3 events to leave state 'CLOSED' at first, but only 1 after recovering.*history is kept"


def test_breaker_reset_mutation_is_refused():
    assert academic_plan.code_issue(BREAKER, None, planning=True) == ""
    assert re.search(KEPT, code_boundaries.boundary_issue(STALE))
    assert re.search(KEPT, academic_plan.code_issue(STALE, None, planning=True))
    fixed = academic_plan.recover_code(STALE, None)  # The production repair supplies the correction.
    assert fixed != STALE
    assert academic_plan.code_issue(fixed, None, planning=True) == ""


def test_breaker_partial_reset_is_refused():
    assert code_boundaries.boundary_issue(BREAKER) == ""
    assert "but only 2 after recovering" in code_boundaries.boundary_issue(BREAKER.replace("st['n'] = 0 if ok", "st['n'] = 1 if ok"))
    assert code_boundaries.boundary_issue(BREAKER.replace("= 0 if ok else st['n']", "= 0")) == ""


def test_float_counter_left_stale_is_refused():
    good, bad = (s.replace("'n': 0}", "'n': 0.0}") for s in (BREAKER, STALE))
    assert academic_plan.code_issue(good, None, planning=True) == ""
    assert re.search(KEPT, academic_plan.code_issue(bad, None, planning=True))
    fixed = bad.replace("st['s'] = 'CLOSED' if ok else 'OPEN'\n",
                        "st['s'] = 'CLOSED' if ok else 'OPEN'\n        st['n'] = 0.0 if ok else st['n']\n")
    assert academic_plan.code_issue(fixed, None, planning=True) == ""
    assert code_boundaries.corrected(bad)


def test_script_forced_state_with_any_name_is_examined():
    good, bad = (s.replace("'HALF'", "'READY'") for s in (BREAKER, STALE))
    assert academic_plan.code_issue(good, None, planning=True) == ""
    assert re.search(KEPT, academic_plan.code_issue(bad, None, planning=True))
    fixed = academic_plan.recover_code(bad, None)
    assert fixed != bad and academic_plan.code_issue(fixed, None, planning=True) == ""


def test_only_outside_writes_count_as_forced_states():
    tree = ast.parse(STALE)
    rec = code_boundaries._Recorder(set())
    rec.block(tree.body, {})
    assert code_recovery._forced(rec.calls, (("arg", 1), "s")) == ["HALF"]
    tree = ast.parse(STALE.replace("st['s'] = 'HALF'\nassert breaker(True, st) == 'RECOVERED'",
                                   "assert breaker(True, st) == 'REJECTED'"))
    rec = code_boundaries._Recorder(set())
    rec.block(tree.body, {})
    assert code_recovery._forced(rec.calls, (("arg", 1), "s")) == []


# ------------------------------------------------------------------ page boundary

def pdf(x=100, y=300, text="Gutters carry runoff to the cistern.", extra=False):
    with pymupdf.open() as doc:
        doc.new_page(width=595, height=842).insert_text((100, 200), "Rooftop harvesting", fontsize=12)
        doc.new_page(width=595, height=842).insert_text((x, y), text, fontsize=12)
        last = doc.new_page(width=595, height=842)
        last.insert_text((100, 200), "References", fontsize=12)
        last.insert_text((100, 230), "[1] Mehta (2020). Design of small rainwater systems.", fontsize=12)
        if extra:
            doc.new_page(width=595, height=842).insert_text((100, 300), "Surplus page", fontsize=12)
        return doc.tobytes()


def audit(binary, plan=None):
    return " || ".join(quality_gate.audit_pdf_bytes(binary, 3, kind="caseStudy", body_pages=[], plan=plan)["errors"])


def test_page_boundary_mutation_is_refused():
    assert audit(pdf()) == ""
    assert 'Page 2: text outside the printable area: "Gutters' in audit(pdf(x=500))
    assert audit(pdf(x=300, y=420)) == ""


@pytest.mark.parametrize("x,y", [(10, 300), (100, 840), (100, 8), (700, 300), (-400, 300), (100, 950)])
def test_page_boundary_variants_are_refused(x, y):
    assert audit(pdf()) == ""
    assert "Page 2: text outside the printable area" in audit(pdf(x, y))
    assert audit(pdf(x=60, y=700)) == ""


def test_content_moved_across_a_page_boundary_is_refused():
    line = "Gutters carry runoff to the cistern."
    plan = {"body": [["1. Introduction", "", [["p", line]]]], "refs": []}
    assert audit(pdf(), plan) == ""
    moved = {"body": [["1. Introduction", "", []], ["2. Design", "", [["p", line]]]], "refs": []}
    assert "Page 3: planned paragraph is missing or altered" in audit(pdf(), moved)
    assert "Page count mismatch: expected 3, got 4." in audit(pdf(extra=True), plan)
    assert audit(pdf(y=500), plan) == ""


# ------------------------------------------------------------------ owner association and artifact identity

@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "PDF_CACHE_DIR", tmp_path)

    def put(binary, owner="owner-a", draft="draft-a", word=b"PK-first"):
        return cache.store_rendered_variants(owner_id=owner, draft_id=draft, revision_hash="rev-1",
                                             template_revision=1, report_title="Harvesting",
                                             binaries={"modern": binary}, documents={"modern": word})
    return put


def load(meta, **change):
    args = dict(render_id=meta["renderId"], owner_id=meta["ownerId"], draft_id=meta["draftId"], style="modern",
                expected_revision_hash="rev-1")
    return cache.load_verified_render(**{**args, **change})


def test_owner_association_mutation_is_refused(store):
    binary = pdf()
    meta = store(binary)
    assert load(meta)[0].read_bytes() == binary
    with pytest.raises(PermissionError, match="Access denied."):
        load(meta, owner_id="owner-b")
    with pytest.raises(PermissionError, match="Access denied."):
        cache.get_or_rasterize_page_png(render_id=meta["renderId"], owner_id="owner-b", draft_id="draft-a",
                                        style="modern", page_num_1based=1)
    own = store(binary, owner="owner-b")
    assert load(own, owner_id="owner-b")[0].read_bytes() == binary


def test_owner_association_of_an_approval_is_bound():
    plan = {"evidenceContract": evidence.seal({"academicVersion": 15}),
            "independentReview": dict(status="passed", version=15, contentHash="h1", reviewedSections=3,
                                      totalSections=3, findings=[])}
    publication.seal(plan, plan["independentReview"], "owner-a", "draft-a")
    assert publication.sealed(plan, "owner-a", "draft-a")
    assert not publication.sealed(plan, "owner-b", "draft-a")
    assert not publication.sealed(plan, "owner-a", "draft-b")
    moved = copy.deepcopy(plan)
    publication.seal(moved, moved["independentReview"], "owner-b", "draft-a")
    assert publication.sealed(moved, "owner-b", "draft-a")


def test_artifact_identity_mutation_is_refused(store):
    first, second = pdf(), pdf(text="Weirs discharge surplus water.")
    meta = store(first)
    path, held = load(meta)
    assert path.read_bytes() == first
    path.write_bytes(second)
    with pytest.raises(ValueError, match="The stored PDF could not be verified."):
        load(meta)
    assert not cache.available(meta["renderId"])
    (path.parent / "modern.docx").write_bytes(b"PK-second")
    assert cache.stored_document(path.parent, held, "modern") is None
    fresh = store(second, word=b"PK-second")
    path, held = load(fresh)
    assert path.read_bytes() == second and cache.stored_document(path.parent, held, "modern") == b"PK-second"


def test_manifest_naming_another_render_is_refused(store):
    binary = pdf()
    meta, other = store(binary), store(binary, draft="draft-b")
    path, _ = load(meta)
    manifest = path.parent / "meta.json"
    manifest.write_text(json.dumps(dict(meta, renderId=other["renderId"])), encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="Rendered PDF not found or expired."):
        load(meta)
    assert not cache.available(meta["renderId"])
    manifest.write_text(json.dumps(meta), encoding="utf-8")
    assert load(meta)[1]["renderId"] == meta["renderId"]


# ------------------------------------------------------------------ regressions for surviving variants

def costs(label, total, head="Cost"):
    return [["Item", head], ["Gutters", "1200"], ["Screens", "450"], ["Cistern", "6000"], [label, total]]


@pytest.mark.parametrize("label,head", [("Total cost", "Cost"), ("Total costs:", "Cost (INR)"),
                                        ("Grand total cost", "Cost"), ("Totals", "Cost")])
def test_named_total_row_is_recomputed(label, head):
    assert consistency_guards.total_issue(costs(label, "7650", head)) == ""
    assert "adds up to 7650, but its Total row shows 7750" in consistency_guards.total_issue(costs(label, "7750", head))
    assert consistency_guards.total_issue(costs(label, "7,650", head)) == ""


@pytest.mark.parametrize("label", ["Total cost with tax", "Total dissolved solids", "Total budget"])
def test_other_total_labels_stay_unjudged(label):
    assert consistency_guards.total_issue(costs(label, "7750")) == ""


# ------------------------------------------------------------------ the map

def _defines(path, name):
    node = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    for part in name.split("."):
        node = next((n for n in ast.walk(node) if n is not node and isinstance(
            n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == part), None)
        if node is None:
            return False
    return True


def test_all_mutation_classes_are_mapped():
    rows = json.loads((ROOT / "tests/fixtures/mutation_map.json").read_text(encoding="utf-8"))
    assert sorted(r["class"] for r in rows) == sorted(CLASSES) and len(rows) == 17
    for r in rows:
        assert set(r) == {"class", "test", "detector", "expected_rejection"}
        assert all(isinstance(v, str) and v.strip() for v in r.values())
        path, name = r["test"].split("::")
        assert path.startswith("tests/") and name.startswith("test_") and _defines(path, name), r
        path, name = r["detector"].split("::")
        assert path.startswith("portal/") and _defines(path, name), r
