import copy
import io
import json
from pathlib import Path

import pytest
from pypdf import PdfReader

SEED_PATH = Path(__file__).resolve().parent.parent / "data" / "SRIT_Template_Seed.json"
SEED_DATA = json.loads(SEED_PATH.read_text(encoding="utf-8"))
ALL_BRANCHES = ["CSE", "CSM", "CAD", "ECE", "EEE", "MEC", "CIVIL"]
ALL_STYLES = ["modern", "classic", "original"]


def _pdf_page_text(pdf_bytes: bytes, page_index: int) -> str:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return " ".join((reader.pages[page_index].extract_text() or "").split())


def test_academic_year_starts_null_and_rejects_invalid(client):
    for rtype in ("mini", "caseStudy", "seminar"):
        res = client.post("/api/tools/assignments/drafts", json={"reportType": rtype})
        assert res.status_code == 201
        bundle = res.json()
        assert bundle["academicYear"] is None
        assert bundle["draft"]["academicYear"] is None
        assert bundle["branchCode"] is None
        assert bundle["draft"]["branchCode"] is None

        did = bundle["id"]
        # Reject invalid academic years on update
        for bad_year in ("2026", "2026-2028", "2027-2026", "abcd-efgh"):
            r_bad = client.put(f"/api/tools/assignments/drafts/{did}", json={"academicYear": bad_year})
            assert r_bad.status_code == 400, f"Expected 400 for {bad_year}"

        # Legacy Word exporter MUST remain disabled (HTTP 410 Gone)
        r_docx = client.post(f"/api/tools/assignments/drafts/{did}/export/docx")
        assert r_docx.status_code == 410

        # Reject PDF render when academicYear is still empty
        r_pdf = client.post(f"/api/tools/assignments/drafts/{did}/render-pdf", json={"action": "generate"})
        assert r_pdf.status_code == 422

        # Valid consecutive year saves & reloads, then duplicate resets academicYear to None
        r_ok = client.put(f"/api/tools/assignments/drafts/{did}", json={"academicYear": "2026-2027"})
        assert r_ok.status_code == 200
        assert r_ok.json()["academicYear"] == "2026-2027"

        reloaded = client.get(f"/api/tools/assignments/drafts/{did}").json()
        assert reloaded["academicYear"] == "2026-2027"

        dup = client.post(
            "/api/tools/assignments/drafts",
            json={"reportType": rtype, "duplicateFromId": did},
        )
        assert dup.status_code == 201
        assert dup.json()["academicYear"] is None
        assert dup.json()["draft"]["academicYear"] is None
        if rtype == "mini":
            assert dup.json()["branchCode"] is None


@pytest.mark.parametrize("branch_code", ALL_BRANCHES)
def test_all_seven_branches_exact_vision_mission_in_api_and_all_three_pdfs(client, branch_code):
    """Verify EVERY one of the 7 branches verbatim in API preview and Modern, SRIT Classic, and SRIT Original PDFs."""
    expected_branch = SEED_DATA["branches"][branch_code]
    expected_inst = SEED_DATA["institution"]

    # 1. Check live branch preview endpoint
    b_res = client.get(f"/api/tools/templates/branch/{branch_code}")
    assert b_res.status_code == 200
    b_data = b_res.json()
    assert b_data["branch"]["vision"] == expected_branch["vision"]
    assert len(b_data["departmentMissions"]) == len(expected_branch["mission"])
    if branch_code == "CAD":
        assert b_data["referenceHod"] == "Dr. C. Sasikala"
    else:
        assert b_data["referenceHod"] == ""

    # 2. Create draft, select branch + required details, render all 3 styles
    draft_id = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"}).json()["id"]
    upd = client.put(
        f"/api/tools/assignments/drafts/{draft_id}",
        json={
            "contentSource": "sample",
            "inputMode": "topic",
            "topicInput": "Trigonometry",
            "totalPages": 13,
            "branchCode": branch_code,
            "academicYear": "2026-2027",
            "studentName": "A. Synthetic Learner",
            "rollNumber": "234G1A0501",
            "guideName": "Dr. G. Mentor",
            "hodName": "Dr. P. Head",
            "coordinatorName": "",
        },
    )
    assert upd.status_code == 200
    reopened = client.get(f"/api/tools/assignments/drafts/{draft_id}").json()
    assert reopened["branchCode"] == branch_code
    assert reopened["draft"]["coordinatorName"] == ""  # kept separate from guide in data model

    r_gen = client.post(
        f"/api/tools/assignments/drafts/{draft_id}/render-pdf",
        json={"action": "generate", "style": "modern", "includeAll": True},
    )
    assert r_gen.status_code == 200, r_gen.text
    body = r_gen.json()
    assert body["totalPages"] == 13

    for style in ALL_STYLES:
        dl = client.get(body["variants"][style]["downloadUrl"])
        assert dl.status_code == 200
        assert dl.headers["content-type"] == "application/pdf"
        assert dl.content.startswith(b"%PDF")

        vision_text = _pdf_page_text(dl.content, 1)
        ack_text = _pdf_page_text(dl.content, 4)

        assert expected_inst["vision"] in vision_text
        for m_key in ("M1", "M2", "M3", "M4"):
            assert expected_inst["mission"][m_key] in vision_text

        assert expected_branch["vision"] in vision_text
        dm_items = sorted(expected_branch["mission"].items(), key=lambda kv: int(kv[0][2:]))
        if branch_code == "MEC":
            assert len(dm_items) == 4
            assert "DM 4" in vision_text
        else:
            assert len(dm_items) == 3
            assert "DM 4" not in vision_text

        for dm_key, dm_text in dm_items:
            assert f"DM {dm_key[2:]}" in vision_text
            assert dm_text in vision_text

        assert expected_branch["department"] in ack_text
        assert "Dr. G. Mentor" in ack_text
        assert "Dr. P. Head" in ack_text
        assert "Sasikala" not in ack_text


def test_branch_switching_clears_stale_staff_preserves_student_prose(client):
    draft_id = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"}).json()["id"]

    # Selecting CAD auto-populates reference HOD Dr. C. Sasikala when hodName is not explicitly supplied
    r_cad = client.put(
        f"/api/tools/assignments/drafts/{draft_id}",
        json={
            "branchCode": "CAD",
            "academicYear": "2026-2027",
            "topicInput": "Trigonometry",
            "studentName": "Student One",
            "rollNumber": "234G1A3207",
            "coordinatorName": "Dr. CAD Coordinator",
        },
    ).json()
    assert r_cad["draft"]["hodName"] == "Dr. C. Sasikala"
    assert r_cad["draft"]["coordinatorName"] == "Dr. CAD Coordinator"
    assert len(r_cad["pinnedTemplate"]["branches"]["CAD"]["mission"]) == 3

    # Switch CAD -> MEC -> ECE -> CIVIL: clears stale HOD & coordinator while preserving student data
    for next_branch, expected_missions in (("MEC", 4), ("ECE", 3), ("CIVIL", 3)):
        sw = client.put(
            f"/api/tools/assignments/drafts/{draft_id}",
            json={"branchCode": next_branch},
        )
        assert sw.status_code == 200
        b = sw.json()
        assert b["branchCode"] == next_branch
        assert b["draft"]["coordinatorName"] == ""
        assert b["draft"]["hodName"] == ""
        assert b["draft"]["studentName"] == "Student One"
        assert b["draft"]["topicInput"] == "Trigonometry"
        assert len(b["pinnedTemplate"]["branches"][next_branch]["mission"]) == expected_missions


def test_branch_validation_locked_fields_and_template_tampering_rejected(client):
    draft_id = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"}).json()["id"]

    # Unknown branch code rejected with 400
    assert client.put(f"/api/tools/assignments/drafts/{draft_id}", json={"branchCode": "INVALID"}).status_code == 400

    # Invalid PDF styles (including path traversal attempts) rejected with 422
    for bad_style in ("", "vintage", "../etc/passwd", "classic.py", 123):
        r_bad_st = client.put(f"/api/tools/assignments/drafts/{draft_id}", json={"pdfStyle": bad_style})
        assert r_bad_st.status_code == 422

    # Locked leadership fields & topicChapterTitle submitted by client are silently ignored and stripped!
    r_locked = client.put(
        f"/api/tools/assignments/drafts/{draft_id}",
        json={
            "branchCode": "CSE",
            "academicYear": "2026-2027",
            "topicInput": "Trigonometry",
            "principalName": "Evil Principal",
            "chairpersonName": "Evil Chair",
            "secretaryName": "Evil Secretary",
            "acknowledgement": "Overridden Ack",
            "topicChapterTitle": "Injected Chapter 3",
        },
    )
    assert r_locked.status_code == 200
    saved_draft = r_locked.json()["draft"]
    for forbidden in ("principalName", "chairpersonName", "secretaryName", "acknowledgement", "topicChapterTitle"):
        assert forbidden not in saved_draft

    # Client attempt to tamper with template Vision/Mission or branches rejected with 403
    for tamper in (
        {"institution": {"vision": "Hacked"}},
        {"branches": {"CSE": {"vision": "Hacked"}}},
        {"vision": "Hacked Vision"},
        {"mission": {"DM1": "Hacked"}},
        {"pinnedTemplate": {}},
    ):
        r = client.put(f"/api/tools/assignments/drafts/{draft_id}", json=tamper)
        assert r.status_code == 403


def test_template_versioning_pinning_upgrade_and_rollback(client, second_client, author_headers):
    d1 = client.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"}).json()
    orig_rev = d1["templateRevision"]

    d2 = second_client.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"}).json()
    client.put(
        f"/api/tools/assignments/drafts/{d1['id']}",
        json={"academicYear": "2026-2027", "topicInput": "Student 1 Only", "studentName": "ALICE"},
    )
    d2_reload = second_client.get(f"/api/tools/assignments/drafts/{d2['id']}").json()
    assert d2_reload["draft"]["topicInput"] == ""
    assert d2_reload["draft"]["studentName"] == ""

    cur = client.get("/api/tools/templates/current").json()
    modified = copy.deepcopy(cur["template"])
    modified["institution"]["location"] = "Ananthapuramu, AP"

    assert client.post(
        "/api/tools/admin/templates/draft",
        json={"data": modified, "note": "Update location label"},
        headers=author_headers,
    ).status_code == 200
    pub = client.post(
        "/api/tools/admin/templates/publish",
        json={"note": "Publish updated location"},
        headers=author_headers,
    )
    assert pub.status_code == 200
    new_rev = pub.json()["revision"]
    assert new_rev > orig_rev

    d1_check = client.get(f"/api/tools/assignments/drafts/{d1['id']}").json()
    assert d1_check["templateRevision"] == orig_rev
    assert d1_check["hasTemplateUpdate"] is True
    assert d1_check["templateDiff"]
    assert d1_check["pinnedTemplate"]["institution"]["location"] == "Ananthapuramu"

    upg = client.post(f"/api/tools/assignments/drafts/{d1['id']}/upgrade-template")
    assert upg.status_code == 200
    assert upg.json()["templateRevision"] == new_rev
    assert upg.json()["pinnedTemplate"]["institution"]["location"] == "Ananthapuramu, AP"

    rb = client.post(
        "/api/tools/admin/templates/rollback",
        json={"targetRevision": orig_rev},
        headers=author_headers,
    )
    assert rb.status_code == 200
    cur_after = client.get("/api/tools/templates/current").json()
    assert cur_after["template"]["institution"]["location"] == "Ananthapuramu"
