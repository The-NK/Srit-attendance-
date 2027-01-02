"""Provider outages during academic planning, through the route and across a resume."""

import asyncio
import copy

import pytest

from portal import routes_assignments as routes
from portal.pdf_engine import academic_plan, checkpoints
from tests.test_report_reliability import wait_job
from tests.test_v15_academic import ENTRIES, SECTIONS, TIDAL, planning_answer
from tests.test_v15_recovery_budget import ai_draft
from tests.test_v15_recovery_engine import outage
from tests.test_v15_repair_keeps_code import OVERLONG, VALID

D = {"kind": "mini", "input": "Tidal energy yield calculator", "notes": ""}


def create(call):
    return academic_plan.create(D, [], {"disciplines": ["quantitative", "software"]}, {"entries": ENTRIES},
                                call, [], [], [])


@pytest.fixture(autouse=True)
def sections(monkeypatch):
    monkeypatch.setattr(academic_plan, "outline", lambda *a, **k: SECTIONS)


def model(*answers):
    prompts = []

    async def call(prompt, payload):
        prompts.append(prompt)
        answer = answers[min(len(prompts), len(answers)) - 1]
        if isinstance(answer, BaseException):
            raise answer
        return copy.deepcopy(answer)

    return call, prompts


def code(source):
    return {"language": "Python", "source": source}


def test_outage_during_code_repair_resumes_from_saved_analysis(tmp_path, monkeypatch):
    monkeypatch.setattr(checkpoints.db, "get_db_path", lambda: tmp_path / "t.db")
    call, prompts = model(planning_answer(copy.deepcopy(TIDAL), code=code(OVERLONG)), outage("AI_RATE_LIMIT"))
    with checkpoints.scope(("o", "d", "j"), "k"):
        with pytest.raises(ValueError) as caught:
            asyncio.run(checkpoints.stage("academic-plan-v15:x", create, call))
    assert caught.value.provider_code == "AI_RATE_LIMIT" and len(prompts) == 2

    call, prompts = model({"code": code(VALID)})
    with checkpoints.scope(("o", "d", "j"), "k"):
        result = asyncio.run(checkpoints.stage("academic-plan-v15:x", create, call))
        assert not [k for k in checkpoints.current.get().data
                    if k.startswith("pending-code") and checkpoints.current.get().get(k)]
    assert len(prompts) == 1 and prompts[0].startswith("ACADEMIC CODE REPAIR")
    assert result["code"]["source"] == VALID


@pytest.mark.parametrize("error,status,expected", [
    (lambda: outage("AI_RATE_LIMIT"), 429, "PROVIDER_LIMIT"),
    (lambda: outage("AI_UNAVAILABLE"), 503, "PROVIDER_UNAVAILABLE"),
    (lambda: asyncio.TimeoutError(), 504, "PROVIDER_TIMEOUT"),
])
def test_route_reports_planning_outage_without_charging_budget(client, monkeypatch, error, status, expected):
    base = ai_draft(client)
    call, _ = model(error())

    async def build(d, **kwargs):
        checkpoints.current.get().put("verified-research-v15:fixture", {"ok": True})
        return await create(call)

    monkeypatch.setattr(routes, "build_plan_async", build)
    for _ in range(3):
        response = client.post(base + "/render-pdf", json={})
        assert (response.status_code, response.json()["error"]["code"]) == (status, expected)
    job = client.post(base + "/render-pdf/start", json={}).json()
    result = wait_job(client, base, job["jobId"])
    assert result["error"]["code"] == expected and result["error"].get("resumable", True)
    routes._render_jobs.clear()
    assert client.get(base + "/render-pdf/jobs").json() == {"job": None, "resumable": True}


def test_route_still_charges_invalid_planning(client, monkeypatch):
    base = ai_draft(client)
    call, prompts = model({"unexpected": True})

    async def build(d, **kwargs):
        return await create(call)

    monkeypatch.setattr(routes, "build_plan_async", build)
    first = client.post(base + "/render-pdf", json={}).json()["error"]["code"]
    assert first == "ACADEMIC_VERIFICATION_INCOMPLETE"
    assert client.post(base + "/render-pdf", json={}).json()["error"]["code"] == "RECOVERY_EXHAUSTED"
    spent = len(prompts)
    client.post(base + "/render-pdf", json={})
    assert len(prompts) == spent
