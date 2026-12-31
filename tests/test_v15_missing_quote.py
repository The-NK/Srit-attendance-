"""A missing reviewer quote is judged from the passage; a dropped citation cannot keep its figure."""

import asyncio

from portal.pdf_engine import evidence, independent_review

GLACIER = (
    "South-facing glacier slopes lost more ice than north-facing slopes during the sampled melt season. "
    "The survey recorded a 12 percent decline in ice thickness on the south-facing slopes."
)
CANAL = (
    "Lined canal reaches lost less water than unlined reaches on the sampled clay soils. "
    "Night closure reduced seepage on the lined reaches."
)
D = {"kind": "caseStudy", "input": "Glacier melt on sampled slopes", "notes": ""}


def glacier_plan(paragraph):
    plan = {
        "title": "Glacier melt on sampled slopes",
        "abstract": [],
        "body": [
            ["Melt", "", [["h", "Melt"], ["p", paragraph]]],
            ["Slopes", "", [["h", "Slopes"], ["p", "Slope aspect changes the hours of direct sunlight."]]],
            ["Conclusion", "", [["h", "Conclusion"], ["p", "Aspect changes the melt pattern of the sampled slopes."]]],
        ],
        "refs": ["Iyer (2018). Glacier melt and slope aspect. https://doi.org/10.1234/glacier"],
    }
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Glacier melt and slope aspect",
            "url": "https://doi.org/10.1234/glacier", "authors": ["Iyer"], "year": 2018,
            "passage": GLACIER, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    return plan


def _review(plan, claim, quote=""):
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    review = dict(
        verdict="pass", assessment="The cited statement is reviewed.",
        claims=[dict(block=block, claim=claim, basis="published", citation=1, quote=quote)],
        findings=[],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    return independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, D, analysis,
    )


def test_missing_quote_uses_a_passage_that_states_the_claim():
    sentence = (
        "South-facing glacier slopes lost more ice than north-facing slopes "
        "during the sampled melt season [1]."
    )
    accepted, errors = _review(glacier_plan(sentence), sentence)
    assert not errors
    review = accepted[next(iter(accepted))]
    assert review["verdict"] == "pass"
    assert "south-facing" in review["claims"][0]["quote"].casefold()


def test_quote_from_another_source_does_not_pass():
    sentence = (
        "South-facing glacier slopes lost more ice than north-facing slopes "
        "during the sampled melt season [1]."
    )
    accepted, errors = _review(
        glacier_plan(sentence), sentence,
        "Lined canal reaches lost less water than unlined reaches on the sampled clay soils.",
    )
    assert not errors
    review = accepted[next(iter(accepted))]
    assert review["verdict"] == "fail"
    assert review["claims"][0]["supported"] is False


def test_in_passage_quote_can_yield_to_a_supporting_canal_span():
    sentence = "Night closure reduced seepage on the lined reaches [1]."
    plan = glacier_plan(sentence)
    plan["title"] = "Canal seepage on lined reaches"
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": CANAL, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]
    weak = "Lined canal reaches lost less water than unlined reaches on the sampled clay soils."
    accepted, errors = _review(plan, sentence, weak)
    assert not errors
    review = accepted[next(iter(accepted))]
    assert review["verdict"] == "pass"
    quote = review["claims"][0]["quote"]
    assert quote != weak
    assert independent_review._quote_matches(quote, CANAL)
    assert independent_review.quote_supports_claim(
        sentence, quote, {"title": "Canal seepage"}, "Canal seepage on lined reaches",
    )
    unsupported = "Night closure changed the harvest calendar of the sampled valley [1]."
    other = glacier_plan(unsupported)
    other["title"] = plan["title"]
    other["evidenceContract"] = plan["evidenceContract"]
    other["refs"] = plan["refs"]
    accepted, errors = _review(other, unsupported, weak)
    assert not errors
    assert accepted[next(iter(accepted))]["verdict"] == "fail"
    assert accepted[next(iter(accepted))]["claims"][0]["supported"] is False


def test_an_omitted_citation_field_uses_the_citation_in_the_sentence():
    sentence = "Night closure reduced seepage on the lined reaches [1]."
    plan = glacier_plan(sentence)
    plan["title"] = "Canal seepage on lined reaches"
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": CANAL, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    review = dict(
        verdict="pass", assessment="The cited statement is reviewed.",
        claims=[dict(
            block=block, claim=sentence, basis="published", citation="",
            quote="Night closure reduced seepage on the lined reaches.",
        )],
        findings=[],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    accepted, errors = independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, D, analysis,
    )
    assert not errors
    accepted_review = accepted[next(iter(accepted))]
    assert accepted_review["verdict"] == "pass"
    assert accepted_review["claims"][0]["citation"] == "1"
    assert accepted_review["claims"][0]["supported"] is True

    review["claims"][0]["quote"] = sentence
    accepted, errors = independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, D, analysis,
    )
    assert not errors
    rejected = accepted[next(iter(accepted))]
    assert rejected["verdict"] == "fail"
    assert rejected["claims"][0]["supported"] is False


def test_supplied_quote_absent_from_the_canal_passage_does_not_pass():
    sentence = "Night closure reduced seepage on the lined reaches [1]."
    plan = glacier_plan(sentence)
    plan["title"] = "Canal seepage on lined reaches"
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": CANAL, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]
    accepted, errors = _review(plan, sentence, "An invented quotation that is absent from this source.")
    assert not errors
    review = accepted[next(iter(accepted))]
    assert review["verdict"] == "fail"
    assert review["findings"][0]["category"] == "unsupported claim"


def test_missing_quote_can_use_neighbouring_passage_sentences():
    sentence = (
        "Lined canal reaches lost less water than unlined reaches, and night closure "
        "reduced seepage on the lined reaches [1]."
    )
    plan = glacier_plan(sentence)
    plan["title"] = "Canal seepage on lined reaches"
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": CANAL, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]
    accepted, errors = _review(plan, sentence)
    assert not errors
    review = accepted[next(iter(accepted))]
    assert review["verdict"] == "pass"
    quote = review["claims"][0]["quote"]
    assert independent_review._quote_matches(quote, CANAL)
    assert independent_review.quote_supports_claim(sentence, quote, {"title": "Canal seepage"}, "Canal seepage on lined reaches")


def test_missing_quote_still_fails_a_fact_the_passage_omits():
    sentence = "Night closure changed the harvest calendar of the sampled valley [1]."
    accepted, errors = _review(glacier_plan(sentence), sentence)
    assert not errors
    assert accepted[next(iter(accepted))]["verdict"] == "fail"


def test_report_aim_with_a_citation_is_a_placement_finding():
    sentence = "This case study evaluates glacier melt and its slope outcomes [1]."
    accepted, errors = _review(glacier_plan(sentence), sentence)
    assert not errors
    review = accepted[next(iter(accepted))]
    assert review["verdict"] == "fail"
    assert "report's own aims" in review["findings"][0]["message"]


def test_saved_missing_quote_is_rejudged_from_the_passage():
    sentence = (
        "South-facing glacier slopes lost more ice than north-facing slopes "
        "during the sampled melt season [1]."
    )
    plan = glacier_plan(sentence)
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    saved = dict(
        verdict="fail", assessment="The reviewer omitted the quote.",
        claims=[dict(block=block, claim=sentence, basis="published", citation="1", quote="", supported=False)],
        findings=[independent_review._finding(
            inventory[sid], block, "unsupported claim", "major",
            "The cited source passage does not establish this published claim.", sentence,
        )],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    refreshed = independent_review.refresh_saved_review(
        saved, D, analysis, inventory[sid], False, sources,
    )
    assert refreshed["verdict"] == "pass"
    assert refreshed["findings"] == []


def _canal_review_plan(sentence):
    plan = glacier_plan(sentence)
    plan["title"] = "Canal seepage on lined reaches"
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": CANAL, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]
    return plan


def _canal_answer(payload, quote):
    reviews = {}
    for sid, section in payload["sections"].items():
        claims = []
        for block, content in section["blocks"].items():
            if not isinstance(content, str):
                continue
            if "[1]" in content:
                claims.append(dict(
                    block=block, claim=content, basis="published", citation="1", quote=quote,
                ))
            else:
                claims.append(dict(block=block, claim=content, basis="foundational"))
        reviews[sid] = dict(
            verdict="pass", assessment="The section addresses canal seepage.",
            claims=claims, findings=[],
        )
    return {"reviews": reviews}


def test_a_quotation_absent_from_the_canal_passage_is_reviewed_again():
    sentence = "Night closure reduced seepage on the lined reaches [1]."
    plan = _canal_review_plan(sentence)
    calls = []

    async def call(prompt, payload):
        calls.append(prompt)
        quote = (
            "An invented quotation that is absent from this source."
            if len(calls) == 1
            else "Night closure reduced seepage on the lined reaches."
        )
        return _canal_answer(payload, quote)

    reviews = asyncio.run(independent_review.review_sections(
        plan, dict(D, input="Canal seepage on lined reaches"), call,
    ))
    cited = next(review for review in reviews.values() if any(
        claim.get("citation") == "1" for claim in review["claims"]
    ))
    assert len(calls) >= 2
    assert cited["verdict"] == "pass"
    assert cited["claims"][0]["supported"] is True


def test_a_repeated_absent_canal_quotation_still_fails():
    sentence = "Night closure reduced seepage on the lined reaches [1]."
    plan = _canal_review_plan(sentence)

    async def call(prompt, payload):
        return _canal_answer(payload, "An invented quotation that is absent from this source.")

    reviews = asyncio.run(independent_review.review_sections(
        plan, dict(D, input="Canal seepage on lined reaches"), call,
    ))
    cited = next(review for review in reviews.values() if any(
        claim.get("citation") == "1" for claim in review["claims"]
    ))
    assert cited["verdict"] == "fail"
    assert cited["claims"][0]["supported"] is False


def test_saved_in_passage_quote_is_rejudged_from_a_canal_span():
    sentence = "Night closure reduced seepage on the lined reaches [1]."
    plan = glacier_plan(sentence)
    plan["title"] = "Canal seepage on lined reaches"
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": CANAL, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    weak = "Lined canal reaches lost less water than unlined reaches on the sampled clay soils."
    saved = dict(
        verdict="fail", assessment="The quoted sentence does not state the claim.",
        claims=[dict(
            block=block, claim=sentence, basis="published", citation="1",
            quote=weak, supported=False,
        )],
        findings=[independent_review._finding(
            inventory[sid], block, "unsupported claim", "major",
            "The cited source passage does not establish this published claim.", sentence,
        )],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    refreshed = independent_review.refresh_saved_review(
        saved, D, analysis, inventory[sid], False, sources,
    )
    assert refreshed["verdict"] == "pass"
    assert refreshed["findings"] == []
    assert refreshed["claims"][0]["quote"] != weak


def test_a_paraphrased_glacier_list_can_use_the_passage_wording():
    passage = (
        "The slope survey combined south-facing aspects, a 12 percent ice-thickness decline, "
        "and the sampled melt season."
    )
    supported = (
        "The survey combined south-facing aspect, ice thickness decline, and the sampled melt season [1]."
    )
    omitted = (
        "The survey combined south-facing aspect, crop diversification, and reduced chemical dependence [1]."
    )
    source = {"title": "Glacier melt and slope aspect"}
    topic = "Glacier melt on sampled slopes"
    assert independent_review.quote_supports_claim(supported, passage, source, topic)
    assert not independent_review.quote_supports_claim(omitted, passage, source, topic)
    spelling = (
        "The laboratory combined a chemical stabilizer, a lined tray, and a sealed lid [1]."
    )
    lab = "The laboratory combined a chemical stabiliser, a lined tray, and a sealed lid."
    assert independent_review.quote_supports_claim(
        spelling, lab, {"title": "Laboratory tray"}, "Laboratory tray",
    )


def test_a_grouped_canal_quote_must_support_one_clause():
    claim = (
        "The first survey describes lined reaches, and the second describes night closure [1, 2]."
    )
    supported = "Night closure reduced seepage on the lined reaches."
    unrelated = "The laboratory published an unrelated historical account of canal masonry."
    assert independent_review.quote_supports_claim(
        claim, "The survey describes lined canal reaches.", {"title": "Canal seepage"}, "Canal seepage",
    )
    assert independent_review.quote_supports_claim(claim, supported, {"title": "Canal seepage"}, "Canal seepage")
    assert not independent_review.quote_supports_claim(claim, unrelated, {"title": "Canal seepage"}, "Canal seepage")

    sentence = (
        "Canal policy notes mention lined reaches, crop diversification, and reduced chemical dependency [1]."
    )
    assert not independent_review.quote_supports_claim(
        sentence, CANAL, {"title": "Canal seepage on lined reaches"}, "Canal seepage on lined reaches",
    )
    plan = glacier_plan(sentence)
    plan["title"] = "Canal seepage on lined reaches"
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": CANAL, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]
    accepted, errors = _review(plan, sentence, CANAL)
    assert not errors
    review = accepted[next(iter(accepted))]
    assert review["verdict"] == "fail"
    assert review["claims"][0]["supported"] is False


def test_a_saved_canal_pass_is_rechecked_against_the_quote_rule():
    sentence = (
        "Canal policy notes mention lined reaches, crop diversification, and reduced chemical dependency [1]."
    )
    plan = glacier_plan(sentence)
    plan["title"] = "Canal seepage on lined reaches"
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": CANAL, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    saved = dict(
        verdict="pass", assessment="The cited statement is reviewed.",
        claims=[dict(block=block, claim=sentence, basis="published", citation="1", quote=CANAL, supported=True)],
        findings=[],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    refreshed = independent_review.refresh_saved_review(
        saved, D, analysis, inventory[sid], False, sources,
    )
    assert refreshed["verdict"] == "fail"
    assert refreshed["claims"][0]["supported"] is False


def test_a_missing_citation_finding_drops_when_the_canal_passage_states_the_claim():
    sentence = "Night closure reduced seepage on the lined reaches [1]."
    plan = glacier_plan(sentence)
    plan["title"] = "Canal seepage on lined reaches"
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on lined reaches",
            "url": "https://doi.org/10.1234/canal", "authors": ["Meera"], "year": 2018,
            "passage": CANAL, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    plan["refs"] = ["Meera (2018). Canal seepage on lined reaches. https://doi.org/10.1234/canal"]
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    saved = dict(
        verdict="fail", assessment="A named claim lacks a citation.",
        claims=[dict(
            block=block, claim=sentence, basis="published", citation="1",
            quote="Night closure reduced seepage on the lined reaches.", supported=True,
        )],
        findings=[independent_review._finding(
            inventory[sid], block, "missing citation", "major",
            "Add a citation for the named seepage claim.",
            "The claim regarding 'night closure' lacks a citation.",
        )],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    refreshed = independent_review.refresh_saved_review(
        saved, D, analysis, inventory[sid], False, sources,
    )
    assert refreshed["findings"] == []
    assert refreshed["verdict"] == "pass"


def test_repair_cannot_drop_the_citation_and_keep_the_figure():
    sources = {"1": {"passage": GLACIER}}
    original = "The survey recorded a 12 percent decline in ice thickness on the south-facing slopes [1]."
    repaired = "The survey recorded a 12 percent decline in ice thickness on the south-facing slopes."
    message = independent_review.repair_uncites_source_quantity(original, repaired, sources)
    assert "citation [1]" in message
    canal_sources = {"1": {"passage": CANAL}}
    kept = independent_review.repair_uncites_source_quantity(
        "Night closure reduced seepage on the lined reaches [1].",
        "Night closure reduced seepage on the lined reaches [1].",
        canal_sources,
    )
    assert kept == ""


def test_summary_without_a_calculation_is_the_report_scope():
    sentence = "The synthesis indicates that lined canal reaches lose less water than unlined reaches."
    plan = glacier_plan("South-facing glacier slopes lost more ice than north-facing slopes during the sampled melt season [1].")
    plan["body"][-1] = ["Conclusion", "", [["h", "Conclusion"], ["p", sentence]]]
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["experimental", "interpretive"],
        "researchLedger": evidence.trusted(plan["evidenceContract"])["researchLedger"],
    })
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(sid for sid, section in inventory.items() if section["section"] == "Conclusion")
    block = next(iter(inventory[sid]["blocks"]))
    review = dict(
        verdict="pass", assessment="The conclusion restates the report.",
        claims=[dict(block=block, claim=sentence, basis="computed")],
        findings=[],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    accepted, errors = independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, D, analysis, True,
    )
    assert not errors
    assert accepted[sid]["verdict"] == "pass"
    assert accepted[sid]["claims"][0]["basis"] == "scope"


def test_national_figure_finding_rejects_every_non_year_number():
    sentence = "National canal water use rose from 0.4 million cubic metres in 1998 to 1.6 million cubic metres in 2018 [1]."
    plan = glacier_plan(sentence)
    plan["body"][0][2][1][1] = (
        "National canal rice production rose from 0.4 million tonnes in 1998 "
        "to 1.6 million tonnes in 2018 [1]."
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    findings = independent_review.deterministic(plan, D, sources, analysis)
    official = [item for item in findings if "official source passage" in item["message"]]
    assert official
    assert "0.4" in official[0]["rejectedFigures"]
    assert "1.6" in official[0]["rejectedFigures"]
    ranged = glacier_plan(sentence)
    ranged["body"][0][2][1][1] = (
        "National canal rice production rose from 0.4 million tonnes in 1998-99 "
        "to 1.6 million tonnes in 2018-19 [1]."
    )
    _, sources, analysis = independent_review.source_evidence(ranged, D)
    ranged_findings = independent_review.deterministic(ranged, D, sources, analysis)
    ranged_official = [item for item in ranged_findings if "official source passage" in item["message"]]
    assert ranged_official
    assert "99" not in ranged_official[0]["rejectedFigures"]
    assert "19" not in ranged_official[0]["rejectedFigures"]
