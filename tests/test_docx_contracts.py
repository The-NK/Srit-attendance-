import io
import re
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from PIL import Image
from pypdf import PdfReader

from portal.layout_engine import has_libreoffice

FORBIDDEN_SAMPLES = ["CPU Scheduling", "Flint", "Forward Chaining", "234G1A3201"]


def _make_jpeg_with_fake_exif(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (width, height), color)
    exif = img.getexif()
    exif[0x010F] = "SecretPhoneMaker"  # Make
    exif[0x0110] = "PrivateGPSCam"     # Model
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes(), quality=90)
    return buf.getvalue()


def _extract_docx_xml_and_text(docx_bytes: bytes) -> tuple[Document, str, str]:
    doc = Document(io.BytesIO(docx_bytes))
    paras = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                paras.append(cell.text)
    xml = doc.element.xml
    return doc, "\n".join(paras), xml


def _convert_docx_to_pdf_pages(docx_bytes: bytes) -> list[str]:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        docx_path = p / "check.docx"
        docx_path.write_bytes(docx_bytes)
        subprocess.run(
            ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(p), str(docx_path)],
            check=True,
            capture_output=True,
            timeout=35,
        )
        reader = PdfReader(str(p / "check.pdf"))
        return [page.extract_text() or "" for page in reader.pages]


def test_mini_project_docx_contract_and_pageref_convergence(client):
    did = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"}).json()["id"]
    long_para = " ".join(["Distributed telemetry sensors transmit buffered metrics across resilient queues."] * 45)
    client.put(
        f"/api/tools/assignments/drafts/{did}",
        json={
            "branchCode": "MEC",
            "academicYear": "2026-2027",
            "title": "Smart Solar Thermal Desalination Unit",
            "studentName": "M. SYNTHETIC ENGINEER",
            "rollNumber": "234G1A0314",
            "courseCode": "23ME502",
            "courseTitle": "Heat Transfer",
            "coordinatorName": "Dr. R. Rao",
            "hodName": "Dr. S. Devi",
            "sections": {
                "abstract": "A compact solar thermal desalination rig engineered for rural potable water supply.",
                "chapter1": long_para,
                "chapter2": long_para,
                "chapter3": long_para,
                "chapter4": long_para,
                "conclusion": "Thermal efficiency improved by 18% over baseline flat-plate collectors.",
                "references": "[1] Incropera, Fundamentals of Heat and Mass Transfer.",
            },
        },
    )

    exp12 = client.post(f"/api/tools/assignments/drafts/{did}/export/docx")
    assert exp12.status_code == 200
    doc, text, xml = _extract_docx_xml_and_text(exp12.content)

    # Page size A4 (~8.27 x 11.69 in)
    assert abs(doc.sections[0].page_width.inches - 8.27) < 0.1
    assert abs(doc.sections[0].page_height.inches - 11.69) < 0.1

    # No printed "Cover" or "Signatures" heading; no unresolved {{...}}; no sample contamination
    assert not any(p.text.strip() == "Cover" for p in doc.paragraphs)
    assert not any(p.text.strip() == "Signatures" for p in doc.paragraphs)
    assert "{{" not in text and "}}" not in text
    for bad in FORBIDDEN_SAMPLES:
        assert bad not in text

    # Official SRIT logo embedded on Cover + Certificate
    assert len(doc.inline_shapes) >= 2

    # OOXML PAGEREF + updateFields present
    assert "PAGEREF " in xml
    assert "PAGE" in doc.sections[0].footer._element.xml

    # Find Contents table and verify zero phantom rows and valid converged page numbers
    contents_tbl = next(t for t in doc.tables if t.rows and t.rows[0].cells[0].text.strip() == "Contents")
    toc_entries = [(r.cells[0].text.strip(), r.cells[1].text.strip()) for r in contents_tbl.rows[1:]]
    assert len(toc_entries) >= 6
    assert all(title for title, _ in toc_entries)

    if has_libreoffice():
        pages_12 = _convert_docx_to_pdf_pages(exp12.content)
        total_12 = len(pages_12)
        for title, pg_str in toc_entries:
            assert pg_str.isdigit(), f"Non-numeric TOC page for {title}: {pg_str}"
            pg = int(pg_str)
            assert 1 <= pg <= total_12
            # Heading should appear on that exact PDF page
            needle = re.sub(r"\s+", " ", title.split("–")[-1] if "–" in title else title).strip()
            page_norm = re.sub(r"\s+", " ", pages_12[pg - 1])
            assert needle.lower() in page_norm.lower(), f"{title} not found on PDF page {pg}"

        # Change font size from 12pt -> 14pt and verify PAGEREF recalculates cleanly!
        client.put(f"/api/tools/assignments/drafts/{did}", json={"style": {"bodyPt": 14, "headingPt": 18, "subheadingPt": 16}})
        exp14 = client.post(f"/api/tools/assignments/drafts/{did}/export/docx")
        assert exp14.status_code == 200
        doc14, _, _ = _extract_docx_xml_and_text(exp14.content)
        pages_14 = _convert_docx_to_pdf_pages(exp14.content)
        assert len(pages_14) >= total_12
        toc14 = next(t for t in doc14.tables if t.rows and t.rows[0].cells[0].text.strip() == "Contents")
        for r in toc14.rows[1:]:
            pg14 = int(r.cells[1].text.strip())
            assert 1 <= pg14 <= len(pages_14)


def test_case_study_docx_contract(client):
    did = client.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"}).json()["id"]
    client.put(
        f"/api/tools/assignments/drafts/{did}",
        json={
            "academicYear": "2026-2027",
            "title": "Cold-Chain Telemetry Reliability Analysis",
            "studentName": "C. SYNTHETIC ANALYST",
            "rollNumber": "234G1A0542",
            "department": "Computer Science & Engineering",
            "courseCode": "23CS404",
            "courseTitle": "Software Engineering",
            "courseType": "Theory",
            "regulation": "SRIT R23",
            "yearOfStudy": "II B.Tech",
            "semester": "II Semester",
            "section": "A",
            "sections": {
                "1": "Background of pharmaceutical cold-chain sensors.",
                "2": "Sensor dropout during transit caused silent temperature excursions.",
                "3": "Evaluate edge buffering and dual-SIM failover.",
                "4": "Store-and-forward architecture using MQTT QoS 2.",
                "5": "Threshold anomaly detection and alert escalation.",
                "6": "Comparison of LoRaWAN vs NB-IoT power budgets.",
                "7": "99.7% packet delivery across 30-day pilot.",
                "8": "Edge persistence eliminates silent data gaps.",
                "9": "Adopt dual-channel telemetry for critical shipments.",
                "references": "[1] IEEE IoT Journal, 2024.",
            },
        },
    )

    exp = client.post(f"/api/tools/assignments/drafts/{did}/export/docx")
    assert exp.status_code == 200
    doc, text, _ = _extract_docx_xml_and_text(exp.content)

    # Letter page dimensions (8.5 x 11.0 in)
    assert abs(doc.sections[0].page_width.inches - 8.5) < 0.1
    assert abs(doc.sections[0].page_height.inches - 11.0) < 0.1
    # Official SRIT letterhead banner + SRIT logo embedded on Cover
    assert len(doc.inline_shapes) >= 2

    # 9-row Case Study metadata table (row 0 = Title of the Course, row 8 = Title of the Case study)
    meta_tbl = next(t for t in doc.tables if len(t.rows) == 9 and "Title of the Course" in t.rows[0].cells[0].text)
    assert "Title of the Case study" in meta_tbl.rows[8].cells[0].text

    # 9 consecutively numbered sections 1..9
    for num in range(1, 10):
        assert re.search(rf"\b{num}\.\s", text), f"Missing section {num}."

    # 5-row Evaluation Parameters rubric totaling 10 marks with strictly blank Marks Obtained
    assert "Evaluation Parameters" in text
    rubric = next(
        t for t in doc.tables
        if t.rows and len(t.rows[0].cells) == 3 and t.rows[0].cells[0].text.strip() == "Criteria"
    )
    assert len(rubric.rows) == 6  # header + 5 criteria
    assert sum(int(r.cells[1].text.strip()) for r in rubric.rows[1:]) == 10
    for r in rubric.rows[1:]:
        assert r.cells[2].text.strip() == "", "Marks Obtained must stay blank!"

    assert "Faculty Feedback / Remarks" in text
    assert "Signature of the Student" in text
    assert "Signature of the Faculty" in text
    assert "{{" not in text and "}}" not in text
    for bad in FORBIDDEN_SAMPLES:
        assert bad not in text


def test_seminar_docx_contract_photos_and_exif_stripping(client):
    did = client.post("/api/tools/assignments/drafts", json={"reportType": "seminar"}).json()["id"]
    client.put(
        f"/api/tools/assignments/drafts/{did}",
        json={
            "academicYear": "2026-2027",
            "title": "Solid-State Battery Thermal Safety",
            "studentName": "S. SYNTHETIC SPEAKER",
            "rollNumber": "234G1A0211",
            "department": "Electrical & Electronics Engineering",
            "courseCode": "23EE605",
            "courseTitle": "Technical Seminar",
            "guideName": "Dr. G. Mentor",
            "presentationDate": "2026-10-15",
            "duration": "20 Minutes",
            "mode": "Offline",
            "sdgs": ["SDG 7", "SDG 9", "SDG 13"],
            "sections": {
                "1": "Introduction to solid-state electrolytes.",
                "2": "Objectives of thermal runaway mitigation.",
                "3": "Key lithium-garnet interface properties.",
                "4": "Cell architecture and dendrite suppression.",
                "5": "EV and grid-storage applications.",
                "6": "Manufacturing cost and interface impedance limits.",
                "7": "Solid-state cells improve pack safety margins.",
                "references": "[1] Journal of Power Sources, 2025.",
            },
        },
    )

    # Export WITHOUT photos first -> neither Photos: nor Geo tagged Photos: should appear
    exp_no_photos = client.post(f"/api/tools/assignments/drafts/{did}/export/docx")
    assert exp_no_photos.status_code == 200
    doc0, text0, _ = _extract_docx_xml_and_text(exp_no_photos.content)
    assert "Photos:" not in text0
    assert "Geo tagged Photos:" not in text0
    # Official SRIT letterhead banner + SRIT logo embedded on Cover even without photos
    assert len(doc0.inline_shapes) >= 2

    # 13-row Seminar metadata table with DD-MM-YYYY formatted presentation date
    meta_tbl = next(t for t in doc0.tables if len(t.rows) == 13 and "Date of Presentation" in "\n".join(r.cells[0].text for r in t.rows))
    meta_flat = "\n".join(c.text for r in meta_tbl.rows for c in r.cells)
    assert "15-10-2026" in meta_flat
    assert "SDG 7" in meta_flat

    # Upload 2 mixed portrait + landscape JPEG photos WITH fake EXIF metadata
    portrait_jpg = _make_jpeg_with_fake_exif(600, 900, (30, 90, 180))
    landscape_jpg = _make_jpeg_with_fake_exif(1000, 600, (20, 140, 100))

    up1 = client.post(
        f"/api/tools/assignments/drafts/{did}/files",
        files={"file": ("portrait.jpg", portrait_jpg, "image/jpeg")},
        data={"caption": "Presentation slide demo", "isGeotagged": "false"},
    )
    assert up1.status_code in (200, 201)
    f1 = up1.json()["file"]
    assert f1["width"] < f1["height"]

    # Confirm EXIF was completely stripped from stored private photo!
    fetched_img_bytes = client.get(f1["url"]).content
    assert b"SecretPhoneMaker" not in fetched_img_bytes
    assert b"PrivateGPSCam" not in fetched_img_bytes
    assert len(Image.open(io.BytesIO(fetched_img_bytes)).getexif()) == 0

    up2 = client.post(
        f"/api/tools/assignments/drafts/{did}/files",
        files={"file": ("landscape.jpg", landscape_jpg, "image/jpeg")},
        data={"caption": "Seminar hall audience", "isGeotagged": "false"},
    )
    assert up2.status_code in (200, 201)

    # Export with non-geotagged photos -> must use "Photos:" (NOT "Geo tagged Photos:")
    exp_reg = client.post(f"/api/tools/assignments/drafts/{did}/export/docx")
    assert exp_reg.status_code == 200
    doc_reg, text_reg, _ = _extract_docx_xml_and_text(exp_reg.content)
    assert "Photos:" in text_reg
    assert "Geo tagged Photos:" not in text_reg
    # 2 cover branding images (letterhead + logo) + 2 attached seminar photos
    assert len(doc_reg.inline_shapes) >= 4
    # Photos section appears after Applications and before Evaluation Parameters
    assert text_reg.find("Applications") < text_reg.find("Photos:") < text_reg.find("Evaluation Parameters")

    # Mark one photo as explicitly geotagged -> heading switches to "Geo tagged Photos:"
    f2_id = up2.json()["file"]["id"]
    p_upd = client.patch(
        f"/api/tools/assignments/drafts/{did}/files/{f2_id}",
        json={"isGeotagged": True},
    )
    assert p_upd.status_code == 200
    exp_geo = client.post(f"/api/tools/assignments/drafts/{did}/export/docx")
    assert exp_geo.status_code == 200
    _, text_geo, _ = _extract_docx_xml_and_text(exp_geo.content)
    assert "Geo tagged Photos:" in text_geo

    # Rubric check: 5 rows totaling 10 with strictly blank Marks Obtained
    doc_geo = Document(io.BytesIO(exp_geo.content))
    rubric = next(
        t for t in doc_geo.tables
        if t.rows and len(t.rows[0].cells) == 3 and t.rows[0].cells[0].text.strip() == "Criteria"
    )
    assert len(rubric.rows) == 6
    assert sum(int(r.cells[1].text.strip()) for r in rubric.rows[1:]) == 10
    for r in rubric.rows[1:]:
        assert r.cells[2].text.strip() == ""


def test_static_srit_branding_assets_served(client):
    r_logo = client.get("/static/tools/assets/srit_logo.png")
    assert r_logo.status_code == 200
    assert r_logo.headers["content-type"].startswith("image/png")
    assert len(r_logo.content) > 1000

    r_lh = client.get("/static/tools/assets/srit_letterhead.png")
    assert r_lh.status_code == 200
    assert r_lh.headers["content-type"].startswith("image/png")
    assert len(r_lh.content) > 5000

    assert client.get("/static/tools/assets/nonexistent.png").status_code == 404
    assert client.get("/static/tools/assets/assignments.js").status_code == 404
