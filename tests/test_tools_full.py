import io
from unittest.mock import AsyncMock

from pptx import Presentation


def test_ai_key_missing_mocked_privacy_and_regen_diff(client, monkeypatch):
    import portal.ai_provider as ai_mod

    did = client.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"}).json()["id"]
    client.put(
        f"/api/tools/assignments/drafts/{did}",
        json={
            "academicYear": "2026-2027",
            "title": "Microgrid Fault Isolation",
            "studentName": "PRIVATE_STUDENT_NAME_XYZ",
            "rollNumber": "234G1A9988",
            "coordinatorName": "PRIVATE_STAFF_XYZ",
            "sections": {"introduction": {"paragraphs": ["Student original introduction text."], "bullets": []}},
        },
    )

    # 1. With no API keys configured, AI draft returns explicit AI_KEY_MISSING error (503)
    r_no_key = client.post(f"/api/tools/assignments/drafts/{did}/generate", json={"length": "standard"})
    assert r_no_key.status_code == 503
    assert r_no_key.json()["detail"]["code"] == "AI_KEY_MISSING"

    # 2. Strict schema rejects unexpected keys from AI output
    try:
        ai_mod.validate_academic_sections_output(
            {"sections": {"introduction": {"paragraphs": ["ok"]}}, "evil_extra_key": "nope"},
            ["introduction"],
            set(),
        )
        assert False, "Should have rejected unexpected key"
    except ai_mod.AIProviderError as exc:
        assert exc.code == "AI_INVALID_SCHEMA"

    # 3. Mocked AI call verifies prompt privacy (NO student name, roll, or staff sent to AI!)
    captured_prompts = []

    async def fake_call_llm_json(system_prompt: str, user_prompt: str, timeout: float = 35.0):
        captured_prompts.append((system_prompt, user_prompt))
        return {
            "sections": {
                "background": {"paragraphs": ["Generated background section."], "bullets": []},
            },
            "unresolvedQuestions": ["Verify relay trip curve from lab datasheet."],
        }

    monkeypatch.setattr(ai_mod, "_call_llm_json", fake_call_llm_json)
    r_gen = client.post(
        f"/api/tools/assignments/drafts/{did}/generate",
        json={"length": "standard", "sectionIds": ["background"]},
    )
    assert r_gen.status_code == 200
    assert captured_prompts
    sys_p, usr_p = captured_prompts[0]
    assert "PRIVATE_STUDENT_NAME_XYZ" not in usr_p
    assert "234G1A9988" not in usr_p
    assert "PRIVATE_STAFF_XYZ" not in usr_p
    assert "Write clear undergraduate engineering prose" in sys_p

    # 4. One-section regen returns previous + candidate WITHOUT overwriting saved draft!
    hand_prose = "Hand-edited student prose that must not be overwritten."
    client.put(
        f"/api/tools/assignments/drafts/{did}",
        json={"sections": {"introduction": {"paragraphs": [hand_prose], "bullets": []}}},
    )

    async def fake_regen_section(system_prompt: str, user_prompt: str, timeout: float = 35.0):
        return {
            "sections": {
                "introduction": {"paragraphs": ["Candidate regenerated introduction prose."], "bullets": []},
            },
            "unresolvedQuestions": [],
        }

    monkeypatch.setattr(ai_mod, "_call_llm_json", fake_regen_section)
    r_reg = client.post(
        f"/api/tools/assignments/drafts/{did}/regenerate-section",
        json={"sectionId": "introduction", "length": "concise", "guidance": "Focus on relay speed"},
    )
    assert r_reg.status_code == 200
    reg_body = r_reg.json()
    assert reg_body["previous"]["paragraphs"] == [hand_prose]
    assert reg_body["candidate"]["paragraphs"] == ["Candidate regenerated introduction prose."]
    # Draft itself remains unchanged until user explicitly applies candidate
    reloaded = client.get(f"/api/tools/assignments/drafts/{did}").json()
    assert reloaded["draft"]["sections"]["introduction"]["paragraphs"] == [hand_prose]

    # 5. Provider timeout/rate-limit surfaces cleanly without corrupting draft
    async def fake_rate_limit(system_prompt: str, user_prompt: str, timeout: float = 35.0):
        raise ai_mod.AIProviderError("AI provider rate limit reached.", code="AI_RATE_LIMIT", status_code=429)

    monkeypatch.setattr(ai_mod, "_call_llm_json", fake_rate_limit)
    r_rl = client.post(
        f"/api/tools/assignments/drafts/{did}/generate",
        json={"length": "standard", "sectionIds": ["introduction"]},
    )
    assert r_rl.status_code == 429
    assert r_rl.json()["detail"]["code"] == "AI_RATE_LIMIT"
    assert client.get(f"/api/tools/assignments/drafts/{did}").json()["draft"]["sections"]["introduction"]["paragraphs"] == [hand_prose]


def test_cross_student_data_isolation(client, second_client):
    # Student A creates a Seminar draft + private photo + PPT deck
    d_a = client.post("/api/tools/assignments/drafts", json={"reportType": "seminar"}).json()["id"]
    client.put(
        f"/api/tools/assignments/drafts/{d_a}",
        json={"academicYear": "2026-2027", "title": "Secret Private Seminar A"},
    )
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (200, 200), (10, 20, 30)).save(buf, format="PNG")
    up = client.post(
        f"/api/tools/assignments/drafts/{d_a}/files",
        files={"file": ("private_seminar_pic.png", buf.getvalue(), "image/png")},
        data={"caption": "Private photo A"},
    )
    assert up.status_code in (200, 201)
    photo_url = up.json()["file"]["url"]

    ppt_a = client.post("/api/tools/ppt/generate", json={"topic": "Private Deck A", "slideCount": 5}).json()["id"]

    # Student B CANNOT read, edit, or delete Student A's draft, photo, or PPT deck
    assert second_client.get(f"/api/tools/assignments/drafts/{d_a}").status_code == 404
    assert second_client.put(f"/api/tools/assignments/drafts/{d_a}", json={"title": "Hijacked"}).status_code == 404
    assert second_client.delete(f"/api/tools/assignments/drafts/{d_a}").status_code == 404
    assert second_client.get(photo_url).status_code == 404
    assert second_client.get(f"/api/tools/ppt/decks/{ppt_a}").status_code == 404

    # Private assignment photos NEVER appear in Notes Sharing search
    notes_search = second_client.get("/api/tools/notes", params={"q": "Private photo"}).json()
    assert notes_search["notes"] == []


def test_notes_sharing_upload_validation_filters_rating_report_delete(client, second_client):
    # 1. Spoofed PDF rejected by magic-byte check
    bad = client.post(
        "/api/tools/notes",
        files={"file": ("fake.pdf", b"NOT_A_REAL_PDF_HEADER", "application/pdf")},
        data={"title": "Spoofed PDF", "subject": "OS", "branchCode": "CSE", "semester": "3-1"},
    )
    assert bad.status_code == 400

    # 2. Valid PDF & TXT uploads succeed
    up1 = client.post(
        "/api/tools/notes",
        files={"file": ("os_unit3.pdf", b"%PDF-1.4\n%Valid synthetic PDF content\n", "application/pdf")},
        data={"title": "OS Unit 3 Deadlocks", "subject": "Operating Systems", "branchCode": "CSE", "semester": "3-1", "description": "Banker algorithm"},
    )
    assert up1.status_code == 201
    note1_id = up1.json()["id"]

    up2 = client.post(
        "/api/tools/notes",
        files={"file": ("ml_notes.txt", b"Gradient descent and regularization notes", "text/plain")},
        data={"title": "ML Gradient Descent", "subject": "Machine Learning", "branchCode": "CAD", "semester": "3-2"},
    )
    assert up2.status_code == 201
    note2_id = up2.json()["id"]

    # 3. Combined search + branch + semester + subject filters
    filt = client.get("/api/tools/notes", params={"q": "Deadlocks", "branch": "CSE", "semester": "3-1", "subject": "Operating"}).json()["notes"]
    assert len(filt) == 1 and filt[0]["id"] == note1_id

    # 4. Download increments counter
    dl = client.get(f"/api/tools/notes/{note1_id}/download")
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF-1.4")
    after_dl = client.get("/api/tools/notes", params={"sort": "downloads"}).json()["notes"]
    assert next(n for n in after_dl if n["id"] == note1_id)["downloads"] == 1

    # 5. Non-owner cannot delete; guest owner can delete their own uploaded note
    assert second_client.delete(f"/api/tools/notes/{note2_id}").status_code == 403
    assert client.delete(f"/api/tools/notes/{note2_id}").status_code == 200

    # 6. Guest rating rejected (401); authenticated user gets strictly ONE changeable rating per note
    assert client.post(f"/api/tools/notes/{note1_id}/rate", json={"rating": 5}).status_code == 401

    reg = client.post(
        "/api/tools/auth/register",
        json={"email": "rater1@srit.test", "password": "password123", "displayName": "Rater One"},
    )
    assert reg.status_code == 200
    r1 = client.post(f"/api/tools/notes/{note1_id}/rate", json={"rating": 3}).json()
    assert r1["ratingCount"] == 1 and r1["avgRating"] == 3.0 and r1["myRating"] == 3
    # Re-rating updates instead of duplicating!
    r2 = client.post(f"/api/tools/notes/{note1_id}/rate", json={"rating": 5}).json()
    assert r2["ratingCount"] == 1 and r2["avgRating"] == 5.0 and r2["myRating"] == 5

    # 7. Abuse report succeeds
    rep = second_client.post(f"/api/tools/notes/{note1_id}/report", json={"reason": "Duplicate upload check"})
    assert rep.status_code == 200


def test_ai_assistant_honest_college_guard_and_verified_notices(client, author_headers):
    # 1. College-specific query with no matching notice honestly declines (no fabrication!)
    q_miss = client.post(
        "/api/tools/assistant/chat",
        json={"message": "What is the exact SRIT bus fee and hostel exam timetable for next week?"},
    )
    assert q_miss.status_code == 200
    reply_miss = q_miss.json()["reply"].lower()
    assert "cannot confirm" in reply_miss and "no maintained official srit notice" in reply_miss
    assert q_miss.json()["sources"] == []

    # 2. Author publishes an Official SRIT Notice
    pub = client.post(
        "/api/tools/assistant/admin/notices",
        json={
            "title": "B.Tech Mid-2 Exam Schedule Circular",
            "category": "Examinations",
            "body": "Mid-2 examinations for III B.Tech begin on 18-11-2026 at 09:30 AM.",
            "officialSource": "SRIT Controller of Examinations",
            "noticeDate": "02-11-2026",
        },
        headers=author_headers,
    )
    assert pub.status_code == 200

    # 3. Query matching that verified notice cites it with exact date
    q_hit = client.post(
        "/api/tools/assistant/chat",
        json={"message": "When do SRIT Mid-2 examinations begin according to the exam schedule circular?"},
    )
    assert q_hit.status_code == 200
    hit_body = q_hit.json()
    assert "18-11-2026" in hit_body["reply"]
    assert any(s["noticeDate"] == "02-11-2026" for s in hit_body["sources"])

    # 4. History & Clear Chat work privately
    hist = client.get("/api/tools/assistant/history").json()["messages"]
    assert len(hist) >= 4
    assert client.delete("/api/tools/assistant/history").status_code == 200
    assert client.get("/api/tools/assistant/history").json()["messages"] == []


def test_ppt_generator_slide_counts_tones_seminar_link_and_pptx_export(client):
    # Deck 1: 6 slides, Simple simplicity, Simple tone
    g1 = client.post(
        "/api/tools/ppt/generate",
        json={
            "topic": "Edge Computing in Smart Agriculture",
            "slideCount": 6,
            "simplicity": "Simple",
            "tone": "Simple",
            "presenterName": "P. PRESENTER",
            "department": "Department of CSE",
        },
    )
    assert g1.status_code == 200
    d1 = g1.json()
    assert len(d1["deck"]["slides"]) == 6

    # Deck 2: 10 slides, Detailed simplicity, Technical tone
    g2 = client.post(
        "/api/tools/ppt/generate",
        json={
            "topic": "Zero-Knowledge Proofs in Distributed Ledgers",
            "slideCount": 10,
            "simplicity": "Detailed",
            "tone": "Technical",
        },
    )
    assert g2.status_code == 200
    d2 = g2.json()
    assert len(d2["deck"]["slides"]) == 10

    # Confirm simplicity/tone meaningfully differentiate slide bullet density/phrasing
    avg_len_simple = sum(len(" ".join(s.get("bullets", []))) for s in d1["deck"]["slides"][1:-1]) / 4.0
    avg_len_detail = sum(len(" ".join(s.get("bullets", []))) for s in d2["deck"]["slides"][1:-1]) / 8.0
    assert avg_len_detail > avg_len_simple

    # Edit/reorder & regenerate single slide on Deck 1
    slides = d1["deck"]["slides"]
    slides[1]["title"] = "Custom Edited Agenda"
    upd = client.put(f"/api/tools/ppt/decks/{d1['id']}", json={"theme": "emerald", "slides": slides})
    assert upd.status_code == 200
    assert upd.json()["deck"]["slides"][1]["title"] == "Custom Edited Agenda"

    regen = client.post(
        f"/api/tools/ppt/decks/{d1['id']}/regenerate-slide",
        json={"slideIndex": 2, "guidance": "Highlight soil moisture sensors"},
    )
    assert regen.status_code == 200
    assert any("soil moisture" in b.lower() for b in regen.json()["slide"]["bullets"])

    # Export both decks as genuine editable .pptx and reopen with python-pptx
    for deck_id, expected_slides in ((d1["id"], 6), (d2["id"], 10)):
        exp = client.post(f"/api/tools/ppt/decks/{deck_id}/export/pptx")
        assert exp.status_code == 200
        assert exp.headers.get("X-SRIT-Slide-Count") == str(expected_slides)
        assert exp.headers.get("X-SRIT-Layout-Warnings") == "0"
        prs = Presentation(io.BytesIO(exp.content))
        assert len(prs.slides) == expected_slides
        # Confirm 16:9 widescreen dimensions & editable text frames + speaker notes
        assert abs(prs.slide_width.inches - 13.333) < 0.05
        assert abs(prs.slide_height.inches - 7.5) < 0.05
        all_slide_text = "\n".join(
            sh.text_frame.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame
        )
        assert len(all_slide_text) > 200
        assert prs.slides[1].has_notes_slide and prs.slides[1].notes_slide.notes_text_frame.text.strip()

    # Deck 3: Generated from a Seminar draft (no attendance, marks, or signature lines leaked)
    sem_id = client.post("/api/tools/assignments/drafts", json={"reportType": "seminar"}).json()["id"]
    client.put(
        f"/api/tools/assignments/drafts/{sem_id}",
        json={
            "academicYear": "2026-2027",
            "title": "Federated Learning for Healthcare Privacy",
            "studentName": "S. PRESENTER",
            "sections": {
                "1": "Federated learning trains models without centralizing patient records.",
                "4": "Clients exchange encrypted gradient updates with a coordinator.",
                "5": "Applied in multi-hospital radiology and ECG diagnostics.",
            },
        },
    )
    g3 = client.post(
        "/api/tools/ppt/generate",
        json={"sourceDraftId": sem_id, "slideCount": 7, "simplicity": "Balanced", "tone": "Formal"},
    )
    assert g3.status_code == 200
    exp3 = client.post(f"/api/tools/ppt/decks/{g3.json()['id']}/export/pptx")
    assert exp3.status_code == 200
    prs3 = Presentation(io.BytesIO(exp3.content))
    assert len(prs3.slides) == 7
    txt3 = "\n".join(sh.text_frame.text for sl in prs3.slides for sh in sl.shapes if sh.has_text_frame)
    assert "Federated Learning" in txt3
    assert "Marks Obtained" not in txt3
    assert "Signature of the Faculty" not in txt3


def test_gemini_aq_key_dual_gateway_fallback(monkeypatch):
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "AQ.SyntheticTestKeyForGatewayFallback12345")
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    ai_mod._gemini_route_cache.clear()

    called = []

    async def fake_post(client, base_url, model, api_key, body):
        assert "temperature" not in body.get("generationConfig", {})
        called.append((base_url, model))
        if base_url == ai_mod.GEMINI_STUDIO_BASE:
            return httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED"}})
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]},
        )

    monkeypatch.setattr(ai_mod, "_post_gemini_generate", fake_post)
    out = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out == {"ok": True}
    assert called == [
        (ai_mod.GEMINI_STUDIO_BASE, ai_mod.DEFAULT_GEMINI_MODEL),
        (ai_mod.GEMINI_VERTEX_EXPRESS_BASE, ai_mod.DEFAULT_GEMINI_MODEL),
    ]

    # Second call uses cached Vertex gateway + model directly without wasting a 403 probe!
    called.clear()
    out2 = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out2 == {"ok": True}
    assert called == [(ai_mod.GEMINI_VERTEX_EXPRESS_BASE, ai_mod.DEFAULT_GEMINI_MODEL)]


def test_gemini_404_model_fallback_and_thought_part_filtering(monkeypatch):
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "AQ.SyntheticModelFallbackKey67890")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)
    ai_mod._gemini_route_cache.clear()

    attempts = []

    async def fake_post(client, base_url, model, api_key, body):
        attempts.append((base_url, model))
        if base_url == ai_mod.GEMINI_STUDIO_BASE:
            return httpx.Response(
                400,
                json={"error": {"status": "INVALID_ARGUMENT", "message": "API key not valid."}},
            )
        if model in ("gemini-2.5-flash", "gemini-3.5-flash-lite"):
            return httpx.Response(
                404,
                json={"error": {"status": "NOT_FOUND", "message": f"models/{model} is not found."}},
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"thought": True, "text": "Internal reasoning that is not JSON"},
                                {"text": '{"resolvedModel": "gemini-3.8-flash"}'},
                            ]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(ai_mod, "_post_gemini_generate", fake_post)
    out = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out == {"resolvedModel": "gemini-3.8-flash"}
    assert attempts == [
        (ai_mod.GEMINI_STUDIO_BASE, "gemini-2.5-flash"),
        (ai_mod.GEMINI_VERTEX_EXPRESS_BASE, "gemini-2.5-flash"),
        (ai_mod.GEMINI_VERTEX_EXPRESS_BASE, "gemini-3.5-flash-lite"),
        (ai_mod.GEMINI_VERTEX_EXPRESS_BASE, "gemini-3.8-flash"),
    ]

    # Subsequent request goes directly to cached working (vertex, gemini-3.8-flash) route
    attempts.clear()
    out2 = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out2 == {"resolvedModel": "gemini-3.8-flash"}
    assert attempts == [(ai_mod.GEMINI_VERTEX_EXPRESS_BASE, "gemini-3.8-flash")]


