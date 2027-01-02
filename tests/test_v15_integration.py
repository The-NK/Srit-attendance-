"""Offline integration coverage for the default V15 report route."""

import io
import json

import pymupdf
import pytest

from tests.test_pdf_contracts import _create_and_fill, _mock_ai_provider


@pytest.mark.parametrize("kind,total,variant", [
    ("caseStudy", 6, ""), ("caseStudy", 7, ""), ("seminar", 9, ""), ("seminar", 9, "formula"),
    ("seminar", 9, "expanded"), ("seminar", 9, "measurement"), ("seminar", 9, "late"),
    ("seminar", 9, "background"),
    ("seminar", 9, "performance"), ("seminar", 9, "performance-background"),
    ("seminar", 9, "performance-restored"), ("seminar", 9, "performance-review"),
])
def test_default_pipeline_plans_reviews_and_renders(client, monkeypatch, kind, total, variant, request):
    run_default_pipeline(client, monkeypatch, kind, total, variant, request)


def run_default_pipeline(client, monkeypatch, kind, total, variant, request=None):
    rebuild = variant == "formula"
    expanded = variant == "expanded"
    offered = []
    from portal.pdf_engine import planner, research_ledger

    calls = []
    prompts = []
    injected = []

    async def research(d, sources, reading, disciplines):
        entries = []
        for i, (title, url) in enumerate(sources, 1):
            entries.append(dict(
                citation=i, title=title, url=url, authors=[], year=None, doi="",
                metadataStatus="retrieved", evidenceScope="retrieved passage",
                passage=(
                    "The surveying review considers the stated requirement. "
                    "Computed rise equals 28.87 m above instrument level."
                ),
                limitation="Use only the statements established by the supplied passage.",
                issues=[],
            ))
        if expanded:
            for e in entries:
                e.update(doi=f"10.1234/survey{e['citation']}", metadataStatus="verified")
        return dict(
            sources=list(sources),
            reading=" ".join(
                f'Source [{e["citation"]}] (retrieved passage): {e["passage"]}' for e in entries
            ),
            entries=entries, excluded=[], limitations=[], **({"officialRank": 1} if expanded else {}),
        )

    async def provider(instruction, payload, search=False):
        calls.append(instruction[:60])
        prompts.append(instruction)
        if expanded:
            if instruction.startswith("RESEARCH SEARCH PLAN"):
                return {"queries": ["trigonometric surveying"]}
            if instruction.startswith("SOURCE RELEVANCE SCREEN"):
                return {"results": [
                    {"id": c["id"], "fit": "core" if c["title"] != "Unrelated work" else "peripheral",
                     "credible": True, "aspect": c["title"]} for c in payload["candidates"]]}
            if instruction.startswith("ANALYSIS VALIDITY CHECK"):
                return {"sound": True, "problem": ""}
            if instruction.startswith("CITATION ENTAILMENT CHECK"):
                return {"results": [{"id": c["id"], "supported": True, "evidence": [1, 2]} for c in payload["claims"]]}
            if instruction.startswith("REPORT SUBSTANCE REVIEW"):
                return {"defects": []}
            if instruction.startswith("PARAGRAPH COHERENCE CHECK"):
                return {"results": [{"id": x["id"], "correct": True} for x in payload["statements"]]}
            if isinstance(payload, dict) and isinstance(payload.get("pages"), list):
                offered.extend(o["evidence"] for page in payload["pages"]
                               for o in page.get("sectionObjectives") or [] if o.get("evidence"))
        if rebuild and instruction.startswith("ANALYSIS FORMULA CHECK") and payload["steps"][1]["label"] == "Total height":
            return {"results": [
                {"symbol": "h", "correct": True},
                {"symbol": "H", "correct": False, "reason": "Label the sum as the height above ground."},
            ]}
        if instruction.startswith("ACADEMIC PREWRITING PLAN"):
            corrected = "Analysis step H does not use an established formula" in instruction
            return {
                "researchQuestion": "How do surveying measurements determine elevation?",
                "objectives": ["Explain how baseline and angle measurements determine height."],
                "method": "Interpret surveying measurements and their limitations.",
                "sections": [
                    {
                        "id": s["id"], "heading": "Surveying measurements",
                        "objective": f'Describe surveying measurement procedure {s["id"]} and its purpose.',
                        "sources": [1], "example": "",
                    }
                    for s in payload["sections"]
                ],
                "sourceUse": [],
                "limitations": [],
                "analysis": {
                    "type": "chain",
                    "assumptions": "Level ground and a stationary instrument.",
                    "inputs": {
                        "d": {"value": 50, "unit": "m", "meaning": "horizontal distance"},
                        "e": {"value": 1.5, "unit": "m", "meaning": "instrument height"},
                    },
                    "steps": [
                        {"symbol": "h", "label": "Rise", "expression": "d * 0.5774", "unit": "m"},
                        {
                            "symbol": "H", "label": "Height above ground" if corrected else "Total height",
                            "expression": "h + e", "unit": "m",
                        },
                    ],
                },
                "code": None,
            }
        if instruction.startswith("FOUNDATIONAL EQUATION REVIEW"):
            return {"equations": [
                {"id": item["id"], "approved": False}
                for item in payload["equations"]
            ]}
        if instruction.startswith("INDEPENDENT ACADEMIC REVIEW"):
            reviews = {}
            for sid, section in payload["sections"].items():
                claims = []
                for block, content in section["blocks"].items():
                    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
                    import re

                    sentences = (
                        re.split(r"(?<=[.!?])\s+", text) if isinstance(content, str) else [text]
                    )
                    for sentence in sentences:
                        cited = {
                            n for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", sentence)
                            for n in re.findall(r"\d+", group)
                        } if isinstance(content, str) else set()
                        if cited:
                            for n in sorted(cited):
                                claims.append(dict(
                                    block=block, claim=sentence, basis="published", citation=int(n),
                                    quote=payload["sources"][n]["passage"],
                                ))
                    if not claims:
                        claims.append(dict(block=block, claim=text, basis="illustrative"))
                reviews[sid] = dict(
                    verdict="pass", assessment="Synthetic review for route integration testing.",
                    claims=claims, findings=[],
                )
            return {"reviews": reviews}
        if instruction.startswith("TARGETED ACADEMIC REPAIR"):
            changes = {}
            for finding in payload["findings"]:
                key = finding["block"]
                original = changes.get(key, payload["blocks"].get(key))
                if finding["category"] == "repetition" and isinstance(original, str):
                    # Remove only the repeated synthetic sentence when other content remains.
                    remaining = original.replace(finding["evidence"], "").strip()
                    if remaining:
                        changes[key] = remaining
            return {"changes": changes}
        answer = await _mock_ai_provider(instruction, payload, search=search)
        if variant in {"measurement", "background"} and isinstance(answer, dict) and answer.get("pages"):
            # Repeat the same error on page redraft. Only provider output is synthetic.
            page = answer["pages"][0]
            if page.get("sections") and (not injected or injected[0] == page["pageId"]):
                injected.append(page["pageId"])
                page["sections"][0]["paragraphs"][0] += " We measured a rise of 28.87 m."
        return answer

    monkeypatch.setattr(research_ledger, "build", research)
    if expanded:
        from portal.pdf_engine import research_expansion

        request.getfixturevalue("offline_research")

        async def unrelated(client, queries, topic):
            return [dict(doi="10.1234/other", url="https://doi.org/10.1234/other", title="Unrelated work",
                         abstract="Unrelated.", year=2020, cited=0, type="article", venue="V")]

        async def no_text(client, candidate):
            return ""

        monkeypatch.setattr(research_expansion, "gather_candidates", unrelated)
        monkeypatch.setattr(research_expansion, "_full_text", no_text)
    monkeypatch.setattr(planner, "provider_call", provider)
    topic = "Trigonometry for optical levelling" if variant == "late" else "Trigonometry"
    did = _create_and_fill(
        client, kind, contentSource="ai", inputMode="topic", topicInput=topic,
        notes="Assume 50 m horizontal distance, 28.87 m rise and 1.50 m instrument height.",
        totalPages=total,
    )
    from portal import routes_assignments

    monkeypatch.setattr(
        routes_assignments, "get_ai_provider_status",
        lambda: {"configured": True, "provider": "gemini"},
    )
    performance = variant.startswith("performance")
    builds = []

    def inject_performance(candidate):
        for _, _, blocks in candidate["body"]:
            for i, block in enumerate(blocks):
                if block[0] == "p" and len(block[1].split()) >= 12:
                    blocks[i] = ("p", block[1] + " The query latency was 0.5 s for 100 records.")
                    injected.append(i)
                    return candidate
        raise AssertionError("No suitable baseline paragraph")

    if performance:
        import copy
        from portal.pdf_engine import checkpoints, independent_review as review

        original_builder = routes_assignments.build_plan_async
        original_review = review.enforce
        original_render = routes_assignments._render_binaries_sync
        reviews = []

        async def faulty_builder(*args, **kwargs):
            builds.append(1)
            candidate = await original_builder(*args, **kwargs)
            return candidate if variant == "performance-review" else inject_performance(candidate)

        async def faulty_review(plan, *args, **kwargs):
            reviews.append(1)
            if variant == "performance-review" and len(reviews) == 1:
                done, verdict = await original_review(plan, *args, **kwargs)
                return inject_performance(copy.deepcopy(done)), verdict
            return await original_review(plan, *args, **kwargs)

        def interrupted_render(*args, **kwargs):
            raise RuntimeError("Synthetic interruption after the plan was saved.")

        monkeypatch.setattr(routes_assignments, "build_plan_async", faulty_builder)
        monkeypatch.setattr(review, "enforce", faulty_review)
        if variant == "performance-restored":
            with monkeypatch.context() as old:
                # An older engine saved the rejected plan without healing it.
                old.setattr(routes_assignments, "check_performance", lambda plan: None)
                old.setattr(routes_assignments, "_render_binaries_sync", interrupted_render)
                stopped = client.post(f"/api/tools/assignments/drafts/{did}/render-pdf", json={"action": "generate"})
                assert stopped.status_code == 500, stopped.text
            assert routes_assignments._render_binaries_sync is original_render
            assert any(checkpoints.draft_folder("", "").parent.rglob("*.json"))
    if variant == "late":
        # Simulate stale generated text reappearing after assembly. Keep real
        # verification, independent review and all export code in the loop.
        original_builder = routes_assignments.build_plan_async

        async def stale_candidate(*args, **kwargs):
            candidate = await original_builder(*args, **kwargs)
            for _, _, blocks in candidate["body"]:
                for i, block in enumerate(blocks):
                    if block[0] == "p" and len(block[1].split()) >= 12:
                        blocks[i] = ("p", block[1] + " We measured a rise of 28.87 m.")
                        injected.append(i)
                        return candidate
            raise AssertionError("No suitable baseline paragraph")

        monkeypatch.setattr(routes_assignments, "build_plan_async", stale_candidate)
    if kind == "caseStudy":
        from portal.pdf_engine import evidence

        # Interrupt the first attempt after the plan has been saved.
        from portal.pdf_engine import independent_review
        from portal.pdf_engine.academic_plan import RecoverableAcademicError

        original_enforce = independent_review.enforce

        async def interrupted(*args, **kwargs):
            raise RecoverableAcademicError("Synthetic interruption.")

        monkeypatch.setattr(independent_review, "enforce", interrupted)
        first = client.post(
            f"/api/tools/assignments/drafts/{did}/render-pdf",
            json={"action": "generate", "style": "modern", "includeAll": True},
        )
        assert first.status_code == 503, first.text
        assert first.json()["error"]["retryable"] is True
        monkeypatch.setattr(independent_review, "enforce", original_enforce)

        # Simulate a restart that invalidates the saved evidence signature.
        original_trusted = evidence.trusted
        invalidated = []

        def trusted(data):
            if not invalidated and isinstance(data, dict):
                invalidated.append(True)
                return None
            return original_trusted(data)

        monkeypatch.setattr(evidence, "trusted", trusted)
    base = f"/api/tools/assignments/drafts/{did}"
    request = {"action": "generate", "style": "modern", "includeAll": True}
    if variant in {"background", "performance-background"}:
        from tests.test_report_reliability import wait_job

        response = client.post(base + "/render-pdf/start", json=request)
        assert response.status_code == 202, response.text
        job = wait_job(client, base, response.json()["jobId"], timeout=120)
        assert job["status"] == "done", (job.get("statusCode"), job.get("detail"))
        assert job["progress"] == 100
        data = job["result"]
    else:
        response = client.post(base + "/render-pdf", json=request)
        assert response.status_code == 200, response.text
        data = response.json()
    assert any(c.startswith("ACADEMIC PREWRITING PLAN") for c in calls), response.text
    assert any(c.startswith("ANALYSIS FORMULA CHECK") for c in calls), response.text
    assert any(c.startswith("INDEPENDENT ACADEMIC REVIEW") for c in calls), response.text
    plans = [p for p in prompts if p.startswith("ACADEMIC PREWRITING PLAN")]
    if rebuild:
        assert len(plans) == 2 and "Label the sum as the height above ground." in plans[1]
        assert data["reportPlan"]["academicPlan"]["analysis"]["steps"][1]["label"] == "Height above ground"
    if expanded:
        contract = data["reportPlan"]["evidenceContract"]
        assert contract["researchExpansion"] == research_expansion.VERSION and contract["coherence"] == 1 and offered
        for name in ("RESEARCH SEARCH PLAN", "SOURCE RELEVANCE SCREEN", "ANALYSIS VALIDITY CHECK", "PARAGRAPH COHERENCE CHECK",
                     "CITATION ENTAILMENT CHECK", "REPORT SUBSTANCE REVIEW"):
            assert any(c.startswith(name) for c in calls), name
        assert contract["entailment"] == 1
        assert any("Paraphrase it faithfully" in text for text in prompts)
        assert all(e.get("fit") == "core" for e in contract["researchLedger"])
    if variant in {"measurement", "late", "background"}:
        assert injected
        assert "We measured a rise" not in json.dumps(data["reportPlan"])
        assert "28.87" in json.dumps(data["reportPlan"]["body"])
    if performance:
        assert injected and len(builds) == 1
        assert "0.5 s" not in json.dumps(data["reportPlan"]["body"])
        assert "measure latency" in json.dumps(data["reportPlan"]["body"])
        assert data["qa"]["academicReview"]["contentHash"] == review.content_digest(data["reportPlan"])
        if variant == "performance-review":
            assert len(reviews) == 2
    assert data["qa"]["academicReview"]["status"] == "passed"
    assert data["reportPlan"]["academicPlan"]["version"] == 15
    from portal.pdf_engine.academic_plan import SCREENING

    assert data["reportPlan"]["academicPlan"]["screening"] == SCREENING
    assert any(c.startswith("SOURCE CREDIBILITY CHECK") for c in calls), response.text
    assert data["pagination"]["totalPages"] == total
    tables = [
        block for _, _, blocks in data["reportPlan"]["body"] for block in blocks if block[0] == "table"
    ]
    assert any(block[3] == "Illustrative Calculated Results" for block in tables)
    for variant in data["variants"].values():
        binary = client.get(variant["downloadUrl"]).content
        if injected:
            from docx import Document
            exported = client.get(variant["docxUrl"])
            assert exported.status_code == 200
            paragraphs = " ".join(p.text for p in Document(io.BytesIO(exported.content)).paragraphs)
            assert "We measured a rise" not in paragraphs and "28.87" in paragraphs
            assert "latency was 0.5 s" not in paragraphs
        assert binary == client.get(variant["openUrl"]).content
        with pymupdf.open(stream=binary, filetype="pdf") as doc:
            assert len(doc) == total
            if injected:
                printed = " ".join(" ".join(page.get_text() for page in doc).split())
                assert "We measured a rise" not in printed and "28.87" in printed
                assert "latency was 0.5 s" not in printed
            for page in doc:
                for font in page.get_fonts(full=True):
                    assert doc.extract_font(font[0])[3], font
