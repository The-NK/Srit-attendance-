"""Regression checks for generated content and actual PDF text streams."""
import asyncio
import io

import pytest
from pypdf import PdfReader

from portal.pdf_engine import planner
from portal.pdf_engine.evidence import Evidence, grounded_chart
from portal.pdf_engine.graphics import graphic
from portal.pdf_engine.report import Report, STYLES, render
from tests.test_quality_gate import _make_render_input, _single_page_pdf


def test_unsupported_charts_cannot_generate_their_own_prose():
    chart = ("fig", "bar", "Query performance.", {
        "bars": [["A", 1], ["B", 2], ["C", 3]], "highlight": 2,
    })
    blocks = [("p", "Normalization limits update anomalies [1, 2, 3].")]
    assert grounded_chart(chart, blocks, Evidence("A 1, B 2, C 3")) is None
    assert blocks == [("p", "Normalization limits update anomalies [1, 2, 3].")]
    prose = [("p", "Query times were 1, 2 and 3 ms.")]
    assert grounded_chart(chart, prose, Evidence("No measurements.")) is None
    assert grounded_chart(chart, prose, Evidence("A 2, B 1, C 3 ms")) is None
    assert grounded_chart(chart, prose, Evidence("A 1, B 2, C 3 ms")) == chart


def test_quantities_and_equations_need_evidence():
    evidence = Evidence("Orders and line items. Query time 15 ms.")
    evidence.check("The query took 15 ms.")
    assert not evidence.allow_equations
    assert not Evidence("x = 15").supports_equation("x = 1")
    assert not evidence.supports_equation("Q = R + γ V")
    for bad in ["Latency was 15%.", "Indexing saved 25ms.", "The score was 8.5.",
                "The method uses U(s, a) = R(s, a) + γ V."]:
        with pytest.raises(ValueError):
            evidence.check(bad)
    with pytest.raises(ValueError):
        evidence.check_table(("table", [["Index", "Latency"], ["A", "90"]], None, "Comparison"))
    with pytest.raises(ValueError):
        planner.project_table({}, "Relational schema normalization")


def test_database_topic_uses_qualitative_worked_example(monkeypatch):
    requests = []
    outlines = []

    async def provider(instruction, payload, search=False):
        if search:
            return [{"text": "Functional dependencies determine candidate keys.",
                     "annotations": [{"type": "url_citation", "title": "Database normalization",
                                      "url": "https://example.org/database"}]}]
        if payload.get("needReferences"):
            return {"references": []}
        if "pages" not in payload:
            outlines.append(instruction)
            if len(outlines) == 1:
                return {"abstract": ["Latency fell by 93%."], "conclusion": ["Unsupported finding."]}
            return {"title": "Order schema normalization", "abstract": ["Orders contain line items."],
                    "conclusion": ["Separate product details from order quantities."]}
        assert "U(s, a)" not in instruction
        pages = []
        for spec in reversed(payload["pages"]):
            requests.append(spec)
            pages.append({
                "pageId": spec["pageId"],
                "sections": [{"heading": topic, "equation": "U(s, a) = R(s, a) + γ V",
                              "paragraphs": [f"{topic} links an order to its items [1].",
                                             "The product key identifies the current description."]}
                             for topic in spec["requirements"]],
                "diagram": {"type": "bar", "bars": [["A", 80], ["B", 90], ["C", 95]]},
            })
        return {"pages": pages}

    monkeypatch.setattr(planner, "provider_call", provider)
    d = dict(kind="caseStudy", pages=9, input="Relational schema normalization for e-commerce",
             source="ai", modeInput="topic")
    plan = asyncio.run(planner.build_plan_async(d))
    assert len(outlines) == 2 and "93%" not in str(plan)
    assert requests and not any(r["includeEquation"] or r["diagramType"] == "bar" for r in requests)
    assert "U(s, a)" not in str(plan) and "95" not in str(plan)
    assert all(page[0].split(".")[0].isdigit() for page in plan["body"])
    with pytest.raises(ValueError, match="trigonometry"):
        planner.build_offline_example(d)


def test_length_repair_cannot_add_or_change_metrics(monkeypatch):
    async def expand(*args, **kwargs):
        return {"paragraphs": ["The original 5 ms observation proves an unsupported 90% speedup."]}

    monkeypatch.setattr(planner, "provider_call", expand)
    blocks = [("p", "The query took 5 ms.")]
    plan = {"body": [("Introduction", "", blocks)]}
    assert not asyncio.run(planner.repair_length_async(
        "caseStudy", plan, "Page 2 content fill is 60.0% (minimum 76%)."))
    assert blocks == [("p", "The query took 5 ms.")]


@pytest.mark.parametrize("style", STYLES)
def test_footer_is_last_and_long_headings_survive(style):
    d = _make_render_input("caseStudy", style)
    plan = planner.build_offline_example(d)
    blocks = plan["body"][1][2]
    heading = "Dependencies between customer records and purchase orders " * 4 + "ENDMARKER"
    blocks[:] = [("h", heading), ("p", "This paragraph follows the complete heading.")]
    pdf = PdfReader(io.BytesIO(render(d, plan)))
    page = " ".join(pdf.pages[2].extract_text().split())
    assert heading in page
    assert page.index("ENDMARKER") < page.index("This paragraph")
    assert page.endswith("03 / 09" if style == "modern" else "3")


def test_unprintable_labels_and_inconsistent_cells_are_rejected():
    with pytest.raises(ValueError, match="label"):
        _single_page_pdf(lambda c: graphic(c, "architecture", 63, 400, 469, 174, {
            "blocks": [["Storage", "W" * 100], ["Orders", "History"], ["Search", "Index"]]
        }))
    with pytest.raises(ValueError, match="width"):
        Report.table_widths([["Key", "Value"]], [1.0])


def test_changing_subject_cannot_relabel_old_content(client):
    from tests.test_pdf_contracts import _create_and_fill

    did = _create_and_fill(client, "caseStudy", totalPages=9)
    url = f"/api/tools/assignments/drafts/{did}"
    assert client.post(url + "/render-pdf", json={"action": "generate"}).status_code == 200
    update = {"topicInput": "Relational databases", "contentSource": "ai"}
    assert client.put(url, json=update).status_code == 200
    response = client.post(url + "/render-pdf", json={"action": "rerender"})
    assert response.status_code == 422
    assert "Generate a new report" in response.json()["detail"]
