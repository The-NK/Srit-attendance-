"""Author-year citations, copied review quotes, and conflicting cited figures."""

import copy

import pytest

from portal.pdf_engine import evidence, independent_review

PASSAGE = (
    "Shade trees lowered peak leaf temperature on the sampled coffee plots. "
    "Regional coffee yield was 18 million tonnes in 2019."
)
CONFLICT = "Regional coffee yield was 18 million tonnes in 2019."
D = {"kind": "caseStudy", "input": "Shade trees on coffee farms", "notes": ""}


def coffee_plan(paragraph):
    plan = {
        "title": "Shade trees on coffee farms",
        "abstract": [],
        "body": [
            ["Canopy", "", [["h", "Canopy"], ["p", paragraph]]],
            ["Yield", "", [["h", "Yield"], ["p", "Yield depends on rainfall during flowering."]]],
            ["Conclusion", "", [["h", "Conclusion"], ["p", "Shade changes the canopy climate of the sampled plots."]]],
        ],
        "refs": [
            "Rao (2019). Shade and coffee yield. https://doi.org/10.1234/coffee",
            "National Statistics Office (2020). Crop estimates. https://statistics.gov.in/coffee",
        ],
    }
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [
            {
                "citation": 1, "title": "Shade and coffee yield",
                "url": "https://doi.org/10.1234/coffee", "authors": ["Rao"], "year": 2019,
                "passage": PASSAGE, "metadataStatus": "verified", "evidenceScope": "abstract only",
            },
            {
                "citation": 2, "title": "Crop estimates",
                "url": "https://statistics.gov.in/coffee", "authors": ["National Statistics Office"],
                "year": 2020, "passage": "Official coffee yield was 21 million tonnes in 2019.",
                "metadataStatus": "verified", "evidenceScope": "abstract only",
            },
        ],
    })
    return plan


def _review(plan, quote, claim):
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


def test_author_year_citation_must_be_reviewed():
    sentence = "Shade trees lowered peak leaf temperature on the sampled coffee plots (Rao, 2019)."
    plan = coffee_plan(sentence)
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    review = dict(
        verdict="pass", assessment="The sentence is reviewed without its named source.",
        claims=[dict(block=block, claim=sentence, basis="foundational")],
        findings=[],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    accepted, errors = independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, D, analysis,
    )
    assert errors and "citation review missing" in "; ".join(errors)
    assert not accepted


def test_author_year_citation_passes_with_a_source_quote():
    sentence = "Shade trees lowered peak leaf temperature on the sampled coffee plots (Rao, 2019)."
    plan = coffee_plan(sentence)
    inventory = independent_review.sections(plan, D["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    review = dict(
        verdict="pass", assessment="The named source is reviewed.",
        claims=[dict(block=block, claim=sentence, basis="published", citation=1, quote=PASSAGE)],
        findings=[],
    )
    _, sources, analysis = independent_review.source_evidence(plan, D)
    accepted, errors = independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, D, analysis,
    )
    assert not errors
    assert accepted[sid]["verdict"] == "pass"


def test_quote_copied_from_the_report_does_not_pass():
    sentence = "Shade trees lowered peak leaf temperature on the sampled coffee plots [1]."
    plan = coffee_plan(sentence)
    accepted, errors = _review(plan, sentence, sentence)
    assert not errors
    assert accepted[next(iter(accepted))]["verdict"] == "fail"


def test_quote_absent_from_the_source_does_not_pass():
    sentence = "Shade trees lowered peak leaf temperature on the sampled coffee plots [1]."
    plan = coffee_plan(sentence)
    accepted, errors = _review(plan, "An invented quotation that is absent from this source.", sentence)
    assert not errors
    assert accepted[next(iter(accepted))]["verdict"] == "fail"


def test_quote_absent_from_the_source_still_fails_an_unsupported_claim():
    sentence = "Shade trees stabilize root temperature during a drought and change the harvest date [1]."
    plan = coffee_plan(sentence)
    accepted, errors = _review(plan, "An invented quotation that is absent from this source.", sentence)
    assert not errors
    assert accepted[next(iter(accepted))]["verdict"] == "fail"


def test_cited_passage_with_a_different_figure_is_rejected():
    sentence = "Regional coffee yield was 21 million tonnes in 2019 [1]."
    plan = coffee_plan(sentence)
    _, sources, analysis = independent_review.source_evidence(plan, D)
    findings = independent_review.deterministic(plan, D, sources, analysis)
    assert any("different million tonnes figure" in item["message"] for item in findings)


def test_cited_passage_with_the_same_figure_is_kept():
    sentence = "Regional coffee yield was 18 million tonnes in 2019 [1]."
    plan = coffee_plan(sentence)
    _, sources, analysis = independent_review.source_evidence(plan, D)
    findings = independent_review.deterministic(plan, D, sources, analysis)
    assert not any("different million tonnes figure" in item["message"] for item in findings)


def test_national_total_needs_an_official_passage():
    sentence = "National coffee production reached 18 million tonnes in 2019 [1]."
    plan = coffee_plan(sentence)
    _, sources, analysis = independent_review.source_evidence(plan, D)
    findings = independent_review.deterministic(plan, D, sources, analysis)
    assert any("not stated in a retrieved official source passage" in item["message"] for item in findings)

    irrigated = coffee_plan("Net irrigated area reached 4 million hectares in 2019 [1].")
    _, sources, analysis = independent_review.source_evidence(irrigated, D)
    findings = independent_review.deterministic(irrigated, D, sources, analysis)
    assert any("not stated in a retrieved official source passage" in item["message"] for item in findings)

    india = coffee_plan("India recorded a coffee yield of 18 million tonnes in 2019 [1].")
    _, sources, analysis = independent_review.source_evidence(india, D)
    findings = independent_review.deterministic(india, D, sources, analysis)
    assert any("not stated in a retrieved official source passage" in item["message"] for item in findings)

    confirmed = coffee_plan("National coffee production reached 21 million tonnes in 2019 [2].")
    _, sources, analysis = independent_review.source_evidence(confirmed, D)
    findings = independent_review.deterministic(confirmed, D, sources, analysis)
    assert not any("not stated in a retrieved official source passage" in item["message"] for item in findings)


def test_decade_national_total_needs_an_official_passage():
    sentence = "India produced 12 million tonnes of tea in the mid-1980s [1]."
    plan = {
        "title": "Tea output in the hill districts",
        "abstract": [],
        "body": [
            ["Output", "", [["h", "Output"], ["p", sentence]]],
            ["Conclusion", "", [["h", "Conclusion"], ["p", "Tea output follows the recorded harvest."]]],
        ],
        "refs": [
            "Menon (1988). Hill-district tea. https://doi.org/10.1234/tea",
            "National Statistics Office (1988). Tea estimates. https://statistics.gov.in/tea",
        ],
    }
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["quantitative"],
        "researchLedger": [
            {
                "citation": 1, "title": "Hill-district tea",
                "url": "https://doi.org/10.1234/tea", "authors": ["Menon"], "year": 1988,
                "passage": "Hill-district estates reported a smaller processed-tea harvest.",
                "metadataStatus": "verified", "evidenceScope": "abstract only",
            },
            {
                "citation": 2, "title": "Tea estimates",
                "url": "https://statistics.gov.in/tea", "authors": ["National Statistics Office"],
                "year": 1988, "passage": "The statistical note describes the tea districts and omits the harvest total.",
                "metadataStatus": "verified", "evidenceScope": "abstract only",
            },
        ],
    })
    data = {"kind": "caseStudy", "input": "Tea output in the hill districts", "notes": ""}
    _, sources, analysis = independent_review.source_evidence(plan, data)
    findings = independent_review.deterministic(plan, data, sources, analysis)
    assert any("not stated in a retrieved official source passage" in item["message"] for item in findings)

    confirmed = dict(plan)
    confirmed["body"] = [
        ["Output", "", [["h", "Output"], ["p", "India produced 12 million tonnes of tea in the mid-1980s [2]."]]],
        ["Conclusion", "", [["h", "Conclusion"], ["p", "Tea output follows the recorded harvest."]]],
    ]
    confirmed["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["quantitative"],
        "researchLedger": [
            {
                "citation": 1, "title": "Hill-district tea",
                "url": "https://doi.org/10.1234/tea", "authors": ["Menon"], "year": 1988,
                "passage": "Hill-district estates reported a smaller processed-tea harvest.",
                "metadataStatus": "verified", "evidenceScope": "abstract only",
            },
            {
                "citation": 2, "title": "Tea estimates",
                "url": "https://statistics.gov.in/tea", "authors": ["National Statistics Office"],
                "year": 1988, "passage": "Official tea production was 12 million tonnes in the mid-1980s.",
                "metadataStatus": "verified", "evidenceScope": "abstract only",
            },
        ],
    })
    _, sources, analysis = independent_review.source_evidence(confirmed, data)
    findings = independent_review.deterministic(confirmed, data, sources, analysis)
    assert not any("not stated in a retrieved official source passage" in item["message"] for item in findings)


def test_national_share_needs_an_official_passage():
    sentence = "More than 35 percent of national coffee procurement came from two districts [1]."
    plan = coffee_plan(sentence)
    _, sources, analysis = independent_review.source_evidence(plan, D)
    findings = independent_review.deterministic(plan, D, sources, analysis)
    flagged = [item for item in findings if "not stated in a retrieved official source passage" in item["message"]]
    assert flagged
    assert "35" in (flagged[0].get("rejectedFigures") or [])

    confirmed = coffee_plan("More than 35 percent of national coffee procurement came from two districts [2].")
    confirmed["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["interpretive"],
        "researchLedger": [
            {
                "citation": 1, "title": "Shade and coffee yield",
                "url": "https://doi.org/10.1234/coffee", "authors": ["Rao"], "year": 2019,
                "passage": PASSAGE, "metadataStatus": "verified", "evidenceScope": "abstract only",
            },
            {
                "citation": 2, "title": "Crop estimates",
                "url": "https://statistics.gov.in/coffee", "authors": ["National Statistics Office"],
                "year": 2020,
                "passage": "Official records show 35 percent of national coffee procurement came from two districts.",
                "metadataStatus": "verified", "evidenceScope": "abstract only",
            },
        ],
    })
    _, sources, analysis = independent_review.source_evidence(confirmed, D)
    findings = independent_review.deterministic(confirmed, D, sources, analysis)
    assert not any("not stated in a retrieved official source passage" in item["message"] for item in findings)

    study = coffee_plan("The sampled plots increased shade cover by 35 percent after pruning.")
    _, sources, analysis = independent_review.source_evidence(study, D)
    findings = independent_review.deterministic(study, D, sources, analysis)
    assert not any("not stated in a retrieved official source passage" in item["message"] for item in findings)


def test_ministry_figure_needs_an_official_citation():
    sentence = (
        "According to the Ministry of Agriculture, regional coffee yield was 21 million tonnes in 2019 [1]."
    )
    plan = coffee_plan(sentence)
    _, sources, analysis = independent_review.source_evidence(plan, D)
    findings = independent_review.deterministic(plan, D, sources, analysis)
    assert any("official statistical release" in item["message"] for item in findings)

    official = (
        "According to the Ministry of Agriculture, regional coffee yield was 21 million tonnes in 2019 [2]."
    )
    plan = coffee_plan(official)
    _, sources, analysis = independent_review.source_evidence(plan, D)
    findings = independent_review.deterministic(plan, D, sources, analysis)
    assert not any("official statistical release" in item["message"] for item in findings)


def test_short_author_token_is_not_a_named_citation():
    sources = {"1": {"authors": ["K"], "year": 2019, "passage": PASSAGE, "url": "https://doi.org/10.1234/coffee"}}
    assert independent_review.named_citations("Plot K yielded more in 2019.", sources) == []


def test_a_quote_about_the_same_place_does_not_support_an_unstated_method():
    source = {"authors": ["Rao"], "year": 2019, "title": "Canal plots"}
    claim = (
        "Experimental plots would use a randomized block design on the sampled canal reaches [1]."
    )
    quote = "Night closure reduced seepage on the sampled canal reaches."
    assert not independent_review.quote_supports_claim(claim, quote, source, "Canal seepage")
    supported = "Night closure reduced seepage on the sampled canal reaches [1]."
    assert independent_review.quote_supports_claim(supported, quote, source, "Canal seepage")
    paraphrased = (
        "Night closure reduced seepage and lowered water loss on the lined canal reaches [1]."
    )
    canal_quote = (
        "Lined canal reaches lost less water than unlined reaches on the sampled clay soils. "
        "Night closure reduced seepage on the lined reaches."
    )
    assert independent_review.quote_supports_claim(
        paraphrased, canal_quote, source, "Canal seepage on lined reaches",
    )


def test_source_quote_must_share_the_claim_terms():
    source = {"authors": ["Rao"], "year": 2019}
    supported = "Shade trees lowered peak leaf temperature on the sampled coffee plots (Rao, 2019)."
    topic = "Shade trees on coffee farms"
    assert independent_review.quote_supports_claim(supported, PASSAGE, source, topic)
    unsupported = (
        "Shade trees stabilize root temperature during a drought and change the harvest date (Rao, 2019)."
    )
    assert not independent_review.quote_supports_claim(unsupported, PASSAGE, source, topic)

    plan = coffee_plan(unsupported.replace("(Rao, 2019)", "[1]"))
    accepted, errors = _review(plan, PASSAGE, unsupported.replace("(Rao, 2019)", "[1]"))
    assert not errors
    assert accepted[next(iter(accepted))]["verdict"] == "fail"


def test_repeated_table_can_be_replaced_by_a_paragraph():
    block = ["table", [["Metric", "Result"], ["Period", "3.9 s"]], [0.5, 0.5], "Results"]
    paragraph = (
        "The evaluation compares the calculated period with the assumed design limit "
        "and records whether the illustrative case stays inside that limit."
    )
    replaced = independent_review._replace(block, paragraph, "caseStudy")
    assert replaced[0] == "p"
    assert "design limit" in replaced[1]


def test_copied_quote_without_passage_support_fails_the_canal_claim():
    passage = "The lined canal reduced measured seepage on the sampled distributary."
    sentence = "Canal lining raised the monsoon discharge at the head regulator [1]."
    plan = {
        "title": "Seepage on a lined irrigation canal",
        "abstract": [],
        "body": [
            ["Seepage", "", [["h", "Seepage"], ["p", sentence]]],
            ["Conclusion", "", [["h", "Conclusion"], ["p", "The lining changed the measured seepage."]]],
        ],
        "refs": ["Iyer (2018). Canal seepage on a lined distributary. https://doi.org/10.1234/canal"],
    }
    plan["evidenceContract"] = evidence.seal({
        "academicVersion": 15,
        "disciplines": ["quantitative"],
        "researchLedger": [{
            "citation": 1, "title": "Canal seepage on a lined distributary",
            "url": "https://doi.org/10.1234/canal", "authors": ["Iyer"], "year": 2018,
            "passage": passage, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }],
    })
    data = {"kind": "caseStudy", "input": "Seepage on a lined irrigation canal", "notes": ""}
    inventory = independent_review.sections(plan, data["kind"])
    sid = next(iter(inventory))
    block = next(iter(inventory[sid]["blocks"]))
    review = dict(
        verdict="pass", assessment="The cited discharge claim is reviewed.",
        claims=[dict(block=block, claim=sentence, basis="published", citation=1, quote=sentence)],
        findings=[],
    )
    _, sources, analysis = independent_review.source_evidence(plan, data)
    accepted, errors = independent_review._validate_reviews(
        {"reviews": {sid: review}}, {sid: inventory[sid]}, sources, data, analysis,
    )
    assert not errors
    assert accepted[sid]["verdict"] == "fail"
    assert any("does not establish" in item["message"] for item in accepted[sid]["findings"])


def test_named_citation_helper_resolves_the_coffee_source():
    plan = coffee_plan("Shade trees lowered peak leaf temperature [1].")
    _, sources, _ = independent_review.source_evidence(plan, D)
    assert independent_review.named_citations("Canopy cooling is reported by Rao et al., 2019.", sources) == ["1"]
    assert independent_review.citation_numbers("Yield rose (Rao, 2019) [1].", sources) == ["1"]
    assert copy.deepcopy(sources)["1"]["year"] == 2019
