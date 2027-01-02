"""Negative controls for the independent export inspector in scripts/preflight_report_matrix.py."""

import copy
import io
import json
import zipfile

import pymupdf
import pytest

from scripts import preflight_report_matrix as matrix

SEED = json.loads((matrix.ROOT / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def pair():
    from portal import report_docx, routes_assignments as routes
    from portal.pdf_engine import planner, report

    draft = {**matrix.FORM, "totalPages": 6}
    d = routes._prepare_render_input(
        {"reportType": "caseStudy", "pinnedTemplate": SEED, "draft": draft, "files": []}, "modern")
    plan = planner.build_offline_example(d)
    return d, plan, report.render(d, plan, template=SEED), report_docx.build(d, plan, SEED, "modern")


def pdf_issues(pair, plan=None, binary=None, pages=6):
    d, base, pdf, _ = pair
    return matrix.inspect_pdf(binary or pdf, plan or base, "caseStudy", pages, "modern", 0, d, SEED)["issues"]


def word_issues(pair, plan=None, binary=None):
    d, base, _, word = pair
    return matrix.inspect_docx(binary or word, plan or base, "caseStudy", 6, "modern", 0, d, SEED)["issues"]


def find(plan, kind, test=lambda b: True):
    for _, _, blocks in plan["body"]:
        for i, b in enumerate(blocks):
            if b[0] == kind and test(b):
                return blocks, i
    raise AssertionError(kind)


def mutated(plan, change):
    plan = copy.deepcopy(plan)
    change(plan)
    return plan


def edit_block(kind, fn, test=lambda b: True):
    def change(plan):
        blocks, i = find(plan, kind, test)
        blocks[i] = fn(list(blocks[i]))
    return change


def reorder(plan):
    for _, _, blocks in plan["body"]:
        idx = [i for i, b in enumerate(blocks) if b[0] == "p"]
        if len(idx) > 1:
            blocks[idx[0]], blocks[idx[1]] = blocks[idx[1]], blocks[idx[0]]
            return


def cell(b):
    b[1] = [list(r) for r in b[1]]
    b[1][1][-1] = "987654.321 units"
    return b


def test_unmutated_pair_passes(pair):
    assert pdf_issues(pair) == []
    assert word_issues(pair) == []
    assert matrix.check_plan(pair[1], "caseStudy") == []


CHANGES = {
    "number": (edit_block("p", lambda b: ["p", b[1] + " 98765"]), "missing"),
    "order": (reorder, "order"),
    "cell": (edit_block("table", cell), "table"),
    "caption": (edit_block("fig", lambda b: [b[0], b[1], "An entirely different caption about tides.", *b[3:]]),
                "caption"),
    "reference": (lambda p: p["refs"].__setitem__(0, "Nobody (1901). An invented treatise on tides."),
                  "reference"),
    "section": (lambda p: p["body"].reverse(), "missing"),
}


@pytest.mark.parametrize("name", CHANGES)
def test_content_mutations_are_detected(pair, name):
    change, reason = CHANGES[name]
    plan = mutated(pair[1], change)
    assert any(reason in i for i in pdf_issues(pair, plan))
    assert any(reason in i or (name == "section" and "order" in i) for i in word_issues(pair, plan))


def test_dangling_citation_is_detected(pair):
    plan = mutated(pair[1], edit_block("p", lambda b: ["p", b[1] + " [97]"]))
    assert "97" in matrix.check_plan(plan, "caseStudy")[0]


def alter(binary, fn):
    with pymupdf.open(stream=binary, filetype="pdf") as doc:
        fn(doc)
        return doc.tobytes()


def erase_footer(doc):
    page = doc[2]
    page.add_redact_annot(pymupdf.Rect(0, 790, 595, 840))
    page.apply_redactions()


@pytest.mark.parametrize("fn,reason", [
    (lambda doc: doc.delete_page(3), "page count"),
    (lambda doc: doc[2].insert_text((560, 400), "clippedoverflowingtext", fontsize=12), "clipped"),
    (lambda doc: doc[2].insert_text((100, 300), "overlapping words here", fontsize=12) and
     doc[2].insert_text((101, 301), "overlapping words here", fontsize=12), "overlapping"),
    (erase_footer, "page number"),
])
def test_pdf_geometry_mutations_are_detected(pair, fn, reason):
    assert any(reason in i for i in pdf_issues(pair, binary=alter(pair[2], fn)))


def test_truncated_containers_are_detected(pair):
    assert pdf_issues(pair, binary=pair[2][:5000]) == ["not a complete PDF"]
    assert word_issues(pair, binary=pair[3][:5000]) == ["not a zip package"]


def repack(binary, drop=None, swap=None):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(binary)) as src, zipfile.ZipFile(out, "w") as dst:
        for name in src.namelist():
            if drop and drop(name):
                continue
            data = src.read(name)
            if swap and name == swap[0]:
                data = swap[1](data)
            dst.writestr(name, data)
    return out.getvalue()


@pytest.mark.parametrize("kwargs,reason", [
    (dict(drop=lambda n: n == "word/styles.xml"), "missing part"),
    (dict(drop=lambda n: n.startswith("word/media/")), "dangling relationship"),
    (dict(swap=("word/document.xml", lambda b: b[:200])), "malformed xml"),
    (dict(swap=("word/_rels/document.xml.rels", lambda b: b.replace(b'Id="rId', b'Id="zz'))),
     "unknown relationship"),
    (dict(swap=("word/document.xml", lambda b: b.replace(b"pageBreakBefore", b"keepLines"))), "page breaks"),
])
def test_docx_package_mutations_are_detected(pair, kwargs, reason):
    assert any(reason in i for i in word_issues(pair, binary=repack(pair[3], **kwargs)))


def test_matrix_covers_every_case_and_never_certifies_ai_from_stand_ins():
    cases = matrix.cases()
    assert [c["id"] for c in cases] == [f"DOC-{i:02d}" for i in range(1, 46)]
    assert matrix.expected_pages("seminar", 9, 3) == 11
    ai = next(c for c in cases if c["mode"] == "ai")
    assert matrix.verdict(ai, [dict(evidence="reexport", issues=[])]) == "INCONCLUSIVE"
    assert matrix.verdict(ai, []) == "NOT_RUN"
