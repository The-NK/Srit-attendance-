"""Factual repair comes first; page balance is then restored from source material."""

import asyncio
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

from portal.claim_checks import sentences
from portal.pdf_engine import academic_plan, checkpoints, evidence, independent_review as review
from scripts.verify_assignment_pdfs import custom_department

TOPIC = "Railway expansion in colonial Kenya"
D = {"kind": "caseStudy", "input": TOPIC, "notes": "", "course": "History"}
FIRST = (
    "Indentured labourers from Punjab laid most of the track across the dry interior. "
    "Missionary stations near the track opened schools for children of labourers. "
    "Settlers lobbied the colonial office for branch lines into the highlands; "
    "traders followed the stations and founded permanent market towns."
)
SECOND = (
    "Freight tariffs favoured export crops grown on European estates. "
    "African farmers walked produce to distant depots because feeder roads were scarce."
)
BAD = "The railway doubled the wages of every porter in the coastal ports [1]."
GOOD = "Indentured labourers from Punjab laid most of the track across the dry interior [1]."
TARIFF = "Freight tariffs favoured export crops grown on European estates [2]."


def ledger():
    return [
        dict(citation=i, title=title, url=f"https://doi.org/10.1234/rail{i}", authors=[author], year=2010,
             passage=passage, metadataStatus="verified", evidenceScope="abstract only")
        for i, (title, author, passage) in enumerate(
            [("Building the line", "Okoro", FIRST), ("Tariffs and depots", "Menon", SECOND)], 1,
        )
    ]


def rail_plan(paragraph=GOOD + " " + BAD, planned=True):
    plan = {
        "title": TOPIC, "abstract": [],
        "body": [
            ["Construction", "", [["h", "Construction"], ["p", paragraph]]],
            ["Trade", "", [["h", "Trade"], ["p", TARIFF]]],
            ["Conclusion", "", [["h", "Conclusion"], ["p", "The sources describe uneven access to transport."]]],
        ],
        "refs": [f"{e['authors'][0]} (2010). {e['title']}. {e['url']}" for e in ledger()],
    }
    if planned:
        plan["academicPlan"] = {"disciplines": ["interpretive"]}
    plan["evidenceContract"] = evidence.seal(
        {"academicVersion": 15, "disciplines": ["interpretive"], "researchLedger": ledger()}
    )
    return plan


def sources():
    return review.source_evidence(rail_plan(), D)[1]


def answer(payload, quote=None):
    if "statements" in payload:
        return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
    out = {}
    for sid, section in payload["sections"].items():
        claims = []
        for block, content in section["blocks"].items():
            for sentence in sentences(content):
                cited = review.citation_numbers(sentence)
                if cited:
                    claims.append(dict(block=block, claim=sentence, basis="published", citation=cited[0],
                                       quote=quote or ""))
                else:
                    claims.append(dict(block=block, claim=sentence, basis="foundational"))
        out[sid] = dict(verdict="pass", assessment="The section addresses its heading.", claims=claims, findings=[])
    return {"reviews": out}


@contextmanager
def job():
    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with patch.object(review, "validate_content", side_effect=lambda p, d: p):
                with checkpoints.scope("grounded", {"topic": TOPIC}):
                    yield checkpoints.current.get()


def test_humanities_course_keeps_a_historical_topic_interpretive():
    topic = "Colonial forestry policy and its ecological legacy"
    assert evidence.classify(topic, "History")[0] == ["interpretive"]
    assert "experimental" in evidence.classify(topic, "Biology")[0]
    assert evidence.classify("An experiment on colonial policy", "History")[0][0] == "experimental"


def test_saved_experimental_framing_is_corrected_in_place():
    plan = rail_plan()
    contract = evidence.build_contract(dict(D, input="Railway experiment"))
    contract = dict(contract, topic=TOPIC, disciplines=["experimental", "interpretive"], researchLedger=ledger())
    plan["evidenceContract"] = evidence.seal(contract)
    plan["academicPlan"] = dict(
        disciplines=["experimental", "interpretive"], researchQuestion="Who used the railway?",
        objectives=["Trace construction.", "Propose an experimental protocol for soil tests."],
        method="Synthesis of secondary accounts, paired with a proposed experimental protocol.",
        limitations=["Only abstracts were available."],
        sections=[dict(page=0, heading="Construction", objective="Describe construction and outline a proposed protocol.",
                       example="A pilot plot comparison.")],
        analysis=None, code=None,
    )
    fixed = academic_plan.drop_experimental_framing(plan, ["interpretive"])
    assert fixed["academicPlan"]["objectives"] == ["Trace construction."]
    assert fixed["academicPlan"]["method"] == "Synthesis of secondary accounts."
    assert fixed["academicPlan"]["sections"][0]["objective"] == "Describe construction."
    resealed = evidence.trusted(fixed["evidenceContract"])
    assert resealed["disciplines"] == ["interpretive"] and "variables" not in resealed["requirements"]
    assert resealed["researchLedger"] == ledger()
    assert fixed["body"] == plan["body"]
    assert academic_plan.drop_experimental_framing(plan, ["quantitative"]) is None


def categories(plan):
    return {f["category"] for f in review.deterministic(plan, D, sources(), None)}


def test_method_and_citation_form_findings():
    assert "method mismatch" in categories(rail_plan(
        GOOD + " A monitoring protocol is proposed with the independent variable set by the researcher."))
    assert "citation form" in categories(rail_plan(GOOD + " Citation 2 documents the tariffs."))
    assert "uncited reference" in categories(rail_plan(GOOD.replace("[1]", "")))
    assert not categories(rail_plan(GOOD)) & {"method mismatch", "citation form", "uncited reference"}
    assert "uncited reference" not in categories(rail_plan(GOOD.replace("[1]", ""), planned=False))


def test_excerpt_cut_inside_a_sentence_may_end_with_a_full_stop():
    assert review._quote_matches("Settlers lobbied the colonial office for branch lines into the highlands.", FIRST)
    assert not review._quote_matches("Settlers opposed the colonial office for branch lines.", FIRST)


def saved_failure(plan, claim, citation, quote):
    section = review.sections(plan, "caseStudy")["s1.0"]
    saved = dict(verdict="fail", assessment="Checked.", claims=[dict(
        block="1.1", claim=claim, basis="published", citation=citation, quote=quote, supported=False)],
        findings=[review._finding(section, "1.1", "unsupported claim", "major", review._UNESTABLISHED, claim)])
    return review.refresh_saved_review(saved, D, None, section, True, sources())


def test_saved_review_recovers_an_omitted_citation_but_not_an_invented_quote():
    plan = rail_plan(GOOD)
    fixed = saved_failure(plan, GOOD, "", sentences(FIRST)[0])
    assert fixed["verdict"] == "pass" and fixed["claims"][0]["citation"] == "1"
    assert saved_failure(plan, GOOD, "", "An invented sentence about porters and wages.")["verdict"] == "fail"


def test_reordered_complete_sentences_are_judged_in_source_order():
    first, second = sentences(FIRST)[:2]
    fixed = saved_failure(rail_plan(GOOD), GOOD, "1", f"{second} {first}")
    assert fixed["verdict"] == "pass" and fixed["claims"][0]["quote"] == f"{first} {second}"
    assert review._exact_span(f"{second} Porters were paid double wages in every coastal port.", FIRST) == ""


def test_clearing_a_saved_finding_checks_the_other_citation_in_the_block():
    other = "Harbour cranes were electrified by municipal engineers [2]."
    fixed = saved_failure(rail_plan(f"{GOOD} {other}"), GOOD, "", sentences(FIRST)[0])
    assert fixed["verdict"] == "fail" and fixed["findings"][0]["evidence"] == other


def test_a_stale_mismatched_review_is_reviewed_once_more():
    plan = rail_plan(GOOD, planned=False)
    calls = []

    async def bad(prompt, payload):
        return answer(payload, "An invented sentence about porters and wages.")

    async def good(prompt, payload):
        calls.append(sorted(payload["sections"]))
        return answer(payload)

    with job():
        assert asyncio.run(review.review_sections(plan, D, bad))["s1.0"]["verdict"] == "fail"
        assert asyncio.run(review.review_sections(plan, D, good))["s1.0"]["verdict"] == "pass"
        asyncio.run(review.review_sections(plan, D, good))
    assert calls == [["s1.0", "s2.0"]]


def test_unrepaired_sentence_is_withdrawn_and_length_restored_from_sources():
    order = []
    filler = "Missionary stations near the track opened schools for children of labourers [1]."

    async def call(prompt, payload):
        if prompt == review.REPAIR_PROMPT:
            order.append("repair")
            assert payload["mustRemove"] == {"1.1": [BAD]}
            assert payload["sourceMaterial"]
            return {"changes": {"1.1": GOOD + " " + BAD + " "}}
        if prompt == review.BALANCE_PROMPT:
            order.append("balance")
            assert BAD in payload["removedStatements"]
            return {"additions": {"1.1": BAD + " " + filler}}
        return answer(payload)

    async def rerender(candidate):
        order.append("render")
        if filler not in candidate["body"][0][2][1][1]:
            raise review.SparseLayout("Page 2: sparse body", {2: (0.7, 0.75)})
        return candidate

    with job():
        plan, result = asyncio.run(review.enforce(rail_plan(), D, call, rerender=rerender, grounded=True))
    text = plan["body"][0][2][1][1]
    assert result["status"] == "passed" and BAD not in text and filler in text
    assert order == ["repair", "balance", "balance", "render", "balance", "render"]


def test_corrected_draft_survives_a_layout_failure():
    repairs = []

    async def call(prompt, payload):
        if prompt == review.REPAIR_PROMPT:
            repairs.append(payload)
            return {"changes": {"1.1": GOOD}}
        if prompt == review.BALANCE_PROMPT:
            return {"additions": {}}
        return answer(payload)

    async def sparse(candidate):
        raise review.SparseLayout("Page 2: sparse body", {2: (0.6, 0.7)})

    async def fits(candidate):
        return candidate

    with job() as saved:
        with pytest.raises(academic_plan.RecoverableAcademicError):
            asyncio.run(review.enforce(rail_plan(), D, call, rerender=sparse, grounded=True))
        draft = review.review_input(rail_plan(), saved)
        assert draft["body"][0][2][1][1] == GOOD
        _, result = asyncio.run(review.enforce(draft, D, call, rerender=fits, grounded=True))
    assert result["status"] == "passed" and len(repairs) == 1


def test_humanities_verification_case_gets_its_own_department():
    assert custom_department("Sociology")["customDepartment"] == "Department of Sociology"
    assert custom_department("Civil Engineering") == {}


def test_a_cited_authors_purpose_is_not_this_reports_own():
    src = {"1": {"passage": "This paper examines how harbour dues shaped the settlement of fishing villages."}}
    assert review.borrowed_voice("This seminar report examines how harbour dues shaped the settlement of fishing villages [1].", src)
    assert not review.borrowed_voice("Okoro argues that harbour dues shaped the settlement of fishing villages [1].", src)


def test_figures_from_a_compiling_preprint_need_corroboration():
    passage = "Harbour dues rose (HPA); 12,000 boats left the coast; catches fell (Coastal Board studies)."
    src = {"1": {"url": "https://doi.org/10.5281/zenodo.1", "passage": passage}}
    sentence = "Some 12,000 boats left the coast after dues rose [1]."
    assert review.uncorroborated_preprint_figure(sentence, src)
    assert not review.uncorroborated_preprint_figure("Boats left the coast after 1990 [1].", src)
    src["2"] = {"url": "https://doi.org/10.1234/boats", "passage": "About 12,000 boats left."}
    assert not review.uncorroborated_preprint_figure(sentence, src)


def test_an_objective_resting_on_a_withdrawn_claim_is_retired():
    src = {"1": {"passage": "Elevated chloride rates in the Molo district versus the basin average (Water laboratory studies)."}}
    gone = ["Monitoring recorded elevated chloride rates in the Molo district [1]."]
    aims = ["Trace construction.", "Examine chloride exposure in the Molo district."]
    assert review.objectives_without(aims, gone, rail_plan(), src) == ["Trace construction."]
    assert review.objectives_without(aims, [BAD], rail_plan(), src) == aims
