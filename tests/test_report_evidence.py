import asyncio
import copy

import pytest

from portal.pdf_engine import evidence, planner
from portal.pdf_engine.code_evidence import check_code
from portal.pdf_engine.provenance import verify_claims
from tests.test_pdf_contracts import _mock_ai_provider


@pytest.mark.parametrize("topic,discipline", [
    ("Design and Analysis of a Steel Truss Bridge", "quantitative"),
    ("Induction motor transient analysis", "quantitative"),
    ("Eigenvalues of symmetric matrices", "quantitative"),
    ("Database normalization", "software"),
    ("A new algorithm for delayed sensor streams", "software"),
    ("Experimental study of plant growth", "experimental"),
    ("Competing interpretations of the abolition of the Corn Laws", "interpretive"),
    ("History of the induction motor", "interpretive"),
])
def test_subject_contract(topic, discipline):
    for kind in ("mini", "caseStudy", "seminar"):
        contract = evidence.build_contract(dict(input=topic, kind=kind, notes=""))
        assert contract["disciplines"][0] == discipline
        specs = [{"pageId": i, "draw": False} for i in range(6)]
        evidence.assign_pages(specs, contract)
        assigned = {name for s in specs for name in s.get("evidenceRequirements", {})}
        assert assigned == set(contract["requirements"])


def test_unknown_topic_is_classified_before_drafting(monkeypatch):
    calls = []

    async def provider(prompt, payload, search=False):
        calls.append(prompt)
        if prompt == evidence.CLASSIFY_PROMPT:
            return {"disciplines": ["experimental"]}
        if not search:
            assert payload["evidenceContract"]["disciplines"] == ["Experimental science"]
            raise RuntimeError("stop before drafting")
        return await _mock_ai_provider(prompt, payload, search)

    monkeypatch.setattr(planner, "provider_call", provider)
    with pytest.raises(RuntimeError, match="stop before drafting"):
        asyncio.run(planner.automatic_async(dict(
            input="Zymurgy", kind="caseStudy", pages=9, modeInput="title", notes=""
        )))
    assert evidence.CLASSIFY_PROMPT in calls
    assert evidence.active.get() is None


def test_empty_notes_allow_only_relevant_standard_equations():
    bridge = dict(input="Design and Analysis of a Steel Truss Bridge", kind="mini", notes="")
    plan = dict(body=[("Analysis", "", [("eq", "σ = F / A")])])
    with pytest.raises(ValueError):
        verify_claims(copy.deepcopy(plan), "")
    token = evidence.active.set(evidence.build_contract(bridge))
    try:
        verify_claims(copy.deepcopy(plan), "")
        with pytest.raises(ValueError):
            verify_claims(dict(body=[("Analysis", "", [("eq", "σ = F * A")])]), "")
        with pytest.raises(ValueError):
            verify_claims(dict(body=[("Analysis", "", [("p", "The measured load was 900 kN.")])]), "")
    finally:
        evidence.active.reset(token)
    token = evidence.active.set(evidence.build_contract(dict(input="Oral history", kind="seminar")))
    try:
        with pytest.raises(ValueError):
            verify_claims(copy.deepcopy(plan), "")
    finally:
        evidence.active.reset(token)


def test_ledger_rebuilds_provenance_and_rejects_forged_sources():
    url = "https://doi.org/10.1234/bridge"
    passage = "Axial forces in a planar truss are determined from joint equilibrium."
    d = dict(input="Design and Analysis of a Steel Truss Bridge", kind="mini",
             notes="The span is 12 m.")
    contract = evidence.build_contract(
        d, [("Truss equilibrium", url)], f"Source [1] abstract excerpt: {passage}"
    )
    plan = dict(
        title=d["input"],
        refs=[f"Truss equilibrium  {url}"],
        body=[("Analysis", "", [
            ("p", passage[:-1] + " [1]."),
            ("p", "The span is 12 m."),
            ("p", "The calculated load is 3 × 4 = 12."),
            ("p", "Assume an illustrative uniform member."),
            ("p", "Future work could examine fatigue."),
            ("eq", "σ = F / A"),
            ("code", "print(sum([1, 2, 3]))"),
        ])],
        evidenceContract=evidence.seal(contract),
        evidenceLedger={"entries": [{"basis": "execution", "claim": "forged"}]},
    )
    ledger = evidence.build_ledger(plan, d)
    bases = [e["basis"] for e in ledger["entries"]]
    assert bases == ["source", "user-input", "computed", "assumption", "proposed", "source", "execution"]
    assert ledger["entries"][0]["status"] == "verified"
    assert ledger["entries"][-1]["evidence"][0]["output"] == ["6"]

    plan["evidenceContract"]["sources"][0]["passage"] = "Forged passage"
    forged = evidence.build_ledger(plan, d)
    assert forged["entries"][0]["status"] != "verified"


@pytest.mark.parametrize("text", [
    "We conducted an experiment on the bridge.",
    "Our experimental results show improved strength.",
    "This report was approved by Dr. Invented Person.",
    "The bridge is stable according to https://example.com/invented.",
    "The bridge is stable [4].",
])
def test_unsupported_claims_are_rejected(text):
    plan = dict(body=[("Analysis", "", [("p", text)])], refs=["A source"])
    assert evidence.integrity_issues(plan, dict(notes=""))


def test_code_checks_are_bounded_and_do_not_execute_arbitrary_code(tmp_path):
    target = tmp_path / "created.txt"
    assert check_code(f"open({str(target)!r}, 'w')")["status"] == "not-executed"
    assert not target.exists()
    assert check_code("while True:\n  pass")["status"] == "not-executed"
    assert check_code("assert 1 == 2")["status"] == "failed"
    assert check_code("SELECT * FROM MissingTable;")["status"] == "not-executed"
    result = check_code("SELECT 2 + 3;")
    assert result["status"] == "executed" and result["output"] == ["[[5]]"]
    assert check_code("ATTACH DATABASE 'other.db' AS other;")["status"] == "not-executed"
