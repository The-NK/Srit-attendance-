import io
from unittest.mock import AsyncMock

from pptx import Presentation


def test_ai_key_missing_mocked_privacy_and_edit_rerender(client, monkeypatch, offline_research):
    import portal.pdf_engine.planner as planner_mod

    offline_research.extend({"title": [f"Microgrid Fault Isolation {aspect}"], "DOI": f"10.1234/microgrid{i}",
        "abstract": "Microgrid fault isolation separates a faulted feeder from the healthy network. "
                    "Protection relays detect the fault current and open breakers so that the microgrid "
                    "keeps supplying its remaining loads during fault isolation."}
        for i, aspect in enumerate(("Methods", "Schemes", "Strategies")))

    did = client.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"}).json()["id"]
    client.put(
        f"/api/tools/assignments/drafts/{did}",
        json={
            "contentSource": "ai",
            "inputMode": "topic",
            "topicInput": "Microgrid Fault Isolation",
            "totalPages": 6,
            "branchCode": "EEE",
            "academicYear": "2026-2027",
            "studentName": "PRIVATE_STUDENT_NAME_XYZ",
            "rollNumber": "234G1A9988",
            "coordinatorName": "PRIVATE_STAFF_XYZ",
            "courseTitle": "Power Systems",
            "courseCode": "23EE501",
            "courseType": "Theory",
            "classLine": "III B.Tech, I Sem, Sec A",
            "regulation": "SRIT R23",
        },
    )

    # 1. With no API keys configured, AI PDF generation fails cleanly (422) without losing form inputs
    r_no_key = client.post(f"/api/tools/assignments/drafts/{did}/render-pdf", json={"action": "generate"})
    assert r_no_key.status_code == 422
    assert "AI service is not configured" in r_no_key.json()["detail"]

    # 2. Mocked AI call verifies prompt privacy (NO student name, roll, or staff sent to AI!)
    captured_payloads = []

    def _microgrid_para(pid: int, sec_i: int, p_i: int, req: str, words_needed: int) -> str:
        from tests.test_pdf_contracts import _gen_unique_para

        return _gen_unique_para("microgrid protection", pid, sec_i, p_i, req, words_needed)

    async def fake_provider(instruction, payload, search=False):
        captured_payloads.append(str(payload))
        if search:
            return [
                {
                    "text": "Verified microgrid protection reading notes.",
                    "annotations": [
                        {"type": "url_citation", "url": "https://example.org/microgrid", "title": "IEEE Microgrid Protection Guide"},
                        {"type": "url_citation", "url": "https://www.nist.gov/smartgrid", "title": "NIST Smart Grid Reliability Framework"},
                        {"type": "url_citation", "url": "https://openstax.org/books/physics", "title": "OpenStax Engineering Electromagnetism"},
                    ],
                }
            ]
        if "finalTitle" not in payload:
            return {
                "title": "Microgrid Fault Isolation Study",
                "spellingSuggestion": "",
                "chapter3": "Fault Isolation",
                "abstract": [
                    _microgrid_para(0, 0, 0, "microgrid protection scope", 65),
                    _microgrid_para(0, 0, 1, "relay coordination design", 65),
                ],
                "conclusion": [
                    _microgrid_para(9, 0, 0, "fault clearing summary", 70),
                    _microgrid_para(9, 0, 1, "operational recommendations", 70),
                ],
            }
        pages_out = []
        for sp in payload["pages"]:
            pid = sp["pageId"]
            n_req = max(1, len(sp["requirements"]))
            tw = sp.get("targetWords", 240)
            secs = []
            for i, req in enumerate(sp["requirements"]):
                if pid == 0:
                    paras = [
                        _microgrid_para(pid, i, 0, req, 52),
                        _microgrid_para(pid, i, 1, req, 76),
                        _microgrid_para(pid, i, 2, req, 76),
                    ]
                elif req == "Results & Benefits":
                    w_each = max(24, int((tw * 0.84) / (n_req * 2)))
                    paras = [
                        "A proposed test compares isolation delay across feeder zones [1]. "
                        + _microgrid_para(pid, i, 0, req, max(18, w_each - 10)),
                        "Check whether the protection remains selective during islanding transitions. "
                        + _microgrid_para(pid, i, 1, req, max(18, w_each - 8)),
                    ]
                elif n_req >= 3:
                    w_one = max(28, int((tw * 0.86) / n_req))
                    paras = [_microgrid_para(pid, i, 0, req, w_one)]
                else:
                    w_each = max(32, int((tw * 0.88) / (n_req * 2)))
                    paras = [
                        _microgrid_para(pid, i, 0, req, w_each),
                        _microgrid_para(pid, i, 1, req, w_each),
                    ]
                secs.append({"heading": f"Protection Analysis {pid + 1}-{i + 1}", "paragraphs": paras})
            pages_out.append(
                {
                    "pageId": pid,
                    "sections": secs,
                    "nodes": [f"Detect {pid + 1}", "Classify Fault", "Isolate Zone", "Restore Bus"] if sp["draw"] else [],
                    "caption": f"Methodology flow for microgrid fault isolation stage {pid + 1}." if sp["draw"] else "",
                }
            )
        from tests.test_pdf_contracts import _diagram

        for spec, page in zip(payload["pages"], pages_out):
            if spec["draw"]:
                page["diagram"] = _diagram(spec, page["nodes"])
                page["caption"] = "Protecting a microgrid during a feeder fault."
        return {"pages": pages_out}

    monkeypatch.setattr(planner_mod, "provider_call", fake_provider)
    r_gen = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf",
        json={"action": "generate", "style": "modern", "includeAll": True},
    )
    assert r_gen.status_code == 200, r_gen.text
    assert captured_payloads
    joined_prompts = "\n".join(captured_payloads)
    assert "PRIVATE_STUDENT_NAME_XYZ" not in joined_prompts
    assert "234G1A9988" not in joined_prompts
    assert "PRIVATE_STAFF_XYZ" not in joined_prompts

    # 3. Student edits generated prose and re-renders ALL 3 styles with ZERO AI calls!
    plan = r_gen.json()["reportPlan"]
    edited_sentence = "Student edited paragraph preserved verbatim across all three styles."
    plan["body"][0][2][0] = ["p", edited_sentence + " " + plan["body"][0][2][0][1]]
    assert client.put(f"/api/tools/assignments/drafts/{did}", json={"reportPlan": plan}).status_code == 200

    ai_calls_before = len(captured_payloads)
    r_re = client.post(
        f"/api/tools/assignments/drafts/{did}/render-pdf",
        json={"action": "rerender", "style": "classic", "includeAll": True},
    )
    assert r_re.status_code == 200, r_re.text
    assert len(captured_payloads) == ai_calls_before  # ZERO extra AI calls!
    from pypdf import PdfReader

    for st in ("modern", "classic", "original"):
        pdf_bytes = client.get(r_re.json()["variants"][st]["downloadUrl"]).content
        txt = " ".join(pg.extract_text() or "" for pg in PdfReader(io.BytesIO(pdf_bytes)).pages)
        assert edited_sentence in " ".join(txt.split())



def test_cross_student_data_isolation(client, second_client, monkeypatch):
    monkeypatch.setenv("ENABLE_NOTES_SHARING", "true")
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


def test_notes_sharing_upload_validation_filters_rating_report_delete(client, second_client, monkeypatch):
    monkeypatch.setenv("ENABLE_NOTES_SHARING", "true")
    # 1. Spoofed PDF rejected by magic-byte check
    bad = client.post(
        "/api/tools/notes",
        files={"file": ("fake.pdf", b"NOT_A_REAL_PDF_HEADER", "application/pdf")},
        data={"title": "Spoofed PDF", "subject": "OS", "branchCode": "CSE", "semester": "3-1"},
    )
    assert bad.status_code == 400

    # 2. Valid PDF & TXT uploads succeed
    from pypdf import PdfWriter

    pdf_buffer = io.BytesIO()
    pdf_writer = PdfWriter()
    pdf_writer.add_blank_page(width=612, height=792)
    pdf_writer.write(pdf_buffer)
    up1 = client.post(
        "/api/tools/notes",
        files={"file": ("os_unit3.pdf", pdf_buffer.getvalue(), "application/pdf")},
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
    assert dl.status_code == 200 and dl.content == pdf_buffer.getvalue()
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


def test_ai_assistant_honest_college_guard_and_verified_notices(client, author_headers, monkeypatch):
    monkeypatch.setenv("ENABLE_AI_ASSISTANT", "true")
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
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "1")
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(ai_mod, "router", ai_mod.Router())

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
        (ai_mod.GEMINI_VERTEX_EXPRESS_BASE, "gemini-3.8-flash"),
    ]

    # Second call uses cached Vertex gateway + model directly without wasting a 403 probe!
    called.clear()
    out2 = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out2 == {"ok": True}
    assert called == [(ai_mod.GEMINI_VERTEX_EXPRESS_BASE, "gemini-3.8-flash")]


def test_gemini_404_model_fallback_and_thought_part_filtering(monkeypatch):
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "AQ.SyntheticModelFallbackKey67890")
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "1")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)
    monkeypatch.setattr(ai_mod, "router", ai_mod.Router())

    attempts = []

    async def fake_post(client, base_url, model, api_key, body):
        attempts.append((base_url, model))
        if base_url == ai_mod.GEMINI_STUDIO_BASE:
            return httpx.Response(
                400,
                json={"error": {"status": "INVALID_ARGUMENT", "message": "API key not valid."}},
            )
        if model in ("gemini-2.5-flash", "gemini-helium"):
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
        (ai_mod.GEMINI_STUDIO_BASE, "gemini-helium"),
        (ai_mod.GEMINI_VERTEX_EXPRESS_BASE, "gemini-3.8-flash"),
    ]

    # Subsequent request goes directly to cached working (vertex, gemini-3.8-flash) route
    attempts.clear()
    out2 = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out2 == {"resolvedModel": "gemini-3.8-flash"}
    assert attempts == [(ai_mod.GEMINI_VERTEX_EXPRESS_BASE, "gemini-3.8-flash")]


def test_gemini_503_model_failover_and_cooldown(monkeypatch):
    """When primary Gemini model returns HTTP 503 high demand, automatically fail over to next healthy model
    and cool down the overloaded model so subsequent student requests skip it directly."""
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSynthetic503FailoverKey111111")
    monkeypatch.delenv("GEMINI_API_KEYS", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY_2", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(ai_mod, "router", ai_mod.Router())
    ai_mod._key_cooldown_until.clear()

    async def no_sleep(_attempt):
        return None

    monkeypatch.setattr(ai_mod, "_backoff_sleep", no_sleep)
    seen = []

    async def fake_post(client, base_url, model, api_key, body):
        seen.append((base_url, model))
        if model == "gemini-helium":
            return httpx.Response(
                503,
                json={"error": {"message": "This model is currently experiencing high demand."}},
            )
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": f'{{"used": "{model}"}}'}]}}]},
        )

    monkeypatch.setattr(ai_mod, "_post_gemini_generate", fake_post)
    out = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out == {"used": "gemini-3.8-flash"}
    assert seen == [
        (ai_mod.GEMINI_STUDIO_BASE, "gemini-helium"),
        (ai_mod.GEMINI_STUDIO_BASE, "gemini-3.8-flash"),
    ]

    # Next student goes straight to gemini-3.8-flash without hitting the overloaded 503 model again!
    seen.clear()
    out2 = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out2 == {"used": "gemini-3.8-flash"}
    assert seen == [(ai_mod.GEMINI_STUDIO_BASE, "gemini-3.8-flash")]


def test_gemini_multi_key_rotation_on_429_and_key_env_parsing(monkeypatch):
    """Support GEMINI_API_KEY + GEMINI_API_KEY_2 + GEMINI_API_KEYS; rotate seamlessly when one key hits 429."""
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticMultiKeyOne111111")
    monkeypatch.setenv("GEMINI_API_KEY_2", "AIzaSyntheticMultiKeyTwo222222")
    monkeypatch.setenv("GEMINI_API_KEYS", "AIzaSyntheticMultiKeyTwo222222, AIzaSyntheticMultiKeyThree333333")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(ai_mod, "router", ai_mod.Router())
    ai_mod._key_cooldown_until.clear()
    ai_mod._key_rr_counter = 0

    status = ai_mod.get_ai_provider_status()
    assert status["geminiKeyCount"] == 3

    async def no_sleep(_attempt):
        return None

    monkeypatch.setattr(ai_mod, "_backoff_sleep", no_sleep)
    used_keys = []

    async def fake_post(client, base_url, model, api_key, body):
        used_keys.append(api_key)
        if api_key == "AIzaSyntheticMultiKeyOne111111":
            return httpx.Response(429, json={"error": {"message": "RESOURCE_EXHAUSTED"}})
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]},
        )

    monkeypatch.setattr(ai_mod, "_post_gemini_generate", fake_post)
    out = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out == {"ok": True}
    assert used_keys == ["AIzaSyntheticMultiKeyOne111111", "AIzaSyntheticMultiKeyTwo222222"]


def test_gemini_three_keys_429_falls_back_to_next_model(monkeypatch):
    """When all 3 Gemini keys hit HTTP 429 on primary model (e.g. shared project or per-model quota),
    cool down that model and fall back immediately to the next healthy Gemini model instead of looping."""
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticKeyA1111111111")
    monkeypatch.setenv("GEMINI_API_KEY_2", "AIzaSyntheticKeyB2222222222")
    monkeypatch.setenv("GEMINI_API_KEY_3", "AIzaSyntheticKeyC3333333333")
    monkeypatch.delenv("GEMINI_API_KEYS", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(ai_mod, "router", ai_mod.Router())
    ai_mod._key_cooldown_until.clear()
    ai_mod._key_rr_counter = 0

    async def no_sleep(_attempt):
        return None

    monkeypatch.setattr(ai_mod, "_backoff_sleep", no_sleep)
    attempts = []

    async def fake_post(client, base_url, model, api_key, body):
        attempts.append((api_key, model))
        if model == "gemini-helium":
            return httpx.Response(429, json={"error": {"message": "RESOURCE_EXHAUSTED"}})
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": f'{{"fallbackModel": "{model}"}}'}]}}]},
        )

    monkeypatch.setattr(ai_mod, "_post_gemini_generate", fake_post)
    out = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out == {"fallbackModel": "gemini-3.8-flash"}
    # Each key is tried once on the exhausted model, then the model's breaker opens.
    assert [m for _,m in attempts] == ["gemini-helium"] * 3 + ["gemini-3.8-flash"]
    assert len({k for k, m in attempts if m == "gemini-helium"}) == 3
    assert not ai_mod.router.health["gemini-helium"].healthy


def _isolate_synthetic_provider_env(monkeypatch):
    """Keep provider tests on synthetic credentials, independent of the host environment."""
    import os
    from portal.ai_provider import is_provider_key_variable

    for name in list(os.environ):
        if is_provider_key_variable(name) or name.startswith(("GEMINI_API_KEY", "OPENAI_API_KEY")):
            monkeypatch.delenv(name, raising=False)
    for name in ("GEMINI_API_KEYS", "OPENAI_API_KEYS", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_cross_provider_failover_gemini_503_to_openai(monkeypatch):
    """Mocked Gemini 503 fails over to OpenAI only when paid providers are explicitly allowed."""
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    _isolate_synthetic_provider_env(monkeypatch)
    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticGeminiDown11111")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-SyntheticBackupOpenAIKey1234567890")
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "1")
    monkeypatch.setattr(ai_mod, "router", ai_mod.Router())
    ai_mod._key_cooldown_until.clear()

    async def no_sleep(_attempt):
        return None

    monkeypatch.setattr(ai_mod, "_backoff_sleep", no_sleep)

    async def fake_gemini(client, base_url, model, api_key, body):
        return httpx.Response(503, json={"error": {"message": "High demand"}})

    async def fake_openai(client, url, model, api_key, system_prompt, user_prompt):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"provider": "openai-backup"}'}}]},
        )

    monkeypatch.setattr(ai_mod, "_post_gemini_generate", fake_gemini)
    monkeypatch.setattr(ai_mod, "_post_openai_chat", fake_openai)

    out = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out == {"provider": "openai-backup"}


def test_paid_provider_gate_blocks_mocked_openai_failover(monkeypatch):
    """Production paid-provider restriction keeps a mocked OpenAI backup unused."""
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    _isolate_synthetic_provider_env(monkeypatch)
    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticGeminiDown11111")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-SyntheticBackupOpenAIKey1234567890")
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "0")
    monkeypatch.setattr(ai_mod, "router", ai_mod.Router())
    ai_mod._key_cooldown_until.clear()
    openai_calls = []

    async def no_sleep(_attempt):
        return None

    monkeypatch.setattr(ai_mod, "_backoff_sleep", no_sleep)

    async def fake_gemini(client, base_url, model, api_key, body):
        return httpx.Response(503, json={"error": {"message": "High demand"}})

    async def fake_openai(client, url, model, api_key, system_prompt, user_prompt):
        openai_calls.append(model)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"provider": "openai-backup"}'}}]},
        )

    monkeypatch.setattr(ai_mod, "_post_gemini_generate", fake_gemini)
    monkeypatch.setattr(ai_mod, "_post_openai_chat", fake_openai)

    try:
        asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    except ai_mod.AIProviderError:
        pass
    else:
        raise AssertionError("Paid failover ran while SRIT_ALLOW_PAID_PROVIDERS=0")
    assert openai_calls == []


def test_ai_concurrency_queue_and_grounded_source_cache(monkeypatch):
    """Verify AI_MAX_CONCURRENT limits simultaneous upstream LLM calls and grounded topic research is cached."""
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticQueueAndCacheKey1234")
    monkeypatch.delenv("GEMINI_API_KEYS", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY_2", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("AI_MAX_CONCURRENT", "2")
    monkeypatch.setattr(ai_mod, "router", ai_mod.Router())
    ai_mod._key_cooldown_until.clear()
    ai_mod._grounded_source_cache.clear()

    in_flight = 0
    max_seen = 0

    extra_sources = []

    async def fake_post(client, base_url, model, api_key, body):
        nonlocal in_flight, max_seen
        in_flight += 1
        max_seen = max(max_seen, in_flight)
        await asyncio.sleep(0.03)
        in_flight -= 1
        if body.get("tools"):
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {"parts": [{"text": "Smart grid telemetry improves voltage stability."}]},
                            "groundingMetadata": {
                                "groundingChunks": [
                                    {"web": {"uri": "https://www.nist.gov/smartgrid", "title": "NIST Smart Grid"}},
                                    *extra_sources,
                                ]
                            },
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"ok": 1}'}]}}]})

    monkeypatch.setattr(ai_mod, "_post_gemini_generate", fake_post)

    async def run_all():
        results = await asyncio.gather(*(ai_mod._call_llm_json("sys", f"u{i}") for i in range(6)))
        assert len(results) == 6 and all(r == {"ok": 1} for r in results)

        # Partial results must not block a fresh lookup for the same topic.
        call_count_before = {"n": 0}
        orig_fake = fake_post

        async def counting_post(client, base_url, model, api_key, body):
            call_count_before["n"] += 1
            return await orig_fake(client, base_url, model, api_key, body)

        monkeypatch.setattr(ai_mod, "_post_gemini_generate", counting_post)
        s1, f1 = await ai_mod.call_llm_grounded_sources("Smart Grid IoT")
        s2, f2 = await ai_mod.call_llm_grounded_sources("  smart   grid iot  ")
        assert s1 == s2 and len(s1) == 1
        assert f1 == f2 and "voltage stability" in f1
        assert call_count_before["n"] == 2

        extra_sources.extend(
            {"web": {"uri": f"https://example.org/{i}", "title": f"Grid study {i}"}}
            for i in range(2)
        )
        complete = await ai_mod.call_llm_grounded_sources("Smart Grid IoT")
        assert len(complete[0]) == 3
        assert await ai_mod.call_llm_grounded_sources(" smart GRID iot ") == complete
        assert call_count_before["n"] == 3

    asyncio.run(run_all())
    assert max_seen <= 2


def test_gemini_low_thinking_fallback_and_dead_model_cache(monkeypatch):
    """Verify fast thinkingConfig is injected (LOW for 3.x/Helium), safely stripped on 400 rejection,
    and 404 dead models are cached so subsequent calls skip them immediately."""
    import asyncio
    import httpx
    import portal.ai_provider as ai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticLowThinkingKey12345")
    monkeypatch.delenv("GEMINI_API_KEYS", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY_2", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(ai_mod, "router", ai_mod.Router())
    ai_mod._key_cooldown_until.clear()

    seen_calls = []

    async def fake_post(client, base_url, model, api_key, body):
        has_thinking = "thinkingConfig" in (body.get("generationConfig") or {})
        seen_calls.append((model, has_thinking))
        if model == "gemini-helium":
            return httpx.Response(404, json={"error": {"message": "Not found"}})
        if model == "gemini-3.8-flash" and has_thinking:
            return httpx.Response(400, json={"error": {"message": "thinkingConfig is not supported on this endpoint"}})
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"fast": true}'}]}}]},
        )

    monkeypatch.setattr(ai_mod, "_post_gemini_generate", fake_post)
    out = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out == {"fast": True}
    # Saw 404 on gemini-helium (with thinking), then 400 on 3.8-flash (with thinking), then 200 retry without thinking
    assert seen_calls == [
        ("gemini-helium", True),
        ("gemini-3.8-flash", True),
        ("gemini-3.8-flash", False),
    ]
    assert not ai_mod.router.health["gemini-helium"].healthy

    # Even if route cache is cleared, dead 404 model is skipped immediately!
    seen_calls.clear()
    out2 = asyncio.run(ai_mod._call_llm_json("sys", "usr"))
    assert out2 == {"fast": True}
    assert all(m != "gemini-helium" for m, _ in seen_calls)


def test_ppt_ai_slide_count_reconciliation_and_ai_single_slide_regen(client, monkeypatch):
    """Verify PPT generation preserves AI slides when count drifts slightly, and single-slide regen uses AI."""
    import portal.ai_provider as ai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticPptKey123456789")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    # Verify lenient JSON recovery tolerates prose wrapper, trailing comma, AND unescaped inner double quotes
    parsed = ai_mod._parse_llm_json_lenient('Sure, here is the JSON:\n```json\n{"ok": true, "items": [1, 2,],}\n```')
    assert parsed == {"ok": True, "items": [1, 2]}
    parsed_q = ai_mod._parse_llm_json_lenient('{"text": "The "Adaptive" relay trips at 12 ms.", "ok": true}')
    assert parsed_q == {"text": 'The "Adaptive" relay trips at 12 ms.', "ok": True}

    async def fake_llm_json(sys_p, usr_p, timeout=60.0):
        payload = __import__("json").loads(usr_p)
        if "exactSlideCount" in payload:
            # Deliberately return 7 slides when 6 were requested (tests reconciliation without discarding AI slides!)
            return {
                "slides": [
                    {"title": "Edge AI Inference", "subtitle": "ECE Seminar", "layout": "title", "bullets": [], "speakerNotes": "Intro"},
                    {"title": "Agenda", "layout": "agenda", "bullets": ["Motivation", "Quantization", "Benchmarks"], "speakerNotes": "Agenda"},
                    {"title": "INT8 Quantization", "layout": "content", "bullets": ["4x memory shrink", "Sub-1% accuracy drop"], "speakerNotes": "Quant"},
                    {"title": "Architecture Flow", "layout": "diagram", "bullets": ["Low latency pipeline"], "diagram": {"type": "flow", "title": "Edge Flow", "nodes": [{"label": "Sensor"}, {"label": "NPU"}, {"label": "Actuator"}]}, "speakerNotes": "Flow"},
                    {"title": "Hardware Table", "layout": "table", "table": {"headers": ["Device", "TOPS", "Power"], "rows": [["Jetson", "40", "15W"], ["Coral", "4", "2W"]]}, "speakerNotes": "Bench"},
                    {"title": "Extra Slide Beyond Count", "layout": "content", "bullets": ["Extra detail"], "speakerNotes": "Extra"},
                    {"title": "Thank You", "layout": "closing", "bullets": ["Questions welcome"], "speakerNotes": "Close"},
                ]
            }
        # Single-slide AI regeneration
        return {
            "slide": {
                "title": "Quantization & Pruning Deep Dive",
                "subtitle": "AI-Refined Slide",
                "layout": "content",
                "bullets": [
                    "Post-training INT8 cuts SRAM footprint by 75%",
                    "Structured 2:4 pruning accelerates NPU throughput by 1.8x",
                    "Calibration dataset of 500 samples preserves top-1 accuracy",
                ],
                "speakerNotes": "Highlight concrete latency and power numbers for viva.",
            }
        }

    monkeypatch.setattr(ai_mod, "_call_llm_json", fake_llm_json)

    async def no_grounded_sources(topic, timeout=16.0):
        return [], ""

    monkeypatch.setattr(ai_mod, "call_llm_grounded_sources", no_grounded_sources)

    r = client.post(
        "/api/tools/ppt/generate",
        json={"topic": "Edge AI Inference", "slideCount": 6, "simplicity": "Balanced", "tone": "Technical"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["aiUsed"] is True
    assert len(body["deck"]["slides"]) == 6
    assert body["deck"]["slides"][0]["layout"] == "title"
    assert body["deck"]["slides"][-1]["layout"] == "closing"
    assert body["deck"]["slides"][2]["title"] == "INT8 Quantization"

    # Now test real AI single-slide regeneration
    did = body["id"]
    r_reg = client.post(
        f"/api/tools/ppt/decks/{did}/regenerate-slide",
        json={"slideIndex": 2, "guidance": "Add concrete INT8 and pruning numbers"},
    )
    assert r_reg.status_code == 200, r_reg.text
    reg_body = r_reg.json()
    assert reg_body["aiUsed"] is True
    assert reg_body["slide"]["title"] == "Quantization & Pruning Deep Dive"
    assert any("75%" in b for b in reg_body["slide"]["bullets"])


def test_notes_inline_preview_and_download_count_isolation(client, monkeypatch):
    monkeypatch.setenv("ENABLE_NOTES_SHARING", "true")
    """Verify inline preview serves PDF/TXT with Content-Disposition: inline without inflating download counts."""
    r_up = client.post(
        "/api/tools/notes",
        data={
            "title": "Operating Systems Deadlock Notes",
            "subject": "Operating Systems",
            "branchCode": "CSE",
            "semester": "2-2",
            "description": "Banker's algorithm worked example",
        },
        files={"file": ("deadlocks.txt", b"Banker's Algorithm Safe Sequence Example\nP1 -> P3 -> P0", "text/plain")},
    )
    assert r_up.status_code == 201, r_up.text
    note_id = r_up.json()["id"]

    # Listing reports canPreview + previewUrl
    lst = client.get("/api/tools/notes?branch=CSE").json()["notes"]
    item = next(n for n in lst if n["id"] == note_id)
    assert item["canPreview"] is True
    assert item["previewUrl"] == f"/api/tools/notes/{note_id}/preview"
    assert item["downloads"] == 0

    # Preview returns inline content WITHOUT incrementing download count
    r_prev = client.get(f"/api/tools/notes/{note_id}/preview")
    assert r_prev.status_code == 200
    assert "inline;" in r_prev.headers.get("content-disposition", "")
    assert b"Banker's Algorithm" in r_prev.content

    lst_after_prev = client.get("/api/tools/notes?branch=CSE").json()["notes"]
    item_after_prev = next(n for n in lst_after_prev if n["id"] == note_id)
    assert item_after_prev["downloads"] == 0

    # Download DOES increment download count
    r_dl = client.get(f"/api/tools/notes/{note_id}/download")
    assert r_dl.status_code == 200
    assert "attachment;" in r_dl.headers.get("content-disposition", "")
    lst_after_dl = client.get("/api/tools/notes?branch=CSE").json()["notes"]
    item_after_dl = next(n for n in lst_after_dl if n["id"] == note_id)
    assert item_after_dl["downloads"] == 1


def test_optional_profile_consent_and_owner_isolation(client, second_client):
    record = {"name": "Example Learner", "rollNumber": "000123", "branchCode": "CAD", "consentToReuse": False}
    assert client.post("/api/tools/profile", json=record).status_code == 400
    record["consentToReuse"] = True
    assert client.post("/api/tools/profile", json=record).status_code == 200
    assert client.get("/api/tools/me").json()["profile"]["rollNumber"] == "000123"
    assert second_client.get("/api/tools/me").json()["profile"] is None
    assert client.delete("/api/tools/profile").status_code == 200
    assert client.get("/api/tools/me").json()["profile"] is None
