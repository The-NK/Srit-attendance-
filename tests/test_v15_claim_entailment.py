"""Cited claims may not add a strength, condition, result or mechanism the passage does not state."""

import asyncio

from portal.pdf_engine import entailment, independent_review as review

ON = {"entailment": entailment.VERSION}

PASSAGES = {
    2: (
        "Objective This survey aims to systematically map the rapidly evolving landscape of AI agents in healthcare. "
        "It addresses the critical need to adapt general-purpose agentic frameworks characterized by autonomy, planning, "
        "and tool use to the high-stakes, safety-critical constraints of medical decision-making and patient care."
    ),
    4: (
        "Key contributions include a scalable architecture for embedding constitutional constraints in autonomous systems. "
        "This work establishes a foundation for developing trustworthy autonomous systems that can operate safely in complex moral landscapes."
    ),
    5: (
        "The article examines the modification of the architecture of LLM agents designed for planning and making decisions "
        "in problems where the language model must not only form a response, but also perform a sequence of actions to be checked. "
        "The main idea of the work is to move from the basic goal-plan-action-observation contour to a managed agent architecture, "
        "in which reasoning, memory, tool calls and risk control are combined by a common state protocol. "
        "Linear and branched planning modes, mechanisms of long-term memory, instrumental interaction, multi-agent role allocation, "
        "and procedures for safe escalation to a person are considered."
    ),
}

FAILURES = (
    (2, "Systematic mapping of this field highlights distinct priorities; healthcare research, for instance, focuses heavily on the adaptation of agentic frameworks to safety-critical environments where autonomy and tool-use must be strictly bounded [2]."),
    (5, "This structured approach enables the agent to adapt its actions based on observation cycles rather than relying on static responses, thereby supporting more reliable performance in dynamic environments [5]."),
    (5, "Designers choose between linear modes for simple tasks or branched planning for complex, multi-stage objectives, supported by memory mechanisms that store interaction history [5]."),
    (5, "Effective implementation depends on integrating tool-use modules and formalizing procedures for safe human escalation during uncertain tasks [5]."),
    (4, "This approach supports the development of trustworthy systems by ensuring that complex planning processes adhere to established safety boundaries during execution [4]."),
)

REPAIRED = (
    (2, "This healthcare survey maps the field and addresses the need to adapt general-purpose agentic frameworks characterized by autonomy, planning, and tool use to the high-stakes, safety-critical constraints of medical decision-making and patient care [2]."),
    (5, "The cited chapter examines planning problems in which the language model must perform a sequence of actions to be checked, and describes a move from the basic goal-plan-action-observation contour to a managed agent architecture [5]."),
    (5, "The chapter considers linear and branched planning modes and mechanisms of long-term memory [5]."),
    (5, "The chapter considers instrumental interaction and procedures for safe escalation to a person [5]."),
    (4, "This approach supplies a foundation for developing trustworthy autonomous systems that can operate safely in complex moral landscapes [4]."),
)


def source(number):
    return {
        str(number): dict(
            title="Source",
            url=f"https://doi.org/10.1234/{number}",
            passage=PASSAGES[number],
            metadataStatus="verified",
            evidenceScope="abstract only",
        )
    }


def accepting_judge():
    async def call(prompt, payload):
        return {"results": [
            dict(id=row["id"], supported=True, evidence=[1], reason="")
            for row in payload["claims"]
        ]}
    return call


def test_added_facts_are_absent_from_the_observed_passages():
    for number, claim in FAILURES:
        assert entailment.unsupported_addition(claim, PASSAGES[number])
    for number, claim in REPAIRED:
        assert entailment.unsupported_addition(claim, PASSAGES[number]) == ""


def test_a_permissive_judge_cannot_accept_the_five_observed_failures():
    for number, claim in FAILURES:
        sources = source(number)
        with entailment.scope(ON):
            asyncio.run(entailment.judge([claim], sources, accepting_judge()))
            assert not entailment.verdict(claim, sources[str(number)])["ok"]
            assert not review.quote_supports_claim(claim, PASSAGES[number], sources[str(number)])
            assert review.supporting_passage_quote(claim, sources[str(number)]) == ""
            issue = review._claim_scope_issue(claim, sources, False, None, "")
            assert issue and issue[0] == "unsupported claim"


def test_qualified_replacements_remain_supported_when_the_passage_states_them():
    for number, claim in REPAIRED:
        sources = source(number)
        with entailment.scope(ON):
            asyncio.run(entailment.judge([claim], sources, accepting_judge()))
            assert entailment.verdict(claim, sources[str(number)])["ok"]
            assert review.quote_supports_claim(claim, PASSAGES[number], sources[str(number)])
            assert review.supporting_passage_quote(claim, sources[str(number)])


def test_review_qualifies_an_added_fact_inside_the_same_submission():
    from tests.test_v15_grounded_repair import answer, job
    from tests.test_v15_paragraph_repair import plan_for
    from portal.pdf_engine import evidence

    wrong = FAILURES[0][1].replace("[2]", "[1]")
    fixed = (
        "The survey charts healthcare agents and asks how frameworks built around autonomy, "
        "planning and tool use can meet the safety demands of clinical decisions and patient care [1]."
    )
    plan = plan_for(wrong, **ON)
    contract = evidence.trusted(plan["evidenceContract"])
    contract["researchLedger"][0]["passage"] = PASSAGES[2]
    plan["evidenceContract"] = evidence.seal(contract)
    plan["refs"][0] = "Xu (2026). Healthcare agents. https://doi.org/10.1234/m1"

    async def call(prompt, payload):
        if prompt == entailment.PROMPT:
            return await accepting_judge()(prompt, payload)
        if prompt == review.REPAIR_PROMPT:
            blocks = payload.get("blocks") or {}
            return {"changes": {key: fixed for key in blocks}}
        if "statements" in payload or "sections" in payload:
            return answer(payload)
        return {"defects": [], "changes": {}, "results": []}

    with job():
        repaired, result = asyncio.run(review.enforce(plan, {"kind": "caseStudy", "input": "AI agents", "notes": ""}, call, grounded=True))
    assert result["status"] == "passed"
    assert fixed in repaired["body"][0][2][1][1]
    assert "focuses heavily" not in repaired["body"][0][2][1][1]


ATTACHMENT_PASSAGES = {
    1: (
        "The design of this layer determines whether the agent functions primarily as a research assistant, "
        "a portfolio co-pilot, or a more autonomous decision system."
    ),
    2: (
        "Results The review presents a quantitative landscape analysis showing exponential growth in the field. "
        "Agent Capabilities include tool use, reasoning, memory, and multi-agent collaboration."
    ),
    3: (
        "The present Mini Review has a narrower, evidence-oriented purpose: to compare selected clinical and "
        "agent-related systems by their demonstrated capabilities and evidence maturity, and to discuss "
        "implementation challenges. It provides five illustrative examples rather than a comprehensive survey "
        "of available systems."
    ),
}

ATTACHMENT_FAILURES = (
    (1, "That design choice determines whether the agent mainly assists research, supports a portfolio, or acts more autonomously [1]."),
    (2, "These components reflect an exponential growth in the number of agents developed to assist clinical researchers and practitioners [2]."),
    (3, "Current literature provides illustrative examples of these systems, though many remain in the proof-of-concept phase rather than serving as comprehensive comparative surveys [3]."),
)

ATTACHMENT_REPAIRED = (
    (1, "In that financial-agent account, layer design decides whether an agent acts chiefly as a research aid, a portfolio co-pilot, or a more autonomous decision system [1]."),
    (2, "The survey reports a quantitative landscape analysis and exponential growth in the healthcare-agent field [2]."),
    (3, "The Mini Review compares selected systems through five illustrative examples and does not attempt a full survey of available systems [3]."),
)


def attachment_source(number):
    return {
        str(number): dict(
            title="Source",
            url=f"https://doi.org/10.1234/a{number}",
            passage=ATTACHMENT_PASSAGES[number],
            metadataStatus="verified",
            evidenceScope="abstract only",
        )
    }


def test_a_permissive_judge_cannot_accept_the_attachment_failures():
    for number, claim in ATTACHMENT_FAILURES:
        sources = attachment_source(number)
        assert entailment.unsupported_attachment(claim, ATTACHMENT_PASSAGES[number])
        with entailment.scope(ON):
            asyncio.run(entailment.judge([claim], sources, accepting_judge()))
            assert not entailment.verdict(claim, sources[str(number)])["ok"]
            assert not review.quote_supports_claim(claim, ATTACHMENT_PASSAGES[number], sources[str(number)])
            assert review.supporting_passage_quote(claim, sources[str(number)]) == ""
            issue = review._claim_scope_issue(claim, sources, False, None, "")
            assert issue and issue[0] == "unsupported claim"


def test_attachment_repairs_remain_supported_when_the_passage_states_them():
    for number, claim in ATTACHMENT_REPAIRED:
        sources = attachment_source(number)
        assert entailment.unsupported_attachment(claim, ATTACHMENT_PASSAGES[number]) == ""
        with entailment.scope(ON):
            asyncio.run(entailment.judge([claim], sources, accepting_judge()))
            assert entailment.verdict(claim, sources[str(number)])["ok"]
            assert review.quote_supports_claim(claim, ATTACHMENT_PASSAGES[number], sources[str(number)])


def test_review_repairs_a_mismatched_citation_inside_the_same_submission():
    from tests.test_v15_grounded_repair import answer, job
    from tests.test_v15_paragraph_repair import plan_for
    from portal.pdf_engine import evidence

    wrong = ATTACHMENT_FAILURES[0][1]
    fixed = ATTACHMENT_REPAIRED[0][1]
    plan = plan_for(
        "In the healthcare survey, coordination is the way multi-agent systems split complex tasks, interact, and reach solutions [1]. "
        + wrong,
        **ON,
    )
    contract = evidence.trusted(plan["evidenceContract"])
    contract["researchLedger"][0]["passage"] = (
        "Coordination is how multi-agent systems decompose complex tasks, interact, and converge on solutions. "
        + ATTACHMENT_PASSAGES[1]
    )
    plan["evidenceContract"] = evidence.seal(contract)

    async def call(prompt, payload):
        if prompt == entailment.PROMPT:
            results = []
            for row in payload["claims"]:
                claim_words = set(row["claim"].casefold().split())
                best, score = 1, -1
                source = payload["sources"].get(str(row.get("source") or "1")) or next(iter(payload["sources"].values()))
                for index, sentence in source["sentences"].items():
                    overlap = len(claim_words & set(str(sentence).casefold().split()))
                    if overlap > score:
                        best, score = int(index), overlap
                results.append(dict(id=row["id"], supported=True, evidence=[best], reason=""))
            return {"results": results}
        if prompt == review.REPAIR_PROMPT:
            blocks = payload.get("blocks") or {}
            return {"changes": {
                key: (
                    "In the healthcare survey, coordination is the way multi-agent systems split complex tasks, interact, and reach solutions [1]. "
                    + fixed
                )
                for key in blocks
            }}
        if "statements" in payload or "sections" in payload:
            return answer(payload)
        return {"defects": [], "changes": {}, "results": []}

    with job():
        repaired, result = asyncio.run(review.enforce(plan, {"kind": "caseStudy", "input": "AI agents", "notes": ""}, call, grounded=True))
    assert result["status"] == "passed"
    assert fixed in repaired["body"][0][2][1][1]
    assert "That design choice" not in repaired["body"][0][2][1][1]


COPIED_FAILURE = (
    "The cited work establishes a foundation for developing trustworthy autonomous systems "
    "that can operate safely in complex moral landscapes [4]."
)
COPIED_PASSAGE = (
    "This work establishes a foundation for developing trustworthy autonomous systems "
    "that can operate safely in complex moral landscapes."
)
FIELD_PROPOSAL_FAILURE = (
    "Current research addresses the lack of built-in moral constraints by proposing frameworks "
    "that integrate hierarchical ethical reasoning directly into the architecture [4]."
)
FIELD_PROPOSAL_PASSAGE = (
    "Autonomous systems are increasingly deployed in critical domains where ethical decision-making "
    "is paramount, yet current approaches lack robust mechanisms for embedding moral constraints "
    "directly into agent architectures. This paper introduces Constitutional Agent, a novel framework "
    "that integrates constitutional AI principles into autonomous decision-making systems through a "
    "multi-layered ethical reasoning architecture."
)
FIELD_PROPOSAL_REPAIR = (
    "The paper notes that current approaches lack robust mechanisms for embedding moral constraints, "
    "and it introduces a framework that integrates constitutional principles into autonomous "
    "decision-making [4]."
)


def test_copied_source_wording_is_rejected_even_when_the_passage_states_it():
    from portal.pdf_engine.paragraph_repair import copied_from, sentence_issue

    sources = {"4": dict(title="Source", url="https://doi.org/10.1234/c4", passage=COPIED_PASSAGE,
                         metadataStatus="verified", evidenceScope="abstract only")}
    assert copied_from(COPIED_FAILURE, sources) == "4"
    issue = sentence_issue(COPIED_FAILURE, sources, None)
    assert issue and issue[0] == "copied wording"
    paraphrase = (
        "This paper's framework is a basis for trustworthy autonomous systems intended to "
        "operate safely across complex moral questions [4]."
    )
    assert copied_from(paraphrase, sources) == ""


def test_a_permissive_judge_cannot_accept_a_field_wide_proposal():
    sources = {"4": dict(title="Source", url="https://doi.org/10.1234/c4", passage=FIELD_PROPOSAL_PASSAGE,
                         metadataStatus="verified", evidenceScope="abstract only")}
    assert entailment.unsupported_attachment(FIELD_PROPOSAL_FAILURE, FIELD_PROPOSAL_PASSAGE)
    assert entailment.unsupported_attachment(FIELD_PROPOSAL_REPAIR, FIELD_PROPOSAL_PASSAGE) == ""
    with entailment.scope(ON):
        asyncio.run(entailment.judge([FIELD_PROPOSAL_FAILURE, FIELD_PROPOSAL_REPAIR], sources, accepting_judge()))
        assert not entailment.verdict(FIELD_PROPOSAL_FAILURE, sources["4"])["ok"]
        assert entailment.verdict(FIELD_PROPOSAL_REPAIR, sources["4"])["ok"]
        assert not review.quote_supports_claim(FIELD_PROPOSAL_FAILURE, FIELD_PROPOSAL_PASSAGE, sources["4"])


def test_a_faithful_paraphrase_is_not_treated_as_an_added_fact():
    passage = "Raising interest rates reduced household borrowing across the surveyed provinces."
    claim = "Families in the studied regions took on fewer loans after credit became dearer [1]."
    assert entailment.unsupported_addition(claim, passage) == ""
    sources = {"1": dict(title="Source", url="https://doi.org/10.1234/z", passage=passage,
                         metadataStatus="verified", evidenceScope="abstract only")}
    with entailment.scope(ON):
        asyncio.run(entailment.judge([claim], sources, accepting_judge()))
        assert review.quote_supports_claim(claim, passage, sources["1"])
