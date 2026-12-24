import copy
import io
import json
from pathlib import Path

import pytest
from docx import Document

SEED_PATH = Path(__file__).resolve().parent.parent / "data" / "SRIT_Template_Seed.json"
SEED_DATA = json.loads(SEED_PATH.read_text(encoding="utf-8"))
ALL_BRANCHES = ["CSE", "CSM", "CAD", "ECE", "EEE", "MEC", "CIVIL"]


def _docx_all_text(docx_bytes: bytes) -> str:
    doc = Document(io.BytesIO(docx_bytes))
    parts = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def test_academic_year_starts_null_and_rejects_invalid(client):
    for rtype in ("mini", "caseStudy", "seminar"):
        res = client.post("/api/tools/assignments/drafts", json={"reportType": rtype})
        assert res.status_code == 201
        bundle = res.json()
        assert bundle["academicYear"] is None
        assert bundle["draft"]["academicYear"] is None
        if rtype == "mini":
            assert bundle["branchCode"] is None
            assert bundle["draft"]["branchCode"] is None

        did = bundle["id"]
        # Reject invalid years on update
        for bad_year in ("2026", "2026-2028", "2027-2026", "abcd-efgh"):
            r_bad = client.put(f"/api/tools/assignments/drafts/{did}", json={"academicYear": bad_year})
            assert r_bad.status_code == 400, f"Expected 400 for {bad_year}"

        # Reject export when academicYear is still empty
        r_exp = client.post(f"/api/tools/assignments/drafts/{did}/export/docx")
        assert r_exp.status_code == 400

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
def test_all_seven_branches_exact_vision_mission_in_api_and_docx(client, branch_code):
    """Verify EVERY one of the 7 branches (7 visions + 22 DM statements) verbatim in preview and exported DOCX."""
    expected_branch = SEED_DATA["branches"][branch_code]
    expected_inst = SEED_DATA["institution"]

    # 1. Check live branch preview endpoint
    b_res = client.get(f"/api/tools/templates/branch/{branch_code}")
    assert b_res.status_code == 200
    b_data = b_res.json()
    assert b_data["branch"]["vision"] == expected_branch["vision"]
    assert len(b_data["departmentMissions"]) == len(expected_branch["mission"])

    # 2. Create draft, select branch + required details, reopen draft
    draft_id = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"}).json()["id"]
    upd = client.put(
        f"/api/tools/assignments/drafts/{draft_id}",
        json={
            "branchCode": branch_code,
            "academicYear": "2026-2027",
            "title": f"Autonomous Telemetry Engine ({branch_code})",
            "studentName": "A. SYNTHETIC LEARNER",
            "rollNumber": "234G1A0501",
            "courseCode": "23CS501",
            "courseTitle": "Distributed Systems",
            "coordinatorName": "Dr. K. Coordinator",
            "hodName": "Dr. P. Head",
            "sections": {
                "abstract": "This synthetic mini project evaluates distributed telemetry aggregation.",
                "chapter1": "Chapter 1 introduces the system goals and problem context.",
                "chapter2": "Chapter 2 details architecture and modular component design.",
                "chapter3": "Chapter 3 explains implementation steps and testing methodology.",
                "chapter4": "Chapter 4 reports benchmark latency and throughput observations.",
                "conclusion": "The prototype achieves reliable low-latency aggregation.",
                "references": "[1] Tanenbaum, Distributed Systems, 4th Ed.",
            },
        },
    )
    assert upd.status_code == 200
    reopened = client.get(f"/api/tools/assignments/drafts/{draft_id}").json()
    assert reopened["branchCode"] == branch_code

    # 3. Export DOCX and reopen programmatically
    exp = client.post(f"/api/tools/assignments/drafts/{draft_id}/export/docx")
    assert exp.status_code == 200
    full_text = _docx_all_text(exp.content)

    # Exact Institution Vision + M1..M4 identical across all 7 branches
    assert expected_inst["vision"] in full_text
    for m_key in ("M1", "M2", "M3", "M4"):
        assert expected_inst["mission"][m_key] in full_text

    # Exact Department Vision
    assert expected_branch["vision"] in full_text

    # Exact Department Missions (DM 1..DM 3, and DM 4 for MEC) with verbatim punctuation and & vs and
    dm_items = sorted(expected_branch["mission"].items(), key=lambda kv: int(kv[0][2:]))
    if branch_code == "MEC":
        assert len(dm_items) == 4
        assert "DM 4:" in full_text
    else:
        assert len(dm_items) == 3
        assert "DM 4:" not in full_text

    for dm_key, dm_text in dm_items:
        label = f"DM {dm_key[2:]}:"
        assert label in full_text
        assert dm_text in full_text

    # Exact punctuation check for CSM DM3 & ECE DM3 (no added trailing period!)
    if branch_code == "CSM":
        assert "needs of the society." not in full_text
        assert "theoretical & practical" in full_text
        assert "ARTIFICIAL INTELLIGENCE & MACHINE LEARNING" in full_text
    elif branch_code == "CSE":
        assert "theoretical and practical" in full_text
        assert "ARTIFICIAL INTELLIGENCE & MACHINE LEARNING" not in full_text
        assert "ARTIFICIAL INTELLIGENCE & DATA SCIENCE" not in full_text
    elif branch_code == "CAD":
        assert "theoretical & practical" in full_text
        assert "ARTIFICIAL INTELLIGENCE & DATA SCIENCE" in full_text
    elif branch_code == "ECE":
        assert "faculty and students." not in full_text


def test_branch_switching_clears_stale_staff_preserves_student_prose(client):
    draft_id = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"}).json()["id"]
    base_prose = "My custom carefully written introduction prose."

    # Start in CAD with staff filled
    r1 = client.put(
        f"/api/tools/assignments/drafts/{draft_id}",
        json={
            "branchCode": "CAD",
            "academicYear": "2026-2027",
            "title": "Edge Vision Classifier",
            "studentName": "STUDENT ONE",
            "rollNumber": "234G1A3207",
            "coordinatorName": "Dr. CAD Coordinator",
            "hodName": "Dr. CAD HOD",
            "sections": {"abstract": base_prose},
        },
    ).json()
    assert r1["draft"]["coordinatorName"] == "Dr. CAD Coordinator"
    assert len(r1["pinnedTemplate"]["branches"]["CAD"]["mission"]) == 3

    # Switch CAD -> MEC -> ECE -> CIVIL and check mission counts 3 -> 4 -> 3 -> 3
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
        assert b["draft"]["studentName"] == "STUDENT ONE"
        assert b["draft"]["title"] == "Edge Vision Classifier"
        assert b["draft"]["sections"]["abstract"] == base_prose
        assert len(b["pinnedTemplate"]["branches"][next_branch]["mission"]) == expected_missions


def test_branch_validation_and_template_tampering_rejected(client):
    draft_id = client.post("/api/tools/assignments/drafts", json={"reportType": "mini"}).json()["id"]

    # Unknown branch code rejected with 400
    assert client.put(f"/api/tools/assignments/drafts/{draft_id}", json={"branchCode": "INVALID"}).status_code == 400

    # Missing branch code rejected on Mini Project export with 400
    client.put(
        f"/api/tools/assignments/drafts/{draft_id}",
        json={"academicYear": "2026-2027", "title": "No Branch", "studentName": "S", "rollNumber": "234G1A0101"},
    )
    assert client.post(f"/api/tools/assignments/drafts/{draft_id}/export/docx").status_code == 400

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

    # Case Study & Seminar work cleanly without Mini Project branchCode
    for rtype in ("caseStudy", "seminar"):
        did = client.post("/api/tools/assignments/drafts", json={"reportType": rtype}).json()["id"]
        r = client.put(
            f"/api/tools/assignments/drafts/{did}",
            json={"academicYear": "2026-2027", "title": f"Valid {rtype}", "studentName": "S", "rollNumber": "234G1A0509"},
        )
        assert r.status_code == 200
        assert r.json()["branchCode"] is None


def test_template_versioning_pinning_upgrade_and_rollback(client, second_client, author_headers):
    # Student 1 creates a draft pinned to current revision (rev 2)
    d1 = client.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"}).json()
    orig_rev = d1["templateRevision"]

    # Student 2 creates a draft in the same revision; editing d1 never alters d2
    d2 = second_client.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"}).json()
    client.put(
        f"/api/tools/assignments/drafts/{d1['id']}",
        json={"academicYear": "2026-2027", "title": "Student 1 Only", "studentName": "ALICE"},
    )
    d2_reload = second_client.get(f"/api/tools/assignments/drafts/{d2['id']}").json()
    assert d2_reload["draft"]["title"] == ""
    assert d2_reload["draft"]["studentName"] == ""

    # Author edits template draft and publishes a new revision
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

    # Existing Student 1 draft stays pinned to orig_rev and reports hasTemplateUpdate=True + diff
    d1_check = client.get(f"/api/tools/assignments/drafts/{d1['id']}").json()
    assert d1_check["templateRevision"] == orig_rev
    assert d1_check["hasTemplateUpdate"] is True
    assert d1_check["templateDiff"]
    assert d1_check["pinnedTemplate"]["institution"]["location"] == "Ananthapuramu"

    # Explicit student upgrade updates to new_rev
    upg = client.post(f"/api/tools/assignments/drafts/{d1['id']}/upgrade-template")
    assert upg.status_code == 200
    assert upg.json()["templateRevision"] == new_rev
    assert upg.json()["pinnedTemplate"]["institution"]["location"] == "Ananthapuramu, AP"

    # Author rolls back cleanly to orig_rev so subsequent tests see clean seed data
    rb = client.post(
        "/api/tools/admin/templates/rollback",
        json={"targetRevision": orig_rev},
        headers=author_headers,
    )
    assert rb.status_code == 200
    cur_after = client.get("/api/tools/templates/current").json()
    assert cur_after["template"]["institution"]["location"] == "Ananthapuramu"
