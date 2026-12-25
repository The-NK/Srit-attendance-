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
                "text": "Verified educational source notes on trigonometric modeling and surveying.",
                "annotations": [
                    {"type": "url_citation", "url": "https://openstax.org/books/precalculus-2e", "title": "OpenStax Precalculus 2e: Trigonometric Functions"},
                    {"type": "url_citation", "url": "https://ocw.mit.edu/courses/mathematics", "title": "MIT OpenCourseWare Engineering Mathematics Notes"},
                    {"type": "url_citation", "url": "https://www.nist.gov/pml/weights-and-measures", "title": "NIST Engineering Measurement Standards"},
                ],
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


def test_v3_four_diagram_engines_glyph_normalization_and_underfill_expansion(client, monkeypatch):
    """Verify v3 vector diagram types (flow, compare, architecture, bar), chapter tables, equations,
    Unicode math glyph normalization, and automatic underfill expansion across all 3 PDF styles."""
    from portal.pdf_engine import planner as planner_mod

    # Direct glyph normalization check
    norm = planner_mod.clean("U(s) = ∑ wᵢ·a₀ → x₁ ≈ 94.5")
    assert norm == "U(s) = Σ wi·a0 -> x1 ~ 94.5"

    expand_calls = []

    async def fake_v3_provider(instruction, payload, search=False):
        if search:
            return [
                {
                    "text": "Verified technical notes on autonomous grid control with 94.2% efficiency.",
                    "annotations": [
                        {"type": "url_citation", "url": "https://openstax.org/books/physics", "title": "OpenStax Physics"},
                        {"type": "url_citation", "url": "https://www.nist.gov/smartgrid", "title": "NIST Smart Grid"},
                        {"type": "url_citation", "url": "https://sdgs.un.org/goals/goal7", "title": "UN SDG 7"},
                        {"type": "url_citation", "url": "https://ocw.mit.edu/courses/ee", "title": "MIT OCW EE"},
                    ],
                }
            ]
        if "paragraphs" in payload:
            # Handle surgical 85% condensation repair_length_async call cleanly
            return {"paragraphs": [p[: max(20, int(len(p) * 0.8))] for p in payload["paragraphs"]]}
        if "pages" in payload:
            pages_req = payload["pages"]
            is_expand = any("expansionNote" in p for p in pages_req)
            if is_expand:
                expand_calls.append(len(pages_req))
            out_pages = []
            for p_idx, sp in enumerate(pages_req):
                # Deliberately make page 0 short on the first call (~25 words, <66% of 360) to verify _expand_short_pages_async
                short_first = (not is_expand) and sp["pageId"] == 0
                many_items = len(sp["requirements"]) >= 3 and (sp.get("draw") or sp.get("includeEquation"))
                secs = []
                for j, req_name in enumerate(sp["requirements"]):
                    if short_first:
                        paras = [f"Brief draft covering {req_name} for smart grid telemetry with wᵢ and x₀ -> y₁ metrics [1]."]
                    elif many_items:
                        paras = [
                            f"Detailed engineering analysis of {req_name} across distributed sensors showing 94.2% reliability and ∑ aᵢ·x₀ -> y₁ response [1]. "
                            + "Converter dynamics and impedance bounds stay within ±1.5% across voltage tiers [2]."
                        ]
                    else:
                        paras = [
                            f"Detailed engineering analysis of {req_name} across distributed sensors showing 94.2% reliability and ∑ aᵢ·x₀ -> y₁ response [1]. "
                            + "This paragraph evaluates converter dynamics, impedance matching, and thermal margins across operating loads [2].",
                            f"Quantitative comparison for {req_name} confirms stable dispatch under peak demand with zero uncontrolled oscillations [3]. "
                            + "Field calibration bounds remain within ±1.5% across voltage tiers as documented in standards [4].",
                        ]
                    sec_obj = {"heading": f"Aspect {sp['pageId']}-{j + 1}", "paragraphs": paras}
                    if sp.get("includeEquation") and j == 0:
                        sec_obj["equation"] = "η = (P₀ / Pᵢ) × 100 → 94.2%"
                    secs.append(sec_obj)
                pg_entry = {"pageId": sp["pageId"], "sections": secs, "nodes": [], "caption": ""}
                if sp.get("includeTable"):
                    pg_entry["table"] = {
                        "title": f"Operating Matrix {sp['pageId']}",
                        "rows": [
                            ["Mode", "Load Basis", "Efficiency"],
                            ["Nominal", "50 kW bus", "94.2%"],
                            ["Peak", "85 kW bus", "91.8%"],
                            ["Standby", "10 kW bus", "96.1%"],
                        ],
                    }
                if sp.get("draw"):
                    dtype = sp["diagramType"]
                    pg_entry["caption"] = f"{dtype.title()} view for page {sp['pageId']}"
                    if dtype == "flow":
                        nodes = [f"Sense {sp['pageId']}", "Filter", "Dispatch", "Verify"]
                        pg_entry["nodes"] = nodes
                        pg_entry["diagram"] = {"type": "flow", "nodes": nodes}
                    elif dtype == "compare":
                        pg_entry["diagram"] = {
                            "type": "compare",
                            "leftTitle": "Central SCADA",
                            "rightTitle": "Edge Microgrid",
                            "leftPoints": ["Single control hub", "Higher round-trip delay", "Simple audit log"],
                            "rightPoints": ["Distributed agents", "Sub-20 ms reaction", "Resilient islanding"],
                        }
                    elif dtype == "architecture":
                        pg_entry["diagram"] = {
                            "type": "architecture",
                            "title": "Microgrid Control Pipeline",
                            "blocks": [
                                ["Telemetry", "PMU & sensors"],
                                ["Estimator", "State fusion"],
                                ["Optimizer", "MPC solver"],
                                ["Inverter", "PWM actuation"],
                            ],
                            "feedback": "Closed-loop voltage & frequency feedback",
                        }
                    elif dtype == "bar":
                        pg_entry["diagram"] = {
                            "type": "bar",
                            "title": "Efficiency Across Load Cases (%)",
                            "bars": [["25%", 89.4], ["50%", 92.8], ["75%", 94.2], ["100%", 91.5]],
                            "highlight": 2,
                        }
                out_pages.append(pg_entry)
            return {"pages": out_pages}

        return {
            "title": "Autonomous Smart Microgrid Control",
            "spellingSuggestion": "",
            "chapter3": "Distributed Microgrid Architecture",
            "abstract": [
                "Paragraph one introduces distributed autonomous microgrid balancing for campus feeders using real-time telemetry [1].",
                "Paragraph two explains the four-stage architecture integrating state estimation and model predictive control [2].",
                "Paragraph three summarizes an illustrative 50 kW bus scenario achieving 94.2% conversion efficiency [3].",
                "Paragraph four highlights grid resilience, renewable utilization, and alignment with SDG 7 targets [4].",
            ],
            "conclusion": [
                "Distributed control improves transient stability and maintains voltage deviation below 1.5% across load steps [1].",
                "Sensitivity analysis confirms optimal efficiency near 75% rated capacity under balanced feeder dispatch [2].",
                "Practical adoption requires calibrated sensing and bounded communication latency across edge nodes [3].",
            ],
            "units": [
                ["V", "Volt", "Bus line voltage"],
                ["kW", "Kilowatt", "Active feeder power"],
                ["Hz", "Hertz", "Grid frequency"],
                ["η", "Efficiency", "Power conversion ratio"],
            ],
            "table": {
                "title": "Microgrid Performance Summary",
                "rows": [
                    ["Metric", "Illustrative Basis", "Result"],
                    ["Bus Power", "Nominal 50 kW load", "94.2% efficiency"],
                    ["Latency", "Edge MQTT loop", "14 ms response"],
                    ["Stability", "Step load change", "< 1.5% voltage sag"],
                ],
            },
        }

    monkeypatch.setattr(planner_mod, "provider_call", fake_v3_provider)

    did = _create_and_fill(
        client,
        "mini",
        contentSource="ai",
        topicInput="Smart Microgrid Control",
        totalPages=16,
    )
    r = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf",
        json={"action": "generate", "style": "modern", "includeAll": True},
    )
    assert r.status_code == 200, r.text
    assert expand_calls, "Expected _expand_short_pages_async to trigger on underfilled page 0"

    variants = r.json()["variants"]
    for st in ("modern", "classic", "original"):
        pdf_bytes = client.get(variants[st]["downloadUrl"]).content
        rd = PdfReader(io.BytesIO(pdf_bytes))
        assert len(rd.pages) == 16
        full_text = " ".join((pg.extract_text() or "") for pg in rd.pages)
        # Verify all 4 diagram engines rendered content + chapter tables + normalized Unicode math
        assert "Central SCADA" in full_text
        assert "Microgrid Control Pipeline" in full_text
        assert "Efficiency Across Load Cases (%)" in full_text
        assert "ai·x0 -> y1" in full_text or "P0 / Pi" in full_text

    # Re-render after edit preserves architecture/compare/bar payloads cleanly (zero AI call)
    draft_now = client.get(f"/api/tools/assignments/drafts/{did}").json()["draft"]
    draft_now["reportPlan"]["abstract"][0][1] = "Edited abstract paragraph preserving all v3 vector diagrams [1]."
    assert client.put(f"/api/tools/assignments/drafts/{did}", json={"draft": draft_now}).status_code == 200
    r_re = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf",
        json={"action": "rerender", "style": "classic", "includeAll": True},
    )
    assert r_re.status_code == 200, r_re.text


def test_v3_custom_department_override_and_demo_coordinator_guard(client):
    """Verify CUSTOM branch + editable customDepartment across Mini Project, Case Study, and Seminar
    in all 3 styles, and verify stale 'Example Coordinator' never leaks into real student Mini Project certificates."""
    # 1. CUSTOM branch across Mini Project, Case Study, and Seminar
    for kind in ("mini", "caseStudy", "seminar"):
        did = _create_and_fill(
            client,
            kind,
            branchCode="CUSTOM",
            customBranch="Information Technology",
            customSpecialization="Cyber Security",
            customDepartment="Department of Information Technology (Cyber Security)",
            customVision="To lead academic excellence in Information Technology and Cyber Security.",
            customMission="DM1: Deliver hands-on security engineering foundations.\nDM2: Advance ethical cyber defense research.",
            studentName="Test Learner",
            rollNumber="254G1A1201",
            guideName="Dr. K. Reddy",
            hodName="Dr. M. Lakshmi",
            # Deliberately pass stale demo coordinator on Mini Project to confirm guard strips it!
            coordinatorName="Example Coordinator",
            totalPages=12 if kind == "mini" else 9,
        )
        r = client.post(
            f"/api/tools/assignments/drafts/{did}/render-pdf",
            json={"action": "generate", "style": "modern", "includeAll": True},
        )
        assert r.status_code == 200, f"{kind} CUSTOM failed: {r.text}"
        variants = r.json()["variants"]
        for st in ("modern", "classic", "original"):
            rd = PdfReader(io.BytesIO(client.get(variants[st]["downloadUrl"]).content))
            cover_txt = " ".join((rd.pages[0].extract_text() or "").split())
            assert "INFORMATION TECHNOLOGY" in cover_txt.upper(), f"{kind}/{st} missing custom dept on cover"
            if kind == "mini":
                vm_txt = " ".join((rd.pages[1].extract_text() or "").split())
                cert_txt = " ".join((rd.pages[2].extract_text() or "").split())
                ack_txt = " ".join((rd.pages[4].extract_text() or "").split())
                assert "Information Technology and Cyber Security" in vm_txt
                if st in ("modern", "classic"):
                    assert "Department of Information Technology (Cyber Security)" in cert_txt
                assert "Department of Information Technology (Cyber Security)" in ack_txt
                assert "Example Coordinator" not in cert_txt, f"{st} leaked stale Example Coordinator!"
                assert "Dr. K. Reddy" in cert_txt
                assert "Dr. G. Balakrishna" in ack_txt

    # 2. Editable customDepartment override on an official branch (CSE)
    did_ovr = _create_and_fill(
        client,
        "mini",
        branchCode="CSE",
        customDepartment="Computer Science and Cloud Systems",
        guideName="Dr. P. Sharma",
        hodName="Dr. S. Rao",
        totalPages=12,
    )
    r_ovr = client.post(
        f"/api/tools/assignments/drafts/{did_ovr}/render-pdf",
        json={"action": "generate", "style": "original", "includeAll": True},
    )
    assert r_ovr.status_code == 200, r_ovr.text
    for st in ("modern", "classic", "original"):
        rd = PdfReader(io.BytesIO(client.get(r_ovr.json()["variants"][st]["downloadUrl"]).content))
        cover_txt = " ".join((rd.pages[0].extract_text() or "").split())
        ack_txt = " ".join((rd.pages[4].extract_text() or "").split())
        assert "COMPUTER SCIENCE AND CLOUD SYSTEMS" in cover_txt.upper()
        assert "Department of Computer Science and Cloud Systems" in ack_txt


def test_async_background_render_job_and_privacy(client, second_client):
    """Verify POST /render-pdf/start + GET /render-pdf/jobs/{id} completes cleanly with all 3 styles
    and blocks cross-student access to another student's job ID."""
    import time

    did = _create_and_fill(client, "caseStudy", totalPages=9)
    r_start = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf/start",
        json={"action": "generate", "style": "modern", "includeAll": True},
    )
    assert r_start.status_code == 202, r_start.text
    job_id = r_start.json()["jobId"]

    # Another student MUST NOT be able to poll or inspect this job
    assert second_client.get(f"/api/tools/assignments/drafts/{did}/render-pdf/jobs/{job_id}").status_code == 404

    final = None
    for _ in range(40):
        r_poll = client.get(f"/api/tools/assignments/drafts/{did}/render-pdf/jobs/{job_id}")
        assert r_poll.status_code == 200
        body = r_poll.json()
        if body["status"] == "done":
            final = body["result"]
            break
        assert body["status"] == "running", body
        time.sleep(0.05)

    assert final is not None and final["ok"] is True
    assert set(final["variants"].keys()) == {"modern", "classic", "original"}
    assert final["totalPages"] == 9


def test_self_healing_omitted_subsections_markdown_latex_duplicate_headings_and_bad_citations(client, monkeypatch):
    """Verify the PDF planner self-heals instead of throwing 'The generated project omitted a subsection'
    when an LLM returns omitted subsections, string pageIds, markdown/LaTeX, generic/repeated headings,
    string bar percentages, overly long table cells, identical diagrams, or out-of-range [9] citations."""
    from portal.pdf_engine import planner as planner_mod

    async def imperfect_llm(instruction, payload, search=False):
        if search:
            return [
                {
                    "text": "Verified technical reading notes on smart irrigation telemetry.",
                    "annotations": [
                        {"type": "url_citation", "url": "https://openstax.org/books/physics", "title": "OpenStax Physics"},
                        {"type": "url_citation", "url": "https://www.nist.gov/iot", "title": "NIST IoT"},
                        {"type": "url_citation", "url": "https://sdgs.un.org/goals/goal6", "title": "UN SDG 6 Clean Water"},
                        {"type": "url_citation", "url": "https://ocw.mit.edu/courses/ee", "title": "MIT OCW Control Systems"},
                    ],
                }
            ]
        if isinstance(payload, dict) and "pages" in payload:
            pages = []
            for sp in payload["pages"]:
                # Deliberately return ONLY 1 section even when 2+ requirements were requested,
                # use string pageId, generic/duplicate headings, markdown **bold**, LaTeX \theta, and [9] citation!
                sec = {
                    "heading": "Topic-Specific Review 1",
                    "paragraphs": [
                        "This **critical** engineering paragraph evaluates $\\theta = \\pi / 4$ with illustrative gain 91.5% [9]. "
                        "A second complete sentence explains closed-loop calibration accuracy across field operating points [1].",
                        "### Additional analysis shows how sensor latency stays below 45 ms under peak load [2]. "
                        "Boundary validation checks prevent actuator saturation during dry-soil transients.",
                    ],
                }
                obj = {
                    "pageId": str(sp["pageId"]),
                    "sections": [sec],  # Intentionally omitted subsections!
                    "diagram": (
                        {
                            "type": "bar",
                            "title": "Efficiency (%)",
                            "bars": [["Case A", "74.5%"], ["Case B", "82.1%"], ["Case C", "91.5%"]],
                            "highlight": 2,
                        }
                        if sp.get("diagramType") == "bar"
                        else {"type": "flow", "nodes": ["Sense", "Filter", "Decide", "Actuate"]}
                    )
                    if sp["draw"]
                    else {},
                    "nodes": ["Sense", "Filter", "Decide", "Actuate"] if sp["draw"] else [],
                    "caption": "Identical diagram caption across pages" if sp["draw"] else "",
                }
                pages.append(obj)
            return {"pages": pages}

        # Outline reply with overly long table cells & markdown markers
        return {
            "title": "Smart Precision Irrigation Telemetry and Control Architecture",
            "spellingSuggestion": "",
            "chapter3": "System Architecture and Control Design",
            "abstract": [
                "This **project** studies precision irrigation telemetry using $\\theta$ thresholds [9].",
                "Illustrative calculations demonstrate 28% water savings across four test plots [1].",
            ],
            "conclusion": [
                "The telemetry controller achieves repeatable accuracy within ±2.5% bounds [2].",
                "Limitations include solar battery sizing during extended monsoon cloud cover.",
            ],
            "units": [
                ["θ_m", "Volumetric Soil Moisture Content", "Measured moisture ratio (%) across root depth zone"],
                ["Q_f", "Flow Rate", "Illustrative drip discharge in liters per minute"],
            ],
            "table": {
                "title": "Illustrative Performance Summary Across Irrigation Regimes",
                "rows": [
                    ["Control Regime", "Illustrative Trigger Threshold", "Measured Water Saving Outcome"],
                    ["Manual Timer", "Fixed 30 min daily schedule", "Baseline 0% reduction reference"],
                    ["Threshold Loop", "Soil moisture below 22% limit", "Illustrative 21% water reduction"],
                    ["Adaptive PID", "Moisture + evapotranspiration model", "Illustrative 28% water reduction"],
                ],
            },
        }

    monkeypatch.setattr(planner_mod, "provider_call", imperfect_llm)
    did = _create_and_fill(
        client,
        "mini",
        contentSource="ai",
        inputMode="topic",
        topicInput="Smart Precision Irrigation Telemetry",
        totalPages=24,
    )
    r = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf",
        json={"action": "generate", "style": "modern", "includeAll": True},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["totalPages"] == 24
    for st in STYLES:
        raw = client.get(data["variants"][st]["downloadUrl"]).content
        rd = PdfReader(io.BytesIO(raw))
        assert len(rd.pages) == 24
        full_text = " ".join(_words(pg) for pg in rd.pages)
        assert "**critical**" not in full_text
        assert "\\theta" not in full_text
        assert "[9]" not in full_text
        assert "Topic-Specific Review 1" not in full_text


def test_v4_all_eight_defects_and_23_page_ece_acceptance(client, monkeypatch):
    """End-to-end verification of all 8 v4 fixes and all 7 acceptance checks across
    a 23-page ECE Mini Project, 17-page Mini Project, and 9-page Case Study."""
    import asyncio
    import re
    import pypdfium2 as pdfium
    from portal.pdf_engine import planner as planner_mod

    # ── DEFECT 3 & 4 & 8 UNIT GUARDS ──
    # Raw unescaped sum_{s'} and _{x} normalization (exact production Defect 4 example)
    norm_eq = planner_mod.clean("U(s, a) = R(s, a) - C(a) + γ sum_{s'} P(s'|s, a) U(s')", is_equation=True)
    assert "Σ(s')" in norm_eq
    assert not planner_mod.RAW_LATEX_RE.search(norm_eq)

    # Units dangling-end validator rejects cut-off phrases
    try:
        planner_mod.validate_units_rows([["U", "Utility", "Quantified satisfaction metric in"]])
        assert False, "Expected validate_units_rows to reject dangling 'in'"
    except ValueError as exc:
        assert "cut off mid-sentence" in str(exc)

    # Proofreading guard removes adjacent duplicate words
    assert planner_mod.clean("Uses dynamic dynamic horizon scaling.") == "Uses dynamic horizon scaling."

    # Defect 2 hard validator rejects placeholder-only / <3 references on Mini Project
    async def empty_search(_instr, _payload, search=False):
        return [] if search else {"references": [{"citation": "Course Textbook & Verified Lecture Notes on AI (verify edition before submission)", "url": ""}]}

    monkeypatch.setattr(planner_mod, "provider_call", empty_search)
    try:
        asyncio.run(planner_mod.discover_sources("Autonomous Agents", kind="mini"))
        assert False, "Expected discover_sources to reject <3 / placeholder references for Mini Project"
    except ValueError as exc:
        assert "At least 3 verifiable" in str(exc)

    # ── DEFECT 7: CROSS-BRANCH HOD LEAK GUARD (CAD -> ECE & CUSTOM) ──
    did_hod = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"}).json()["id"]
    r_cad = client.put(f"/api/tools/assignments/drafts/{did_hod}", json={"branchCode": "CAD"})
    assert r_cad.status_code == 200
    assert r_cad.json()["draft"]["hodName"] == "Dr. C. Sasikala"

    # Switching CAD -> ECE MUST clear Dr. C. Sasikala automatically
    r_ece = client.put(f"/api/tools/assignments/drafts/{did_hod}", json={"branchCode": "ECE"})
    assert r_ece.status_code == 200
    assert r_ece.json()["draft"]["hodName"] == ""

    # Explicitly submitting Dr. C. Sasikala under ECE MUST be rejected with HTTP 422
    client.put(
        f"/api/tools/assignments/drafts/{did_hod}",
        json={
            "branchCode": "ECE",
            "academicYear": "2026-2027",
            "studentName": "K. Ananya",
            "rollNumber": "234G1A0412",
            "guideName": "Dr. P. Srinivas",
            "hodName": "Dr. C. Sasikala",
            "contentSource": "sample",
            "inputMode": "topic",
            "topicInput": "Trigonometry",
            "totalPages": 16,
        },
    )
    r_bad_hod = client.post(f"/api/tools/assignments/drafts/{did_hod}/render-pdf", json={"action": "generate"})
    assert r_bad_hod.status_code == 422
    assert "another branch" in r_bad_hod.json()["detail"].lower()

    # ── FULL 23-PAGE ECE MINI PROJECT + 17-PAGE MINI + 9-PAGE CASE STUDY ACCEPTANCE ──
    expand_triggered = []
    regen_table_triggered = []

    def _rich_para(seed_idx: int, words_needed: int, cite_num: int, extra_nums: str = "") -> str:
        base = (
            f"Autonomous utility-based decision agents allocate industrial tasks by maximizing expected net payoff "
            f"across constrained edge compute nodes, balancing sensing latency, actuator energy cost, and deadline "
            f"compliance [{cite_num}]. Each evaluation cycle computes belief-state transitions over discretized "
            f"resource queues while enforcing deterministic watchdog timing envelopes so safety-critical commands "
            f"never stall under burst workloads. {extra_nums} Quantitative trade-off curves verify how horizon depth, "
            f"communication bandwidth, and thermal headroom interact across four representative assembly stations "
            f"under illustrative load variations ranging from 40% to 92% utilization."
        )
        words = base.split()
        while len(words) < words_needed:
            words.extend(
                (
                    f"Furthermore, stage {seed_idx} calibration confirms bounded scheduling jitter below 12.4 ms "
                    f"with predictable memory usage and transparent failure recovery across redundant controller paths."
                ).split()
            )
        return " ".join(words[:words_needed])

    async def realistic_v4_provider(instruction, payload, search=False):
        # Stage A live search returns [] to verify Stage C authoritative bibliography populates 4 real sources!
        if search:
            return []
        if isinstance(payload, dict) and payload.get("needReferences"):
            return {
                "notes": "Authoritative utility-based agent and industrial task allocation literature notes.",
                "references": [
                    {"citation": "S. Russell and P. Norvig, Artificial Intelligence: A Modern Approach, 4th ed., Pearson, 2021", "url": ""},
                    {"citation": "M. Wooldridge, An Introduction to MultiAgent Systems, 2nd ed., Wiley, 2009", "url": ""},
                    {"citation": "NIST Special Publication 800-82 Rev. 3, Guide to Operational Technology Security, NIST, 2023", "url": "https://www.nist.gov"},
                    {"citation": "United Nations, Sustainable Development Goals: Goal 9 Industry, Innovation and Infrastructure", "url": "https://sdgs.un.org/goals"},
                ],
            }
        # Targeted unique table regeneration (Defect 1 guard!)
        if isinstance(payload, dict) and "forbiddenTitles" in payload and "pageProse" in payload:
            regen_table_triggered.append(payload["role"])
            return {
                "table": {
                    "title": f"Regenerated {payload['role'][:26]} Specs",
                    "rows": [
                        ["Subsystem", "Illustrative Limit", "Verified Outcome"],
                        ["Sensor Bus", "10 ms polling cycle", "Zero packet drop"],
                        ["Planner Core", "18 ms compute cap", "94.2% task fit"],
                        ["Actuator Link", "4 ms safety guard", "Bounded jitter"],
                    ],
                }
            }
        # Overflow condensing repair handler (repair_length_async)
        if isinstance(payload, dict) and "paragraphs" in payload and isinstance(payload["paragraphs"], list):
            condensed = []
            for para in payload["paragraphs"]:
                toks = str(para).split()
                keep_n = max(25, int(len(toks) * 0.84))
                # Preserve any numeric / citation tokens from tail before trimming
                kept = toks[:keep_n]
                tail_nums = re.findall(r"\[\d+\]|\d+(?:\.\d+)?", " ".join(toks[keep_n:]))
                out_p = " ".join(kept)
                if tail_nums:
                    out_p = out_p.rstrip(".") + " (" + ", ".join(tail_nums) + ")."
                elif not out_p.endswith("."):
                    out_p += "."
                condensed.append(out_p)
            return {"paragraphs": condensed}
        if isinstance(payload, dict) and "pages" in payload:
            pages = []
            for sp in payload["pages"]:
                pid = sp["pageId"]
                is_expansion = "expansionNote" in sp
                if is_expansion:
                    expand_triggered.append(pid)
                # Ensure outline.table was NOT leaked into page batches!
                assert "table" not in (payload.get("outlineSummary") or {})

                target_w = sp["targetWords"]
                n_reqs = len(sp["requirements"])
                # Deliberately return a short 4.2 worked example on first pass to test 74% _expand_short_pages_async!
                if sp.get("workedExampleRequired") and not is_expansion:
                    words_per_sec = max(55, int(target_w * 0.45))
                else:
                    words_per_sec = max(80, int((target_w * 0.94) / max(1, n_reqs)))

                secs = []
                for j, req in enumerate(sp["requirements"]):
                    cite_i = ((pid + j) % 4) + 1
                    cite_j = ((pid + j + 1) % 4) + 1
                    extra = ""
                    if sp["draw"] and sp["diagramType"] == "bar":
                        extra = "Illustrative policy scores reach 71.2 for Reflexive, 84.6 for Greedy, and 93.4 for Utility."
                    if n_reqs == 1:
                        w_each = max(40, words_per_sec // 3)
                        p1 = _rich_para(pid * 10 + j, w_each, cite_i, extra)
                        p2 = _rich_para(pid * 10 + j + 1, w_each, cite_j)
                        p3 = _rich_para(pid + 99, max(40, words_per_sec - 2 * w_each), ((pid + 2) % 4) + 1)
                        # Deliberately inject Defect 8 duplicate word + Defect 2 [1] spam on one page to prove auto-cleanup!
                        if pid == 1 and j == 0:
                            p1 = "Dynamic dynamic scheduling evaluates queues [1] across nodes [1] under strict bounds [1]. " + " ".join(p1.split()[13:])
                        paras = [p1, p2, p3]
                    else:
                        w_half = max(40, words_per_sec // 2)
                        p1 = _rich_para(pid * 10 + j, w_half, cite_i, extra)
                        p2 = _rich_para(pid * 10 + j + 1, max(40, words_per_sec - w_half), cite_j)
                        if pid == 1 and j == 0:
                            p1 = "Dynamic dynamic scheduling evaluates queues [1] across nodes [1] under strict bounds [1]. " + " ".join(p1.split()[13:])
                        paras = [p1, p2]
                    sec_obj = {
                        "heading": f"Industrial Aspect {pid + 1}-{j + 1}: {req[:24]}",
                        "paragraphs": paras,
                    }
                    if sp.get("includeEquation") and j == 0:
                        # Deliberately return raw unescaped sum_{s'} to prove Defect 4 normalization!
                        sec_obj["equation"] = "U(s, a) = R(s, a) - C(a) + γ sum_{s'} P(s'|s, a) U(s')"
                    secs.append(sec_obj)

                obj = {"pageId": pid, "sections": secs}
                if sp.get("includeTable"):
                    # Deliberately return a DUPLICATE of Table 1 on one page (pid == 1) to test Defect 1 dedup + regen!
                    if pid == 1:
                        obj["table"] = {
                            "title": "Agent Decision Performance Metrics",
                            "rows": [
                                ["Policy Type", "Illustrative Horizon", "Net Utility Gain"],
                                ["Myopic Reflexive", "1-step greedy check", "71.2 baseline units"],
                                ["Truncated Utility", "3-step rollout", "84.6 utility units"],
                                ["Deep Planning", "5-step MDP lookahead", "93.4 utility units"],
                            ],
                        }
                    else:
                        obj["table"] = {
                            "title": f"Section {pid + 1} Technical Breakdown",
                            "rows": [
                                ["Parameter", f"Page {pid + 1} Input", "Illustrative Output"],
                                [f"Metric A-{pid}", f"Load {40 + pid}%", f"Latency {8 + pid} ms"],
                                [f"Metric B-{pid}", f"Queue {12 + pid} tasks", f"Throughput {80 + pid}/s"],
                                [f"Metric C-{pid}", f"Margin {5 + pid}%", f"Efficiency {88 + (pid % 9)}%"],
                            ],
                        }
                if sp["draw"]:
                    dtype = sp["diagramType"]
                    obj["caption"] = f"Figure for {sp['role'][:45]}"
                    if dtype == "architecture":
                        obj["diagram"] = {
                            "type": "architecture",
                            "title": "Utility Agent Control Architecture",
                            "blocks": [
                                ["Perception", "Sensor state ingestion"],
                                ["Belief Engine", "Probabilistic update"],
                                ["Utility Solver", "Expected payoff max"],
                                ["Dispatcher", "Actuator task routing"],
                            ],
                            "feedback": "Telemetry & reward feedback",
                        }
                    elif dtype == "compare":
                        obj["diagram"] = {
                            "type": "compare",
                            "leftTitle": "Static Scheduler",
                            "rightTitle": "Utility AI Agent",
                            "leftPoints": ["Fixed priority tables", "No load adaptation", "Higher queue delay"],
                            "rightPoints": ["Dynamic payoff scoring", "Closed-loop adaptation", "Lower deadline misses"],
                        }
                    elif dtype == "bar":
                        # Deliberately include an UNMENTIONED 4th bar ("Max Theory", 19.5) to test Defect 5 bar grounding!
                        obj["diagram"] = {
                            "type": "bar",
                            "title": "Illustrative Policy Utility Score",
                            "bars": [
                                ["Reflexive", 71.2],
                                ["Greedy", 84.6],
                                ["Utility", 93.4],
                                ["Max Theory", 19.5],
                            ],
                            "highlight": 2,
                        }
                    else:
                        obj["nodes"] = [f"Sense {pid}", f"Estimate {pid}", f"Allocate {pid}", f"Verify {pid}"]
                        obj["diagram"] = {"type": "flow", "nodes": obj["nodes"]}
                pages.append(obj)
            return {"pages": pages}

        # Outline reply with deliberately long/dangling Units descriptions to test Defect 3 cleanup!
        return {
            "title": "Autonomous Utility-Based AI Agents for Industrial Task Allocation",
            "spellingSuggestion": "",
            "chapter3": "Utility Agent Architecture and Scheduling",
            "abstract": [
                _rich_para(1, 64, 1),
                _rich_para(2, 64, 2),
                _rich_para(3, 64, 3),
                _rich_para(4, 64, 4),
            ],
            "conclusion": [
                _rich_para(5, 72, 1),
                _rich_para(6, 72, 2),
                _rich_para(7, 72, 3),
            ],
            "units": [
                ["U", "Utility", "Quantified satisfaction metric in"],
                ["t", "Execution Latency", "Task processing interval measured in"],
                ["P", "Belief Probability", "Likelihood metric for stochastic"],
                ["η", "Allocation Efficiency", "Ratio of completed tasks to scheduled capacity (%)"],
            ],
            "table": {
                "title": "Agent Decision Performance Metrics",
                "rows": [
                    ["Policy Type", "Illustrative Horizon", "Net Utility Gain"],
                    ["Myopic Reflexive", "1-step greedy check", "71.2 baseline units"],
                    ["Truncated Utility", "3-step rollout", "84.6 utility units"],
                    ["Deep Planning", "5-step MDP lookahead", "93.4 utility units"],
                ],
            },
        }

    monkeypatch.setattr(planner_mod, "provider_call", realistic_v4_provider)

    # 1) 23-PAGE ECE MINI PROJECT — FULL 7 ACCEPTANCE CHECKS!
    did_23 = _create_and_fill(
        client,
        "mini",
        branchCode="ECE",
        hodName="Dr. M. R. Rao",
        guideName="Dr. P. Srinivas",
        contentSource="ai",
        inputMode="topic",
        topicInput="Autonomous Utility-Based AI Agents for Industrial Task Allocation",
        totalPages=23,
    )
    r23 = client.post(
        f"/api/tools/assignments/drafts/{did_23}/render-pdf",
        json={"action": "generate", "style": "original", "includeAll": True},
    )
    assert r23.status_code == 200, r23.text
    d23 = r23.json()
    assert d23["totalPages"] == 23
    assert expand_triggered, "Expected 74% short-page expansion to run on short 4.2 worked example!"
    assert regen_table_triggered, "Expected duplicate Table 1 copy on body page to trigger unique table regeneration!"

    plan23 = d23["reportPlan"]
    # Acceptance Check 1: All tables have 100% unique titles & distinct row data
    all_tables = [b for b in plan23["abstract"] if isinstance(b, (list, tuple)) and b[0] == "table"]
    for _nm, _ch, blks in plan23["body"]:
        all_tables.extend(b for b in blks if isinstance(b, (list, tuple)) and b[0] == "table")
    tbl_titles = [t[3].casefold() for t in all_tables]
    assert len(all_tables) >= 4
    assert len(tbl_titles) == len(set(tbl_titles)), f"Duplicate table titles found: {tbl_titles}"

    # Acceptance Check 2: Page 8 Units table has zero truncated/dangling endings
    planner_mod.validate_units_rows(plan23["units"])

    # Acceptance Check 4: No duplicate diagram types in same chapter; unmentioned "Max Theory" bar dropped!
    ch_diags: dict[str, list[str]] = {}
    bar_charts = []
    for _nm, ch, blks in plan23["body"]:
        ck = (ch.split("/")[0].strip() or _nm).casefold()
        for b in blks:
            if isinstance(b, (list, tuple)) and b[0] == "fig":
                ch_diags.setdefault(ck, []).append(b[1])
                if b[1] == "bar":
                    bar_charts.append(b[3])
    for ck, dtypes in ch_diags.items():
        assert len(dtypes) == len(set(dtypes)), f"Duplicate diagram types in {ck}: {dtypes}"
    assert bar_charts and all("Max Theory" not in [lbl for lbl, _ in bc["bars"]] for bc in bar_charts)

    # Check rendered Original PDF text & vertical fill across all 23 pages!
    orig_bytes = client.get(d23["variants"]["original"]["downloadUrl"]).content
    rd23 = PdfReader(io.BytesIO(orig_bytes))
    assert len(rd23.pages) == 23
    all_pages_text = [pg.extract_text() or "" for pg in rd23.pages]

    # Acceptance Check 3: Zero raw LaTeX tokens across ALL 23 pages
    for idx_p, txt in enumerate(all_pages_text, 1):
        txt_no_url = re.sub(r"https?://\S+", "", txt)
        assert not planner_mod.RAW_LATEX_RE.search(txt_no_url), f"Raw LaTeX leaked on page {idx_p}: {txt_no_url[:200]}"
    assert "Σ(s')" in " ".join(all_pages_text)

    # Acceptance Check 5: Page 23 References has 3..5 real sources, zero placeholder, proportional citations
    p23_text = all_pages_text[22]
    assert "Russell and P. Norvig" in p23_text
    assert "Wooldridge" in p23_text
    assert "NIST" in p23_text
    assert "verify edition" not in " ".join(all_pages_text).lower()
    assert "course textbook & verified" not in " ".join(all_pages_text).lower()
    body_joined = " ".join(all_pages_text[8:23])
    for c_num in ("1", "2", "3", "4"):
        assert f"[{c_num}]" in body_joined, f"Expected proportional citation [{c_num}] in body"

    # Acceptance Check 7 (ECE HOD on Pages 3 & 5, NEVER Dr. C. Sasikala!)
    assert "Dr. M. R. Rao" in all_pages_text[2] and "Dr. M. R. Rao" in all_pages_text[4]
    assert "Dr. C. Sasikala" not in " ".join(all_pages_text)

    # Defect 8: Zero adjacent duplicate words
    assert "dynamic dynamic" not in body_joined.lower()

    # Acceptance Check 6: Measure vertical ink fill on Pages 9-23 via pypdfium2 (>= 78% of body area!)
    doc = pdfium.PdfDocument(orig_bytes)
    try:
        for pno in range(9, 24):
            pg = doc[pno - 1]
            bmp = pg.render(scale=1.0)
            pil = bmp.to_pil().convert("L")
            w_im, h_im = pil.size
            # Body region lies between header (~8% from top) and footer (~92% from top)
            top_y = int(h_im * 0.085)
            bot_y = int(h_im * 0.915)
            px = pil.load()
            last_ink_y = top_y
            for y_pos in range(bot_y, top_y, -1):
                if any(px[x_pos, y_pos] < 235 for x_pos in range(int(w_im * 0.09), int(w_im * 0.91), 3)):
                    last_ink_y = y_pos
                    break
            fill_ratio = (last_ink_y - top_y) / float(max(1, bot_y - top_y))
            bmp.close()
            pg.close()
            assert fill_ratio >= 0.78, f"Page {pno} underfilled: {fill_ratio:.1%} (<78%)"
    finally:
        doc.close()

    # 2) Also verify 17-PAGE MINI PROJECT + 9-PAGE CASE STUDY pass cleanly!
    did_17 = _create_and_fill(
        client, "mini", branchCode="ECE", hodName="Dr. M. R. Rao", contentSource="ai",
        inputMode="topic", topicInput="Autonomous Utility-Based AI Agents", totalPages=17,
    )
    r17 = client.post(f"/api/tools/assignments/drafts/{did_17}/render-pdf", json={"action": "generate", "style": "modern", "includeAll": True})
    assert r17.status_code == 200 and r17.json()["totalPages"] == 17, r17.text

    did_cs9 = _create_and_fill(
        client, "caseStudy", branchCode="ECE", contentSource="ai",
        inputMode="topic", topicInput="Autonomous Utility-Based AI Agents", totalPages=9,
    )
    rcs9 = client.post(f"/api/tools/assignments/drafts/{did_cs9}/render-pdf", json={"action": "generate", "style": "classic", "includeAll": True})
    assert rcs9.status_code == 200 and rcs9.json()["totalPages"] == 9, rcs9.text




