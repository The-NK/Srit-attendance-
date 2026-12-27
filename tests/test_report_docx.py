import io
import zipfile

import pytest
from docx import Document

from tests.test_pdf_contracts import _create_and_fill, _make_jpeg_with_fake_exif


@pytest.mark.parametrize("kind", ["mini", "caseStudy", "seminar"])
def test_editable_docx_matches_verified_report(client, second_client, kind):
    overrides = {}
    if kind == "mini":
        from portal.pdf_engine.worked_examples import TOPICS

        overrides = dict(topicInput=TOPICS["mini"][0], totalPages=TOPICS["mini"][1])
    did = _create_and_fill(client, kind, **overrides)
    base = f"/api/tools/assignments/drafts/{did}"
    if kind == "seminar":
        up = client.post(base + "/files", files={"file": ("photo.jpg", _make_jpeg_with_fake_exif(300, 200, (30, 90, 180)), "image/jpeg")})
        assert up.status_code == 200
    rendered = client.post(base + "/render-pdf", json={"action": "generate", "includeAll": True})
    assert rendered.status_code == 200, rendered.text[:500]
    data = rendered.json()
    plan = data["reportPlan"]
    groups = [plan.get("abstract", [])] + [page[2] for page in plan["body"]]

    for style, variant in data["variants"].items():
        response = client.get(variant["docxUrl"])
        assert response.status_code == 200, response.text[:300]
        assert response.headers["content-type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        assert response.headers["cache-control"] == "private, no-store"
        assert ".docx" in response.headers["content-disposition"]
        doc = Document(io.BytesIO(response.content))
        paragraphs = [p.text for p in doc.paragraphs]
        assert plan["title"] in paragraphs
        for group in groups:
            for block in group:
                if block[0] in ("p", "h"):
                    assert block[1] in paragraphs
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            xml = archive.read("word/document.xml")
            equations = sum(b[0] == "eq" for g in groups for b in g)
            figures = sum(b[0] == "fig" for g in groups for b in g)
            assert xml.count(b"<m:oMath>") == equations
            assert len(doc.inline_shapes) == figures + 1 + (kind == "seminar")
            assert not any("vbaProject" in name for name in archive.namelist())
        cells = [[c.text for c in row.cells] for t in doc.tables for row in t.rows]
        for group in groups:
            for block in group:
                if block[0] == "table":
                    for row in block[1]:
                        assert [str(c) for c in row] in cells
        assert doc.styles["Normal"].font.name == ("Calibri" if style == "modern" else "Times New Roman")

    url = data["variants"]["modern"]["docxUrl"]
    assert second_client.get(url).status_code in (403, 404)
    assert second_client.post(base + "/export/docx").status_code in (403, 404)
    posted = client.post(base + "/export/docx", json={"style": "classic"})
    assert posted.status_code == 200
    assert client.post(base + "/export/docx", json={"reportPlan": plan}).status_code == 413
    assert client.post(base + "/export/docx", json={"reportPlan": {}}).status_code == 400
    assert client.post(base + "/export/docx", json={"style": "unknown"}).status_code in (400, 422)

    changed = client.put(base, json={"notes": "Changed after rendering."})
    assert changed.status_code == 200
    assert client.get(url).status_code in (404, 409)
    assert client.post(base + "/export/docx").status_code in (404, 409)


def test_docx_rejects_cross_site_and_tampered_snapshot(client):
    from portal.pdf_engine import cache

    did = _create_and_fill(client, "caseStudy")
    base = f"/api/tools/assignments/drafts/{did}"
    response = client.post(base + "/render-pdf", json={"action": "generate"})
    assert response.status_code == 200
    data = response.json()
    cross = client.post(base + "/export/docx", headers={"Origin": "https://evil.example"})
    assert cross.status_code == 403
    path = cache.PDF_CACHE_DIR / data["renderId"] / "content.json"
    path.write_bytes(path.read_bytes() + b" ")
    assert client.get(data["variants"]["modern"]["docxUrl"]).status_code == 409
