"""A dedicated technical-correctness check feeds incorrect claims into the targeted repair loop."""

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from portal.pdf_engine import academic_plan, checkpoints, independent_review
from tests.test_v15_academic import D, passing_review, report_plan

WRONG = "Because movable metal type wore out after a single impression, every printed page required newly cast letters."
FIXED = "Movable metal type could be reused for many impressions, and printers recast only worn or damaged letters."


def checker(flag=lambda text: "single impression" in text, sent=None):
    def answer(payload):
        if sent is not None:
            sent.append([s["id"] for s in payload["statements"]])
        return {"results": [
            dict(id=s["id"], correct=not flag(s["text"]),
                 evidence="wore out after a single impression" if flag(s["text"]) else "",
                 reason="Metal type was reused for many impressions." if flag(s["text"]) else "")
            for s in payload["statements"]
        ]}
    return answer


def test_prompt_leaves_numbers_to_the_server_checks():
    prompt = " ".join(independent_review.TECHNICAL_PROMPT.split())
    assert "treat stated numerical values and arithmetic as correct and never recompute them" in prompt
    assert "Do not judge citations" in prompt


def test_prompt_judges_each_sentence_on_its_own():
    prompt = " ".join(independent_review.TECHNICAL_PROMPT.split())
    assert "a statement is incorrect when any one sentence in it is wrong" in prompt


def test_prompt_judges_attributed_source_results_as_reports_of_that_source():
    prompt = " ".join(independent_review.TECHNICAL_PROMPT.split())
    assert "reports what a named, cited study, model or simulation found or predicts" in prompt
    assert "do mark it incorrect when it presents that result as established general fact" in prompt


def test_long_reports_are_checked_in_small_batches():
    plan = report_plan()
    filler = "This paragraph describes one stage of the method with enough words to be checked. "
    plan["body"][1][2][1][1] = WRONG + " " + filler * 3
    for n in range(12):
        plan["body"][1][2].append(["p", f"Stage {n}. " + filler * (1 + n % 4)])
    sent = []

    async def call(prompt, payload):
        sent.append(payload["statements"])
        return checker()(payload)

    [finding] = asyncio.run(independent_review.technical_findings(plan, D, call))
    assert finding["block"] == "2.1"
    assert len(sent) > 1
    for batch in sent:
        assert len(batch) <= independent_review.TECHNICAL_BATCH_STATEMENTS
        assert len(batch) == 1 or sum(len(s["text"]) for s in batch) <= independent_review.TECHNICAL_BATCH_CHARS


def test_incorrect_claim_becomes_major_finding_and_is_repaired():
    plan = report_plan()
    plan["body"][1][2][1][1] = WRONG
    repairs = []
    technical = checker()

    async def call(prompt, payload):
        if prompt == independent_review.TECHNICAL_PROMPT:
            return technical(payload)
        if prompt == independent_review.REPAIR_PROMPT:
            repairs.append(payload)
            return {"changes": {"2.1": FIXED}}
        return passing_review(payload)

    with patch.object(independent_review, "validate_content", side_effect=lambda p, d: p):
        result, review = asyncio.run(independent_review.enforce(plan, D, call))
    assert review["status"] == "passed"
    assert result["body"][1][2][1][1] == FIXED
    [finding] = repairs[0]["findings"]
    assert (finding["block"], finding["category"], finding["severity"]) == ("2.1", "technical error", "major")
    assert finding["evidence"] == "wore out after a single impression"
    assert review["history"][0]["findings"][0]["message"] == "Metal type was reused for many impressions."


def test_unrepaired_technical_error_is_never_accepted():
    plan = report_plan()
    plan["body"][1][2][1][1] = WRONG
    technical = checker()

    async def call(prompt, payload):
        if prompt == independent_review.TECHNICAL_PROMPT:
            return technical(payload)
        if prompt == independent_review.REPAIR_PROMPT:
            return {"changes": {}}
        return passing_review(payload)

    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(independent_review.enforce(plan, D, call))


def test_incomplete_technical_answer_fails_closed():
    async def call(prompt, payload):
        if prompt == independent_review.TECHNICAL_PROMPT:
            return {"results": [dict(id=payload["statements"][0]["id"], correct=True)]}
        return passing_review(payload)

    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(independent_review.enforce(report_plan(), D, call))


@pytest.mark.parametrize("row, expected", [
    ({"correct": False}, False),
    ({"correct": "false"}, False),
    ({"correct": "True"}, True),
    ({"evidence": "always faster", "reason": "Objects fall at the same rate in a vacuum."}, False),
    ({"evidence": "", "reason": ""}, True),
    ({"evidence": "always faster", "reason": ""}, None),
    ({"correct": "maybe"}, None),
])
def test_verdicts_are_read_from_booleans_or_explanations(row, expected):
    assert independent_review._technical_verdict(row) is expected


def test_omitted_booleans_still_produce_findings():
    plan = report_plan()
    plan["body"][1][2][1][1] = WRONG

    async def call(prompt, payload):
        return {"results": [
            dict(id=s["id"], evidence="", reason="") if "single impression" not in s["text"]
            else dict(id=s["id"], evidence="wore out after a single impression", reason="Type was reused.")
            for s in payload["statements"]
        ]}

    [finding] = asyncio.run(independent_review.technical_findings(plan, D, call))
    assert (finding["block"], finding["message"]) == ("2.1", "Type was reused.")


def test_a_cited_canal_claim_is_not_overturned_by_a_technical_objection():
    from portal.pdf_engine import evidence

    sentence = "Lined canal reaches lost less water than unlined reaches on the sampled clay soils [1]."
    passage = "Lined canal reaches lost less water than unlined reaches on the sampled clay soils."
    plan = report_plan()
    plan["title"] = "Canal seepage on lined reaches"
    plan["body"][1][2][1][1] = sentence
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": passage, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]

    async def call(prompt, payload):
        return {"results": [
            dict(
                id=s["id"], correct=False,
                evidence="lost less water than unlined reaches",
                reason="Unlined reaches lose less water than lined reaches.",
            )
            for s in payload["statements"]
        ]}

    findings = asyncio.run(independent_review.technical_findings(
        plan, dict(D, input="Canal seepage on lined reaches"), call,
    ))
    assert not any(item["block"] == "2.1" for item in findings)

    plan["body"][1][2][1][1] = "Lined canal reaches increased seepage on the sampled clay soils [1]."
    findings = asyncio.run(independent_review.technical_findings(
        plan, dict(D, input="Canal seepage on lined reaches"), call,
    ))
    assert any(item["block"] == "2.1" for item in findings)


def test_server_verified_results_accompany_the_statements():
    payloads = []

    async def call(prompt, payload):
        payloads.append(payload)
        return passing_review(payload)

    rows = [["Quantity", "Result"], ["Member force AB", "45 kN (tension)"]]
    asyncio.run(independent_review.technical_findings(
        report_plan(), D, call, analysis={"table": {"rows": rows}},
    ))
    assert payloads and all(p["verifiedResults"] == rows for p in payloads)


def test_saved_verdicts_are_reused_and_short_statements_skipped():
    plan = report_plan()
    plan["body"][2][2][1][1] = "Evidence remains limited."
    sent = []
    technical = checker(sent=sent)

    async def call(prompt, payload):
        if prompt == independent_review.TECHNICAL_PROMPT:
            return technical(payload)
        return passing_review(payload)

    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("test-technical", {"topic": "printing"}):
                asyncio.run(independent_review.enforce(plan, D, call))
                asyncio.run(independent_review.enforce(plan, D, call))
    assert sent == [["1.1", "2.1"]]
