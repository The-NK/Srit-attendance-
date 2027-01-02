"""A capped run stops before spending attempts on a report it cannot finish."""
import json

import pytest

from portal import attempt_ledger as ledger, job_metrics, routes_assignments
from portal.pdf_engine import planner, research_ledger
from tests.test_pdf_contracts import _create_and_fill, _mock_ai_provider

REQUEST = {"action": "generate", "style": "modern", "includeAll": True}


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
    return dict(
        sources=list(sources),
        reading=" ".join(
            f'Source [{e["citation"]}] (retrieved passage): {e["passage"]}' for e in entries
        ),
        entries=entries, excluded=[], limitations=[],
    )


async def answer_for(instruction, payload, search=False):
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
    return await _mock_ai_provider(instruction, payload, search=search)


class Run:
    def __init__(self, client, monkeypatch, tmp_path):
        self.client, self.monkeypatch, self.dir = client, monkeypatch, tmp_path
        self.sent, self.made, self.interrupt, self.after = [], 0, None, 0
        monkeypatch.setattr(research_ledger, "build", research)
        monkeypatch.setattr(planner, "provider_call", self.provider)
        monkeypatch.setattr(routes_assignments, "get_ai_provider_status",
                            lambda: {"configured": True, "provider": "gemini"})
        did = _create_and_fill(
            client, "caseStudy", contentSource="ai", inputMode="topic", topicInput="Trigonometry",
            notes="Assume 50 m horizontal distance, 28.87 m rise and 1.50 m instrument height.", totalPages=7)
        self.url = f"/api/tools/assignments/drafts/{did}/render-pdf"

    async def provider(self, instruction, payload, search=False):
        kind = ("search" if search else "plan" if instruction.startswith("ACADEMIC PREWRITING PLAN")
                else "write" if isinstance(payload, dict) and "allPagesOverview" in payload
                else "review" if instruction.startswith("INDEPENDENT ACADEMIC REVIEW")
                else "outline" if "For title mode, return spellingSuggestion" in instruction else "other")
        if kind == self.interrupt and self.sent.count(kind) >= self.after:
            raise planner_outage("AI_BUDGET_EXCEEDED")

        async def send():
            self.sent.append(kind)
            return await answer_for(instruction, payload, search)
        try:
            return await job_metrics.measure(send, search=search, provider="gemini")
        except planner.AIProviderError as exc:
            raise planner_outage(exc.code) from None

    def cap(self, limit):
        self.made += 1
        path = ledger.create(self.dir / f"ledger{self.made}.db", limit)
        self.monkeypatch.setenv(ledger.LIMIT_ENV, str(limit))
        self.monkeypatch.setenv(ledger.PATH_ENV, str(path))
        self.sent = []
        return path

    def go(self):
        return self.client.post(self.url, json=REQUEST)

    def refused(self, limit):
        path = self.cap(limit)
        response = self.go()
        assert response.status_code == 429, response.text
        assert response.json()["error"]["code"] == "PROVIDER_LIMIT"
        assert self.sent == [] and ledger.read(path)["physical"] == 0


def planner_outage(code):
    error = ValueError("Synthetic provider refusal.")
    error.provider_failure, error.provider_code = True, code
    return error


@pytest.fixture
def run(client, monkeypatch, tmp_path):
    return Run(client, monkeypatch, tmp_path)


# Seven pages leave five to write, in three batches. One review call is the least that can follow.
BATCHES = 3


def stop_at(run, kind):
    run.interrupt = kind
    assert run.go().status_code == 429
    run.interrupt = None


def test_planning_is_not_started_when_the_report_cannot_fit(run):
    stop_at(run, "plan")
    run.refused(1 + 1 + BATCHES)
    run.cap(1 + 1 + BATCHES + 1)
    run.go()
    assert run.sent[0] == "plan"


def test_outline_is_not_started_when_the_report_cannot_fit(run):
    stop_at(run, "outline")
    run.refused(1 + BATCHES)
    run.cap(1 + BATCHES + 1)
    run.go()
    assert run.sent[0] == "outline"


def test_writing_is_not_started_when_the_report_cannot_fit(run):
    stop_at(run, "write")
    run.refused(BATCHES)
    run.cap(BATCHES + 1)
    run.go()
    assert run.sent[:BATCHES] == ["write"] * BATCHES


def test_saved_work_finishes_on_an_ample_cap_and_uncapped(run):
    stop_at(run, "write")
    path = run.cap(200)
    response = run.go()
    assert response.status_code == 200, response.text
    assert "plan" not in run.sent and "outline" not in run.sent
    assert ledger.read(path)["physical"] == len(run.sent)


def test_uncapped_run_never_reads_a_ledger(run, monkeypatch):
    monkeypatch.setattr(ledger, "_connect", lambda path: pytest.fail("ledger opened without a cap"))
    response = run.go()
    assert response.status_code == 200, response.text
    assert run.sent.count("write") >= BATCHES


def test_only_unwritten_batches_are_counted_on_resume(run):
    run.after = 1
    stop_at(run, "write")
    run.after = 0
    left = BATCHES - 1
    run.refused(left)
    run.cap(left + 1)
    run.go()
    assert run.sent[:left] == ["write"] * left
