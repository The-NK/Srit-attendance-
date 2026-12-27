import asyncio
import base64
import copy
import io
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image
from pptx import Presentation

import portal.ai_provider as ai
import portal.routes_ppt as routes
from portal.db import db_session
from portal.ppt_content import SlideContentError, normalize_chart
from portal.pptx_builder import build_deck_pptx, fit_picture, preview_slide


def deck_slides(count=4):
    slides = [
        {"title": "Photosynthesis", "layout": "title", "bullets": [], "speakerNotes": "Introduce the process."},
    ]
    for i in range(1, count - 1):
        slides.append({
            "title": f"Plant process {i}",
            "layout": "content",
            "bullets": [f"Chloroplasts carry out stage {i} of photosynthesis.", "Plants convert light energy into chemical energy."],
            "speakerNotes": f"Explain stage {i} using a green leaf.",
        })
    slides.append({
        "title": "Conclusions", "layout": "closing",
        "bullets": ["Photosynthesis connects sunlight to chemical energy."],
        "speakerNotes": "Summarize the process and invite questions.",
    })
    return slides


@pytest.fixture
def mocked_ai(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticPptKey123456789")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    state = {"calls": [], "initial": deck_slides(), "repair": None, "error": None}

    async def grounded(topic, timeout=16.0):
        return [], ""

    async def fake(system, user, timeout=60.0):
        payload = json.loads(user)
        state["calls"].append(payload)
        if state["error"]:
            raise state["error"]
        if "exactSlideCount" in payload:
            return {"slides": copy.deepcopy(state["initial"])}
        if "repairSlideNumber" in payload:
            if state["repair"]:
                return state["repair"](payload)
            return {"slide": deck_slides(payload["totalSlides"])[payload["repairSlideNumber"] - 1]}
        return {"slide": {
            "title": "A revised explanation", "layout": "content",
            "bullets": ["Leaves absorb light using chlorophyll."],
            "speakerNotes": "Describe chlorophyll and light absorption.",
        }}

    monkeypatch.setattr(ai, "_call_llm_json", fake)
    monkeypatch.setattr(ai, "call_llm_grounded_sources", grounded)
    return state


def generate(client, **kwargs):
    payload = {"topic": "Photosynthesis", "slideCount": 4, **kwargs}
    return client.post("/api/tools/ppt/generate", json=payload)


def png_data(size=(300, 900)):
    stream = io.BytesIO()
    Image.new("RGB", size, (30, 120, 90)).save(stream, format="PNG")
    return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode("ascii")


def chart():
    return {
        "type": "column", "title": "Monthly rainfall", "categories": ["January", "February", "March"],
        "series": [{"name": "Rainfall", "values": [12, 18, 25]}],
        "unit": "mm", "basis": "supplied", "source": "Student-provided notes",
    }


def test_normalization_preserves_content_and_rejects_defects():
    s = deck_slides()[1]
    s["bullets"] = ["A complete sentence. " * 3]
    normalized = ai._normalize_ppt_slide(s, "Fallback", "Balanced")
    assert normalized["bullets"] == [s["bullets"][0].strip()]
    for change in (
        {"title": "Long title " * 30},
        {"bullets": []},
        {"bullets": ["x" * 221]},
        {"layout": "two_column", "leftBullets": [], "rightBullets": [], "bullets": []},
        {"bullets": ["TODO"]},
    ):
        bad = {**copy.deepcopy(s), **change}
        with pytest.raises(SlideContentError):
            ai._normalize_ppt_slide(bad, "Fallback", "Balanced")


def test_repairs_only_defective_slide_and_resolves_citations(client, mocked_ai):
    mocked_ai["initial"][1]["citations"] = ["src_1"]
    mocked_ai["initial"][2]["bullets"] = []
    r = generate(client, references=["Khan Academy Photosynthesis | https://www.khanacademy.org"])
    # The reference parser accepts plain text or a URL embedded in the reference.
    assert r.status_code == 200, r.text
    slides = r.json()["deck"]["slides"]
    assert slides[1]["title"] == mocked_ai["initial"][1]["title"]
    assert slides[1]["citations"][0]["url"] == "https://www.khanacademy.org"
    repairs = [c for c in mocked_ai["calls"] if "repairSlideNumber" in c]
    assert [c["repairSlideNumber"] for c in repairs] == [3]
    assert "Repaired 1" in r.json()["notice"]


def test_missing_slides_are_generated_individually(client, mocked_ai):
    mocked_ai["initial"] = [deck_slides()[0], deck_slides()[1], deck_slides()[3]]
    r = generate(client)
    assert r.status_code == 200, r.text
    assert len(r.json()["deck"]["slides"]) == 4
    assert [c["repairSlideNumber"] for c in mocked_ai["calls"] if "repairSlideNumber" in c] == [3]


def test_failed_generation_preserves_deck_and_resumes_checkpoint(client, mocked_ai):
    first = generate(client).json()
    did = first["id"]
    mocked_ai["calls"].clear()
    mocked_ai["initial"][2]["bullets"] = []
    mocked_ai["repair"] = lambda p: {"slide": {"title": "Broken", "layout": "content", "bullets": []}}
    failed = generate(client, deckId=did, tone="Technical")
    assert failed.status_code == 502, failed.text
    assert client.get(f"/api/tools/ppt/decks/{did}").json()["deck"] == first["deck"]
    with db_session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tool_checkpoints WHERE tool='ppt'").fetchone()[0] >= 1

    mocked_ai["calls"].clear()
    mocked_ai["repair"] = None
    resumed = generate(client, deckId=did, tone="Technical")
    assert resumed.status_code == 200, resumed.text
    assert not any("exactSlideCount" in c for c in mocked_ai["calls"])
    assert [c["repairSlideNumber"] for c in mocked_ai["calls"]] == [3]
    assert "Resumed" in resumed.json()["notice"]


@pytest.mark.parametrize("response", [{}, {"slides": []}, {"slides": "invalid"}])
def test_invalid_ai_response_never_falls_back(client, mocked_ai, response):
    mocked_ai["initial"] = response.get("slides")
    r = generate(client)
    assert r.status_code == 502, r.text
    assert client.get("/api/tools/ppt/decks").json()["decks"] == []


def test_regeneration_failure_preserves_original(client, mocked_ai, monkeypatch):
    d = generate(client).json()
    mocked_ai["error"] = ai.AIProviderError("Provider unavailable.", "AI_UNAVAILABLE", 503)
    r = client.post(f"/api/tools/ppt/decks/{d['id']}/regenerate-slide", json={"slideIndex": 1})
    assert r.status_code == 503, r.text
    assert client.get(f"/api/tools/ppt/decks/{d['id']}").json()["deck"] == d["deck"]


def test_foreign_deck_rejected_before_ai_call(client, second_client, mocked_ai):
    d = generate(client).json()
    mocked_ai["calls"].clear()
    r = generate(second_client, deckId=d["id"])
    assert r.status_code == 404
    assert mocked_ai["calls"] == []
    assert second_client.post(f"/api/tools/ppt/decks/{d['id']}/preview", json={"slideIndex": 0}).status_code == 404
    assert second_client.post(f"/api/tools/ppt/decks/{d['id']}/images", json={"data": png_data()}).status_code == 404
    assert client.get(f"/api/tools/ppt/decks/{d['id']}").json()["deck"] == d["deck"]


def test_concurrent_saves_and_generation_detect_conflicts(client, mocked_ai, monkeypatch):
    d = generate(client).json()
    url = f"/api/tools/ppt/decks/{d['id']}"
    barrier = threading.Barrier(2)

    def save(title):
        barrier.wait()
        return client.put(url, json={"title": title, "revision": d["revision"]})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, ["First edit", "Second edit"]))
    assert sorted(r.status_code for r in results) == [200, 409]

    current = client.get(url).json()
    original = ai._call_llm_json

    async def edit_during_generation(system, user, timeout=60.0):
        payload = json.loads(user)
        if "exactSlideCount" in payload:
            with db_session() as conn:
                row = conn.execute("SELECT * FROM ppt_decks WHERE id=?", (d["id"],)).fetchone()
                changed = json.loads(row["deck_json"])
                changed["title"] = "Concurrent saved edit"
                routes._update(conn, row, changed)
        return await original(system, user, timeout)

    monkeypatch.setattr(ai, "_call_llm_json", edit_during_generation)
    r = generate(client, deckId=d["id"], revision=current["revision"], tone="Simple")
    assert r.status_code == 409, r.text
    assert client.get(url).json()["title"] == "Concurrent saved edit"


def test_duplicate_generation_and_explicit_cancellation(client, mocked_ai, monkeypatch):
    # Establish the guest cookie before concurrent requests.
    client.get("/api/tools/ppt/session")
    started = threading.Event()
    release = threading.Event()

    async def blocked(system, user, timeout=60.0):
        started.set()
        while not release.is_set():
            await asyncio.sleep(.02)
        return {"slides": deck_slides()}

    monkeypatch.setattr(ai, "_call_llm_json", blocked)
    rid = "cancel-test-request-1"
    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(generate, client, requestId=rid)
        try:
            assert started.wait(10)
            duplicate = generate(client, requestId="duplicate-request-2")
            assert duplicate.status_code == 409, duplicate.text
            cancel = client.post("/api/tools/ppt/cancel", json={"requestId": rid})
            assert cancel.status_code == 200, cancel.text
            result = future.result(timeout=10)
            assert result.status_code == 409, result.text
        finally:
            release.set()
    assert client.get("/api/tools/ppt/decks").json()["decks"] == []
    with db_session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM ppt_operation_leases").fetchone()[0] == 0

    # Cancellation received before the generation request also prevents creation.
    early = "early-cancel-request"
    assert client.post("/api/tools/ppt/cancel", json={"requestId": early}).status_code == 200
    assert generate(client, requestId=early).status_code == 409


def test_database_failure_rolls_back_and_keeps_checkpoint(client, mocked_ai, monkeypatch):
    d = generate(client).json()
    original = routes._update

    def fail(*args, **kwargs):
        raise OSError("Injected storage failure")

    monkeypatch.setattr(routes, "_update", fail)
    r = generate(client, deckId=d["id"], tone="Technical")
    assert r.status_code == 503, r.text
    assert client.get(f"/api/tools/ppt/decks/{d['id']}").json()["deck"] == d["deck"]
    monkeypatch.setattr(routes, "_update", original)
    mocked_ai["calls"].clear()
    retry = generate(client, deckId=d["id"], tone="Technical")
    assert retry.status_code == 200, retry.text
    assert mocked_ai["calls"] == []


@pytest.mark.parametrize("theme", ["cobalt", "slate", "emerald", "plum", "midnight"])
def test_all_visual_layouts_export_and_preview(client, theme):
    d = generate(client).json()
    slides = deck_slides(7)
    slides[1].update(layout="chart", chart=chart(), bullets=["March has the highest supplied rainfall."])
    slides[2].update(layout="image", bullets=[], image={
        "data": png_data(), "alt": "Tall green test image", "caption": "Student-provided illustration",
    })
    slides[3].update(layout="table", bullets=[], table={
        "headers": ["Process", "Description"],
        "rows": [["Absorption", "Chlorophyll absorbs light energy and transfers it to reaction centers in the chloroplast."],
                 ["Fixation", "Carbon dioxide is incorporated into organic molecules."]],
    })
    slides[4].update(layout="diagram", diagram={
        "type": "cycle", "title": "Water cycle",
        "nodes": [{"id": f"n{i}", "label": label} for i, label in
                  enumerate(["Evaporation", "Condensation", "Precipitation", "Collection"])],
    })
    slides[5].update(layout="two_column", bullets=[], leftHeading="Inputs", rightHeading="Outputs",
                     leftBullets=["Light", "Water"], rightBullets=["Glucose", "Oxygen"],
                     citations=[{"title": "Khan Academy", "url": "https://www.khanacademy.org"}])
    url = f"/api/tools/ppt/decks/{d['id']}"
    saved = client.put(url, json={"slides": slides, "theme": theme, "revision": d["revision"]})
    assert saved.status_code == 200, saved.text
    exported = client.post(url + "/export/pptx")
    assert exported.status_code == 200, exported.text
    prs = Presentation(io.BytesIO(exported.content))
    assert len(prs.slides) == 7
    assert sum(1 for s in prs.slides for sh in s.shapes if sh.has_chart) == 1
    assert sum(1 for s in prs.slides for sh in s.shapes if sh.shape_type == 13) == 1

    for i, slide in enumerate(prs.slides):
        preview = client.post(url + "/preview", json={"slideIndex": i})
        assert preview.status_code == 200, preview.text
        elements = preview.json()["scene"]["elements"]
        assert len(elements) == len(slide.shapes)
        for sh, e in zip(slide.shapes, elements):
            assert sh.left >= 0 and sh.top >= 0
            assert sh.left + sh.width <= prs.slide_width + 2000
            assert sh.top + sh.height <= prs.slide_height + 2000
            if e["kind"] == "text":
                assert sh.text_frame.text.replace("\v", "\n") == "\n".join(p["text"] for p in e["paragraphs"])
            if e["kind"] == "image":
                with Image.open(io.BytesIO(sh.image.blob)) as im:
                    assert abs((sh.width / sh.height) / (im.width / im.height) - 1) < .001


def test_chart_provenance_and_illustrative_calculations():
    c = chart()
    evidence = [{"id": "notes", "basis": "supplied", "source": "Student-provided notes",
                 "text": "Chart: Monthly rainfall (mm)\nJanuary: 12\nFebruary: 18\nMarch: 25"}]
    assert normalize_chart(c, evidence)["basis"] == "supplied"
    bad = copy.deepcopy(c)
    bad["series"][0]["values"][0] = 99
    with pytest.raises(SlideContentError):
        normalize_chart(bad, evidence)
    illustrative = {
        "type": "line", "title": "Illustrative distance", "categories": ["1 s", "2 s", "3 s"],
        "basis": "illustrative", "unit": "m",
        "calculation": {"x": [1, 2, 3], "expression": "5*x", "seriesName": "Distance",
                        "explanation": "Constant speed of 5 m/s."},
    }
    result = normalize_chart(illustrative, [])
    assert result["series"][0]["values"] == [5, 10, 15]
    illustrative["calculation"]["expression"] = "__import__('os').getcwd()"
    with pytest.raises(SlideContentError):
        normalize_chart(illustrative, [])


def test_offline_supplied_chart_and_privacy(client, mocked_ai):
    notes = "Chart: Monthly rainfall (mm)\nJanuary: 12\nFebruary: 18\nMarch: 25\nContact: student@example.com"
    r = generate(client, notes=notes, presenterName="Private Presenter", presenterRoll="234G1A9988")
    assert r.status_code == 200
    sent = json.dumps(mocked_ai["calls"])
    assert "student@example.com" not in sent
    assert "Private Presenter" not in sent
    assert "234G1A9988" not in sent


def test_offline_chart_generation(client):
    r = generate(client, topic="Rainfall patterns", notes="Chart: Monthly rainfall (mm)\nJanuary: 12\nFebruary: 18\nMarch: 25")
    assert r.status_code == 200, r.text
    assert r.json()["aiUsed"] is False
    assert any(s["layout"] == "chart" for s in r.json()["deck"]["slides"])


def test_export_rejects_overflow_missing_images_and_preserves_previous_file(tmp_path):
    slides = deck_slides()
    deck = {"title": "Photosynthesis", "slides": slides}
    path = tmp_path / "deck.pptx"
    build_deck_pptx(deck, path)
    original = path.read_bytes()
    slides[1]["bullets"] = ["W" * 500] * 8
    with pytest.raises(SlideContentError):
        build_deck_pptx(deck, path)
    assert path.read_bytes() == original
    slides[1] = {"title": "Missing image", "layout": "image", "bullets": [], "speakerNotes": ""}
    with pytest.raises(SlideContentError):
        build_deck_pptx(deck, path)
    slides[1] = {"title": "", "layout": "content", "bullets": []}
    with pytest.raises(SlideContentError):
        build_deck_pptx(deck, path)
    x, y, w, h = fit_picture(100, 1000, 1, 1, 8, 4)
    assert (w, h) == pytest.approx((.4, 4))
    assert x >= 1 and y >= 1


def test_save_rejects_silent_data_loss_and_upload_sanitizes(client):
    d = generate(client).json()
    url = f"/api/tools/ppt/decks/{d['id']}"
    assert client.put(url, json={"slideCount": 5}).status_code == 422
    assert client.put(url, json={"theme": "unknown"}).status_code == 422
    assert client.put(url, json={"slides": d["deck"]["slides"][:2]}).status_code == 422
    assert client.post(url + "/images", json={"data": "data:image/png;base64,AAAA"}).status_code == 422
    uploaded = client.post(url + "/images", json={"data": png_data(), "alt": "Test"})
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["image"]["data"].startswith("data:image/jpeg;base64,")
    assert client.get(url).json()["deck"] == d["deck"]


@pytest.mark.parametrize("count", [4, 8, 20])
def test_offline_slide_count_and_export(client, count):
    r = generate(client, slideCount=count)
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["deck"]["slides"]) == count
    exp = client.post(f"/api/tools/ppt/decks/{d['id']}/export/pptx")
    assert exp.status_code == 200, exp.text
    assert len(Presentation(io.BytesIO(exp.content)).slides) == count
