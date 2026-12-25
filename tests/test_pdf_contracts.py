"""Comprehensive acceptance tests for Modern, SRIT Classic, and SRIT Original A4 PDF generation."""
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import pypdfium2 as pdfium
from PIL import Image, ImageChops
from pypdf import PdfReader

from portal.pdf_engine.planner import build_plan_async, repair_length_async
from portal.pdf_engine.report import STYLES, seed

BASE_SYNTHETIC = {
    "contentSource": "sample",
    "inputMode": "topic",
    "topicInput": "Trigonometry",
    "branchCode": "CAD",
    "academicYear": "2026-2027",
    "studentName": "Example Student",
    "rollNumber": "TEST01",
    "guideName": "Dr. G. Rao",
    "guideDesignation": "Assistant Professor",
    "hodName": "Dr. L. Kumar",
    "coordinatorName": "Dr. K. Coordinator",
    "assessmentLabel": "CAA",
    "place": "Ananthapuramu",
    "date": "",
    "courseTitle": "Engineering Mathematics",
    "courseCode": "MATH101",
    "courseType": "Theory",
    "classLine": "II B.Tech, Semester I",
    "regulation": "SRIT R23",
    "presentationDate": "2026-12-25",
    "durationValue": "20",
    "duration": "20 minutes",
    "mode": "Offline",
    "sdgs": ["9"],
}


def _words(page) -> str:
    return " ".join((page.extract_text() or "").split())


def _make_jpeg_with_fake_exif(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (width, height), color)
    exif = img.getexif()
    exif[0x010F] = "SecretPhoneMaker"
    exif[0x0110] = "PrivateGPSCam"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes(), quality=90)
    return buf.getvalue()


async def _mock_ai_provider(instruction, payload, search=False):
    assert "TEST01" not in json.dumps(payload)
    if search:
        return [
            {
                "text": "Verified educational source notes.",
                "annotations": [{"type": "url_citation", "url": "https://example.org/ref", "title": "Educational Reference"}],
            }
        ]
    if "finalTitle" not in payload:
        return {
            "title": "Applied Trigonometry in Surveying",
            "spellingSuggestion": "Trigonometry" if "TRIGNOMETRY" in str(payload.get("subject", "")).upper() else "",
            "chapter3": "Chapter 3: Vector Trigonometry Models",
            "units": [["m", "metre", "Horizontal baseline and height"]],
            "table": {
                "title": "Model comparison",
                "rows": [["Parameter", "Illustrative value"], ["Baseline", "50 m"], ["Rise", "28.87 m"]],
            },
            "abstract": ["An illustrative engineering abstract covering trigonometry and measurement checks."],
            "conclusion": ["The model demonstrates reliable height estimation with angle sensitivity verification."],
        }
    return {
        "pages": [
            {
                "pageId": sp["pageId"],
                "sections": [
                    {
                        "heading": f"1.1 1.1 Specific topic {sp['pageId']}-{i}",
                        "paragraphs": (
                            ["Computed rise equals 28.87 m above instrument level. [1]", "Checking sensitivity prevents field errors."]
                            if req == "Results & Benefits"
                            else ["Trigonometric ratios relate angles and lengths accurately. [1]"]
                        ),
                    }
                    for i, req in enumerate(sp["requirements"])
                ],
                "nodes": [f"Step {sp['pageId']}A", "Measure", "Compute", "Verify"] if sp["draw"] else [],
                "caption": "Process diagram for calculation workflow." if sp["draw"] else "",
            }
            for sp in payload["pages"]
        ]
    }


def _create_and_fill(client, report_type: str, **overrides) -> str:
    did = client.post("/api/tools/assignments/drafts", json={"reportType": report_type}).json()["id"]
    payload = {**BASE_SYNTHETIC, "totalPages": 17 if report_type == "mini" else 9, **overrides}
    r = client.put(f"/api/tools/assignments/drafts/{did}", json=payload)
    assert r.status_code == 200, r.text
    return did


def test_cover_thumbnails_and_config_served(client):
    cfg = client.get("/api/tools/assignments/config").json()
    assert cfg["styles"] == {"modern": "Modern", "classic": "SRIT Classic", "original": "SRIT Original"}
    assert cfg["defaultStyle"] == "modern"
    assert cfg["referenceHods"]["CAD"] == "Dr. C. Sasikala"

    for kind in ("mini", "caseStudy", "seminar"):
        for style in STYLES:
            res = client.get(f"/static/tools/covers/{kind}/{style}.png")
            assert res.status_code == 200
            assert res.headers["content-type"] == "image/png"
            im = Image.open(io.BytesIO(res.content))
            assert im.height > im.width
    assert client.get("/static/tools/covers/mini/vintage.png").status_code == 404
    assert client.get("/static/tools/covers/invalid/modern.png").status_code == 404


def test_nine_pdfs_pixel_exact_preview_and_single_plan(client):
    """Export Mini Project (17p), Case Study (9p), and Seminar with 3 EXIF-stripped photos (11p) in all 3 styles."""
    for kind, pages in (("mini", 17), ("caseStudy", 9), ("seminar", 9)):
        did = _create_and_fill(client, kind, totalPages=pages)
        if kind == "seminar":
            for idx, (w, h, col) in enumerate(((600, 900, (30, 90, 180)), (1000, 600, (20, 140, 100)), (800, 800, (160, 80, 30)))):
                jpg = _make_jpeg_with_fake_exif(w, h, col)
                up = client.post(
                    f"/api/tools/assignments/drafts/{did}/files",
                    files={"file": (f"photo_{idx}.jpg", jpg, "image/jpeg")},
                    data={"caption": f"Seminar photo {idx + 1}"},
                )
                assert up.status_code == 200
                # Verify EXIF stripped cleanly
                fetched = client.get(up.json()["file"]["url"]).content
                assert b"SecretPhoneMaker" not in fetched
                assert len(Image.open(io.BytesIO(fetched)).getexif()) == 0

        with patch("portal.routes_assignments.build_plan_async", wraps=build_plan_async) as plan_spy:
            r = client.post(
                f"/api/tools/assignments/drafts/{did}/render-pdf",
                json={"action": "generate", "style": "modern", "includeAll": True},
            )
            assert r.status_code == 200, r.text
            plan_spy.assert_called_once()  # Generated content ONCE for all 3 styles!

        body = r.json()
        expected_pages = 11 if kind == "seminar" else pages
        assert body["totalPages"] == expected_pages
        assert set(body["variants"].keys()) == {"modern", "classic", "original"}

        pdf_blobs = {}
        for style in ("modern", "classic", "original"):
            var = body["variants"][style]
            assert var["pageCount"] == expected_pages
            assert var["filename"].endswith(f"_{style.capitalize()}.pdf")

            dl = client.get(var["downloadUrl"])
            assert dl.status_code == 200
            assert dl.headers["content-type"] == "application/pdf"
            assert dl.content.startswith(b"%PDF")
            assert f'filename="{var["filename"]}"' in dl.headers["content-disposition"]
            pdf_blobs[style] = dl.content

            # Open PDF endpoint returns exact identical bytes inline
            op = client.get(var["openUrl"])
            assert op.status_code == 200
            assert op.content == dl.content

            # Check first, middle, and last preview PNGs match rasterized download bytes pixel-for-pixel!
            doc = pdfium.PdfDocument(dl.content)
            assert len(doc) == expected_pages
            for check_idx in sorted({0, expected_pages // 2, expected_pages - 1}):
                png_res = client.get(var["pageUrls"][check_idx])
                assert png_res.status_code == 200
                assert png_res.headers["content-type"] == "image/png"
                rendered_page = doc[check_idx]
                bmp = rendered_page.render(scale=1.65)
                im_api = Image.open(io.BytesIO(png_res.content))
                assert ImageChops.difference(im_api, bmp.to_pil()).getbbox() is None
                bmp.close()
                rendered_page.close()
            doc.close()

        assert pdf_blobs["modern"] != pdf_blobs["classic"] != pdf_blobs["original"]


def test_mini_page5_locked_acknowledgement_and_contents_targets_all_styles(client):
    """Exact Section 07 acceptance check: Page 5 six paragraphs verbatim + Contents links + Original cover."""
    template_ack = seed["mini"]["acknowledgement"]
    assert len(template_ack) == 6

    combos = [
        ("CAD", "Dr. G. Rao", "Dr. L. Kumar", "Dr. K. Coordinator", 17),
        ("MEC", "Dr. M. Reddy", "Dr. N. Varma", "", 12),
    ]
    for branch, guide, hod, coord, pages in combos:
        did = _create_and_fill(
            client,
            "mini",
            branchCode=branch,
            guideName=guide,
            hodName=hod,
            coordinatorName=coord,
            totalPages=pages,
            principalName="BadPrincipal",
            chairpersonName="BadChair",
            secretaryName="BadSecretary",
            acknowledgement="Bad override",
        )
        r = client.post(
            f"/api/tools/assignments/drafts/{did}/render-pdf",
            json={"action": "generate", "style": "original", "includeAll": True},
        )
        assert r.status_code == 200, r.text
        body = r.json()

        for style in ("modern", "classic", "original"):
            dl = client.get(body["variants"][style]["downloadUrl"])
            reader = PdfReader(io.BytesIO(dl.content))
            assert len(reader.pages) == pages
            texts = [_words(pg) for pg in reader.pages]

            # 1. Cover stays strictly on Page 1 (no Vision spill), has SRIT logo
            assert seed["mini"]["coverLine"] in texts[0]
            assert "Vision" not in texts[0]
            assert len(reader.pages[0].images) >= 1

            # 2. Page 5 locked 6-paragraph Acknowledgement matches seed verbatim
            ack_text = texts[4]
            dept = seed["branches"][branch]["department"]
            for para in template_ack:
                expected = (
                    para.replace("{{guideName}}", guide)
                    .replace("{{hodName}}", hod)
                    .replace("{{department}}", dept)
                )
                assert expected in ack_text
            for fixed_token in (
                "Dr. G. Balakrishna, Principal",
                "Smt. J. Padmavathy, Chairperson",
                "Sri A. Sambasiva Reddy, Secretary & Correspondent",
                "Course Mini Project Associate",
                "Example Student",
                "TEST01",
            ):
                assert fixed_token in ack_text
            assert "BadPrincipal" not in ack_text
            assert "BadChair" not in ack_text
            assert "BadSecretary" not in ack_text
            if coord:
                assert coord not in ack_text
                assert coord in texts[2]  # Coordinator on Certificate
            else:
                assert guide in texts[2]  # Fallback to guide on Certificate when coordinator blank

            # 3. Linked Contents page targets all 18 subsections (including 3.5) and figure/table lists
            toc_page = reader.pages[6]
            idx_page = reader.pages[6 if pages == 12 else 7]
            for chapter_num, sub_count in enumerate([5, 4, 5, 4], 1):
                for sub_idx in range(1, sub_count + 1):
                    assert texts[6].count(f"{chapter_num}.{sub_idx} ") == 1
            for label in seed["mini"]["indexes"]:
                assert label.lower() in texts[6].lower()
                assert label.lower() in _words(idx_page).lower()
            links = [a.get_object() for a in toc_page["/Annots"]]
            assert len(links) >= 28
            page_ids = [p.indirect_reference.idnum for p in reader.pages]
            for link in links:
                assert link["/Dest"][0].idnum in page_ids


def test_trignometry_topic_vs_exact_title_and_long_titles(client):
    # 1. Topic mode "TRIGNOMETRY" corrects spelling and generates focused academic title
    did_topic = _create_and_fill(client, "mini", inputMode="topic", topicInput="TRIGNOMETRY", totalPages=12)
    r_topic = client.post(
        f"/api/tools/assignments/drafts/{did_topic}/render-pdf",
        json={"action": "generate", "style": "original", "includeAll": True},
    )
    assert r_topic.status_code == 200
    assert r_topic.json()["title"] == "Trigonometry in Engineering"

    # 2. Title mode "TRIGNOMETRY" preserves exact supplied title across all pages & offers non-destructive suggestion
    did_title = _create_and_fill(client, "caseStudy", inputMode="title", topicInput="TRIGNOMETRY", totalPages=6)
    r_title = client.post(
        f"/api/tools/assignments/drafts/{did_title}/render-pdf",
        json={"action": "generate", "style": "original", "includeAll": True},
    )
    assert r_title.status_code == 200
    assert r_title.json()["title"] == "TRIGNOMETRY"
    assert r_title.json()["titleSuggestion"] == "Trigonometry"
    orig_pdf = client.get(r_title.json()["variants"]["original"]["downloadUrl"]).content
    reader = PdfReader(io.BytesIO(orig_pdf))
    assert "TRIGNOMETRY" in _words(reader.pages[0])
    assert len(reader.pages[0].images) >= 2  # Straight letterhead + SRIT logo on Original Case Study cover

    # 3. Long two-line title fits on 1 cover page across all 3 styles without spilling
    long_title = "Trigonometry in Surveying and Signal Analysis with a Worked Example of Tower Height"
    did_long = _create_and_fill(client, "mini", inputMode="title", topicInput=long_title, totalPages=14)
    r_long = client.post(
        f"/api/tools/assignments/drafts/{did_long}/render-pdf",
        json={"action": "generate", "style": "modern", "includeAll": True},
    )
    assert r_long.status_code == 200
    for st in STYLES:
        raw = client.get(r_long.json()["variants"][st]["downloadUrl"]).content
        rd = PdfReader(io.BytesIO(raw))
        assert long_title in _words(rd.pages[0])
        assert "Vision" not in _words(rd.pages[0])


def test_ai_min_max_page_boundaries_and_overflow_repair(client, monkeypatch):
    import portal.pdf_engine.planner as planner_mod

    monkeypatch.setattr(planner_mod, "provider_call", _mock_ai_provider)
    for kind, total in (("mini", 12), ("mini", 24), ("caseStudy", 6), ("caseStudy", 18), ("seminar", 9)):
        did = _create_and_fill(
            client,
            kind,
            contentSource="ai",
            inputMode="topic",
            topicInput="TRIGNOMETRY",
            totalPages=total,
        )
        r = client.post(
            f"/api/tools/assignments/drafts/{did}/render-pdf",
            json={"action": "generate", "style": "original", "includeAll": True},
        )
        assert r.status_code == 200, f"{kind}/{total}: {r.text}"
        assert r.json()["totalPages"] == total
        for st in STYLES:
            raw = client.get(r.json()["variants"][st]["downloadUrl"]).content
            rd = PdfReader(io.BytesIO(raw))
            assert len(rd.pages) == total
            if kind == "mini":
                assert "1.1 1.1" not in _words(rd.pages[7 if total == 12 else 8])

    # Verify automated overflow repair preserves exact numeric values & citation indices
    import asyncio

    plan = {"body": [("Heading", "", [("p", "The total in this example is 30.37 m above ground. [1]")])]}
    msg = "Content on page 8 is too long. Shorten it and regenerate."

    async def fake_bad_num(instr, pay, search=False):
        return {"paragraphs": ["Height is 30 m. [1]"]}

    async def fake_good_repair(instr, pay, search=False):
        return {"paragraphs": ["Height is 30.37 m. [1]"]}

    monkeypatch.setattr(planner_mod, "provider_call", fake_bad_num)
    assert asyncio.run(repair_length_async("mini", plan, msg)) is False

    monkeypatch.setattr(planner_mod, "provider_call", fake_good_repair)
    assert asyncio.run(repair_length_async("mini", plan, msg)) is True
    assert plan["body"][0][2] == [("p", "Height is 30.37 m. [1]")]


def test_invalidation_on_edit_cross_owner_privacy_and_special_chars(client, second_client):
    did = _create_and_fill(client, "caseStudy", studentName="S. Rao & Co", totalPages=8)
    r = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf",
        json={"action": "generate", "style": "modern", "includeAll": True},
    )
    assert r.status_code == 200
    modern_dl = r.json()["variants"]["modern"]["downloadUrl"]
    modern_pg1 = r.json()["variants"]["modern"]["pageUrls"][0]

    # Cross-student privacy: second_client CANNOT access first student's PDF or preview PNG
    assert second_client.get(modern_dl).status_code == 404
    assert second_client.get(modern_pg1).status_code == 404

    # Style-only PUT does NOT invalidate rendered PDFs
    assert client.put(f"/api/tools/assignments/drafts/{did}", json={"pdfStyle": "classic"}).status_code == 200
    assert client.get(modern_dl).status_code == 200

    # Actual content/metadata edit IMMEDIATELY invalidates old downloads & previews!
    assert client.put(f"/api/tools/assignments/drafts/{did}", json={"studentName": "Updated Student"}).status_code == 200
    assert client.get(modern_dl).status_code in (404, 409)
    assert client.get(modern_pg1).status_code in (404, 409)

    # Unsupported glyph raises clean 422
    client.put(f"/api/tools/assignments/drafts/{did}", json={"studentName": "Student " + chr(0x10FFFD)})
    r_glyph = client.post(f"/api/tools/assignments/drafts/{did}/render-pdf", json={"action": "generate"})
    assert r_glyph.status_code == 422
    assert "Unsupported character" in r_glyph.json()["detail"]
