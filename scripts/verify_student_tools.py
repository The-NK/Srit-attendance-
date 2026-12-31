"""Verify live presentations and assistant responses, accounts, notes and attendance.

Uses an isolated database and fictional accounts. Attendance uses a synthetic
college response; no real student credentials are required.
"""

import argparse
import io
import json
import os
import secrets
import sys
import tempfile
import time
import traceback
import uuid
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def run(root, live):
    import main
    from fastapi.testclient import TestClient
    from pptx import Presentation
    from reportlab.pdfgen.canvas import Canvas
    from portal.ai_provider import get_ai_provider_status

    root.mkdir(parents=True, exist_ok=True)
    results = {}

    from portal.ai_provider import _get_gemini_api_keys, _get_openai_api_keys

    def save(name, value):
        text = json.dumps(value, ensure_ascii=False, indent=2)
        for secret in [*_get_gemini_api_keys(), *_get_openai_api_keys()]:
            if secret:
                text = text.replace(secret, "[REDACTED]")
        (root / name).write_text(text, encoding="utf-8")

    def expect(response, *codes):
        codes = codes or (200,)
        assert response.status_code in codes, (
            f"{response.request.method} {response.request.url.path}: "
            f"HTTP {response.status_code}: {response.text[:700]}"
        )
        return response

    def section(name, fn):
        started = time.monotonic()
        try:
            detail = fn()
            results[name] = {"status": "passed", "detail": detail}
        except Exception as exc:
            results[name] = {
                "status": "failed",
                "detail": f"{type(exc).__name__}: {exc}",
            }
            traceback.print_exc()
        results[name]["seconds"] = round(time.monotonic() - started, 2)
        print(name, results[name]["status"], results[name]["seconds"], flush=True)
        save("results.json", results)

    with ExitStack() as stack:
        a = stack.enter_context(TestClient(main.app, base_url="http://localhost:8000"))
        b = stack.enter_context(TestClient(main.app, base_url="http://localhost:8000"))
        password = secrets.token_urlsafe(18)
        email = f"verify-{uuid.uuid4().hex}@example.com"

        def authentication():
            expect(a.post("/api/tools/auth/register", json={
                "email": email, "password": password, "displayName": "Verification Student",
            }))
            me = expect(a.get("/api/tools/me")).json()
            assert me["isAuthenticatedUser"] and me["user"]["email"] == email
            expect(b.post("/api/tools/auth/register", json={
                "email": f"other-{uuid.uuid4().hex}@example.com",
                "password": secrets.token_urlsafe(18), "displayName": "Other Student",
            }))
            old_cookies = dict(a.cookies)
            expect(a.post("/api/tools/auth/logout"))
            assert not expect(a.get("/api/tools/me")).json()["isAuthenticatedUser"]
            replay = TestClient(main.app, base_url="http://localhost:8000")
            for k, v in old_cookies.items():
                replay.cookies.set(k, v)
            assert not expect(replay.get("/api/tools/me")).json()["isAuthenticatedUser"]
            replay.close()
            expect(a.post("/api/tools/auth/login", json={
                "email": email, "password": password + "-wrong",
            }), 400, 401, 403)
            expect(a.post("/api/tools/auth/login", json={"email": email, "password": password}))
            assert expect(a.get("/api/tools/me")).json()["isAuthenticatedUser"]
            return "Registration, duplicate isolation, logout, revoked-session rejection, wrong-password rejection and login."

        def notes():
            stream = io.BytesIO()
            canvas = Canvas(stream)
            for i in range(2):
                canvas.drawString(72, 720, f"Verification notes: tidal energy, page {i + 1}")
                canvas.showPage()
            canvas.save()
            content = stream.getvalue()
            metadata = {
                "title": "Tidal energy verification notes",
                "subject": "Renewable Energy",
                "branchCode": "MEC",
                "semester": "3-1",
                "description": "Synthetic verification document",
            }
            url = "/api/tools/notes"
            nid = expect(a.post(url, files={"file": ("tidal.pdf", content, "application/pdf")},
                                data=metadata), 201).json()["id"]
            found = expect(b.get(url, params={"q": "tidal", "branch": "MEC"})).json()
            assert nid in json.dumps(found)
            assert expect(b.get(f"{url}/{nid}/download")).content == content
            assert expect(b.get(f"{url}/{nid}/preview")).content == content
            image = expect(b.get(f"{url}/{nid}/preview/pages/2"))
            assert image.content.startswith(b"\x89PNG")
            expect(b.post(f"{url}/{nid}/rate", json={"rating": 4}))
            expect(b.post(f"{url}/{nid}/rate", json={"rating": 5}))
            expect(b.post(f"{url}/{nid}/rate", json={"rating": 6}), 422)
            expect(b.delete(f"{url}/{nid}"), 403, 404)
            expect(a.post(url, files={"file": ("bad.pdf", b"not a pdf", "application/pdf")},
                          data=metadata), 400, 415)
            expect(a.delete(f"{url}/{nid}"))
            expect(b.get(f"{url}/{nid}/download"), 404)
            return "PDF upload, search, shared download, preview, page rendering, rating, invalid upload rejection and owner-only deletion."

        def disabled_features():
            home = expect(a.get("/")).text
            assert 'href="/tools/assignments"' in home and 'href="/tools/ppt"' in home
            assert 'href="/tools/notes"' not in home and 'href="/tools/assistant"' not in home
            for path in (
                "/tools/notes", "/tools/assistant",
                "/static/tools/notes.js", "/static/tools/assistant.js",
                "/api/tools/notes", "/api/tools/assistant/history",
            ):
                expect(a.get(path), 404)
            expect(a.post("/api/tools/notes"), 404)
            expect(a.post("/api/tools/assistant/chat", json={"message": "hello"}), 404)
            return "Notes Sharing and AI Assistant hidden from menus and return 404 by default."

        def attendance():
            home = expect(a.get("/")).text
            assert "Check Attendance" in home
            for path in ("assignments", "ppt"):
                expect(a.get(f"/tools/{path}"))
            assert expect(a.get("/api/health")).json() == {"status": "ok"}
            expect(a.post("/api/attendance", json={"rollNumber": "234G1A3299"}), 403)
            fake = {
                "rollNumber": "234G1A3299", "name": "SYNTHETIC STUDENT",
                "branch": "", "semester": "",
                "subjects": [{"name": "ML", "held": 20, "attended": 18,
                              "percentage": 90.0, "isLab": False}],
                "overall": {"held": 20, "attended": 18, "percentage": 90.0},
            }
            with patch.object(main.session_pool, "fetch_attendance", AsyncMock(return_value=(fake, []))):
                body = expect(a.post("/api/attendance", json={"rollNumber": "234G1A3299"},
                                     headers={"Origin": "http://localhost:8000"})).json()
            assert body["name"] == "SYNTHETIC STUDENT"
            assert body["subjects"][0]["percentage"] == 90.0
            expect(a.get("/api/diagnose"), 401)
            return "Homepage, active tool pages, origin protection, synthetic attendance response and restricted diagnostics."

        def presentation():
            decks = []
            cases = [
                ("Tidal stream turbines", 6, "cobalt", "Technical"),
                ("The spread of the printing press in early modern Europe", 5, "emerald", "Formal"),
            ]
            for index, (topic, count, theme, tone) in enumerate(cases, 1):
                generated = expect(a.post("/api/tools/ppt/generate", json={
                    "topic": topic, "courseTitle": "General Studies",
                    "slideCount": count, "theme": theme, "tone": tone,
                    "presenterName": "Verification Student",
                })).json()
                save(f"presentation-{index}-generated.json", generated)
                assert generated.get("aiUsed") is True, "Presentation used an offline fallback."
                did = generated["id"]
                base = f"/api/tools/ppt/decks/{did}"
                assert len(generated["deck"]["slides"]) == count
                expect(b.get(base), 404)
                edited = expect(a.put(base, json={
                    "title": topic + " — revised", "revision": generated["revision"],
                })).json()
                regenerated = expect(a.post(base + "/regenerate-slide", json={
                    "slideIndex": 1, "revision": edited["revision"],
                    "guidance": "Explain the underlying process with a concrete example.",
                })).json()
                assert regenerated.get("aiUsed") is True, "Slide regeneration used an offline fallback."
                current = expect(a.get(base)).json()
                for slide in range(count):
                    expect(a.post(base + "/preview", json={"slideIndex": slide}))
                exported = expect(a.post(base + "/export/pptx"))
                path = root / f"presentation-{index}.pptx"
                path.write_bytes(exported.content)
                prs = Presentation(io.BytesIO(exported.content))
                assert len(prs.slides) == count
                assert abs(prs.slide_width / prs.slide_height - 16 / 9) < 0.01
                slides = []
                for slide in prs.slides:
                    texts = []
                    for shape in slide.shapes:
                        assert shape.left >= 0 and shape.top >= 0
                        assert shape.left + shape.width <= prs.slide_width + 1000
                        assert shape.top + shape.height <= prs.slide_height + 1000
                        if shape.has_text_frame and shape.text.strip():
                            texts.append(shape.text)
                    assert texts, "Exported slide has no editable text."
                    notes_text = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""
                    slides.append({"text": texts, "speakerNotes": notes_text})
                save(f"presentation-{index}-final.json", {"deck": current, "exported": slides})
                decks.append({"topic": topic, "slides": count, "theme": theme,
                              "file": path.name, "aiUsed": True})
            return decks

        def assistant():
            conversation = "verification"
            questions = [
                ("Calculate the kinetic energy of a 4 kg object moving at 3 m/s. Show the formula and units.", "physics"),
                ("What happens to that energy if the speed of the same object doubles?", "physics"),
                ("What is the exact date of the next SRIT semester examination?", "college"),
            ]
            answers = []
            for question, topic in questions:
                answer = expect(a.post("/api/tools/assistant/chat", json={
                    "conversationId": conversation, "message": question,
                    "topic": "" if topic == "college" else "Physics",
                    "answerLength": "concise",
                })).json()
                answers.append({"question": question, **answer})
                save("assistant.json", answers)
                assert answer["reply"].strip()
                if topic == "physics":
                    assert answer["aiUsed"], "Assistant did not use live AI."
            assert "18" in answers[0]["reply"]
            assert any(v in answers[1]["reply"].lower() for v in ("72", "four", "4 times", "quadruple", "4×"))
            history = expect(a.get("/api/tools/assistant/history",
                                   params={"conversationId": conversation})).json()["messages"]
            assert len(history) == 6
            other = expect(b.get("/api/tools/assistant/history",
                                 params={"conversationId": conversation})).json()["messages"]
            assert other == []
            expect(a.delete("/api/tools/assistant/history", params={"conversationId": conversation}))
            assert expect(a.get("/api/tools/assistant/history",
                                params={"conversationId": conversation})).json()["messages"] == []
            return "Live calculation, contextual follow-up, college-information question, private history and clearing."

        def notes_reactivated():
            with patch.dict(os.environ, {"ENABLE_NOTES_SHARING": "true"}):
                return notes()

        section("disabled_features", disabled_features)
        section("authentication", authentication)
        section("notes", notes_reactivated)
        section("attendance", attendance)
        if live:
            if not get_ai_provider_status()["configured"]:
                results["live"] = {"status": "failed", "detail": "No configured AI provider."}
            else:
                with patch.dict(os.environ, {"ENABLE_AI_ASSISTANT": "true"}):
                    section("assistant", assistant)
                section("presentations", presentation)
        else:
            for name in ("assistant", "presentations"):
                results[name] = {"status": "skipped", "detail": "Run with --live to use Gemini."}
        save("results.json", results)
    return results


_PROVIDER_KEY_PREFIXES = (
    "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY", "CLAUDE_API_KEY", "XAI_API_KEY",
    "GROK_API_KEY", "GROQ_API_KEY", "DEEPSEEK_API_KEY",
    "MISTRAL_API_KEY", "OPENROUTER_API_KEY",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if not args.live:
        for key in list(os.environ.keys()):
            if key.startswith(_PROVIDER_KEY_PREFIXES):
                os.environ.pop(key, None)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ.update(
            PORTAL_DATA_DIR=tmp,
            PORTAL_DB_PATH=str(Path(tmp) / "fixture.db"),
            ENABLE_STUDENT_TOOLS="true",
        )
        results = run(args.path.resolve(), args.live)
    if any(r["status"] == "failed" for r in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
