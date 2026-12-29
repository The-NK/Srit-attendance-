"""Dated real-world figures are checked against established records, not only against the cited passage."""

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from portal.pdf_engine import academic_plan, checkpoints, evidence, independent_review
from tests.test_v15_academic import D, passing_review, report_plan

WRONG = "Kerala recorded a population of 12 million in the 2011 census, making it one of India's smaller states [1]."
DATED = "The 2011 census recorded 33.4 million residents in Kerala [1]."


def test_candidates_are_dated_figures_that_are_not_illustrative():
    statements = {
        "1.1": "Censuses began in 1872. " + WRONG,
        "1.2": "Assume 12000 households in 2024 for the illustrative survey.",
        "1.3": "Literacy rose steadily after 1991 across the state.",
        "1.4": "The survey sampled 400 households in each district.",
    }
    assert independent_review.statistic_candidates(statements) == {"1.1#1": WRONG}


@pytest.mark.parametrize("figures, correct", [
    ([{"stated": 12, "established": 33.4}], False),
    ([{"stated": 33.4, "established": 33.41}], True),
    ([{"stated": 34.9, "established": 33.4}], True),
    ([{"stated": 35.2, "established": 33.4}], False),
    ([{"stated": 12, "established": None}], True),
    ([{"stated": 300000, "bound": "at least", "established": 395995}], True),
    ([{"stated": 500000, "bound": "at least", "established": 395995}], False),
    ([{"stated": 500000, "bound": "at most", "established": 395995}], True),
    ([{"stated": 300000, "bound": "at most", "established": 395995}], False),
    ([], True),
])
def test_the_server_compares_stated_and_established_values(figures, correct):
    verdict = independent_review.statistic_verdict({"figures": figures})
    assert verdict["correct"] is correct


def test_a_model_verdict_without_figures_is_unusable():
    assert independent_review.statistic_verdict({"correct": True}) is None
    assert independent_review.statistic_verdict({"figures": ["33.4 million"]}) is None


@pytest.mark.parametrize("stated, established, sentence, correct", [
    (4.2, 4200000, "Brazil produced 4.2 million tonnes of coffee in 2020 [1].", True),
    (4.2, 4.21, "Brazil produced 4.2 million tonnes of coffee in 2020 [1].", True),
    ("4,200,000", 4200000, "Brazil produced 4,200,000 tonnes of coffee in 2020 [1].", True),
    (2.1, 4200000, "Brazil produced 2.1 million tonnes of coffee in 2020 [1].", False),
    (12, 12000, "The 2011 census counted 12 districts.", False),
])
def test_statistic_comparison_normalizes_number_and_unit_scale(stated, established, sentence, correct):
    verdict = independent_review.statistic_verdict(
        {"figures": [{"quantity": "coffee production, Brazil, 2020", "stated": stated, "established": established}]},
        sentence,
    )
    assert verdict["correct"] is correct


def test_a_preprint_does_not_outrank_an_official_source_for_a_national_total():
    sources = {
        "1": {"url": "https://doi.org/10.5281/zenodo.1234567", "title": "A preprint"},
        "2": {"url": "https://agriculture.gov.in/statistics", "title": "Official series"},
    }
    sentence = "National coffee production reached 2.1 million tonnes in 2020 [1]."
    issue = independent_review.preprint_national_figure(sentence, sources)
    assert "Official statistics outrank a preprint" in issue
    assert independent_review.preprint_national_figure(
        "National coffee production reached 4.2 million tonnes in 2020 [2].", sources,
    ) == ""


def _plan_with(sentence):
    plan = report_plan()
    plan["body"][1][2][1][1] = "Population counts shape public planning. " + sentence
    return plan


def _caller(established, sent):
    async def call(prompt, payload):
        if prompt == independent_review.STATISTIC_PROMPT:
            sent.append([s["id"] for s in payload["statements"]])
            return {"results": [
                dict(id=s["id"], correct=True, reason="", figures=[dict(
                    quantity="Kerala population, 2011 census", stated=12 if "12 million" in s["text"] else 33.4,
                    established=established, source="the 2011 census",
                )])
                for s in payload["statements"]
            ]}
        return passing_review(payload)
    return call


def test_figure_that_conflicts_with_official_records_is_a_major_finding_whatever_the_model_concludes():
    sent = []
    findings = asyncio.run(independent_review.technical_findings(_plan_with(WRONG), D, _caller(33.4, sent)))
    assert len(sent) == 1
    [finding] = findings
    assert (finding["block"], finding["category"], finding["severity"]) == ("2.1", "technical error", "major")
    assert finding["evidence"] == WRONG
    assert finding["message"].startswith(
        "The figure conflicts with established records: Kerala population, 2011 census is 12000000 in the report "
        "but 33400000 in the 2011 census"
    )


@pytest.mark.parametrize("sentence, established", [(DATED, 33.4), (WRONG, None)])
def test_matching_or_unknown_figures_pass(sentence, established):
    sent = []
    assert asyncio.run(independent_review.technical_findings(_plan_with(sentence), D, _caller(established, sent))) == []
    assert len(sent) == 1


def test_review_retries_when_a_repair_keeps_the_rejected_census_figure():
    repairs = []
    passage = (
        "The 2011 census recorded 33.4 million residents in Kerala, "
        "and Kerala recorded a population of 12 million in an earlier unofficial count."
    )

    def census_plan():
        plan = _plan_with(WRONG)
        plan["body"][0][2][1][1] = "European printers distributed books through regional markets."
        ledger = plan["evidenceContract"]["researchLedger"]
        ledger[0]["passage"] = passage
        plan["evidenceContract"] = evidence.seal({
            "academicVersion": 15, "disciplines": ["interpretive"], "researchLedger": ledger,
        })
        return plan

    def census_review(payload):
        reviews = {}
        for sid, section in payload["sections"].items():
            claims = []
            for block, content in section["blocks"].items():
                if not isinstance(content, str):
                    continue
                if "[1]" in content:
                    claims.append(dict(
                        block=block, claim=content, basis="published", citation=1, quote=passage,
                    ))
                else:
                    claims.append(dict(block=block, claim=content, basis="foundational"))
            reviews[sid] = dict(
                verdict="pass", assessment="The section addresses its heading.",
                claims=claims, findings=[],
            )
        return {"reviews": reviews}

    async def call(prompt, payload):
        if prompt == independent_review.STATISTIC_PROMPT:
            return {"results": [
                dict(id=s["id"], figures=[dict(
                    quantity="Kerala population, 2011 census",
                    stated=12 if "12 million" in s["text"] else 33.4,
                    established=33.4, source="the 2011 census",
                )])
                for s in payload["statements"]
            ]}
        if "statements" in payload:
            return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
        if prompt == independent_review.REPAIR_PROMPT:
            repairs.append(payload)
            block = payload["findings"][0]["block"]
            if len(repairs) == 1:
                return {"changes": {block: WRONG.replace("smaller states", "smaller Indian states")}}
            return {"changes": {block: DATED}}
        return census_review(payload)

    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("test-rejected-figure", {"topic": "census"}):
                plan, result = asyncio.run(independent_review.enforce(census_plan(), D, call))
    assert result["status"] == "passed"
    assert DATED in plan["body"][1][2][1][1]
    assert "still states the rejected figure" in repairs[1]["previousRepairRejected"]


def test_a_repair_that_keeps_a_rejected_figure_is_not_accepted():
    tokens = independent_review.rejected_figure_tokens([
        dict(stated=8.4, sentence="Brazil harvested 8.4 million tonnes of coffee in 2019 [1]."),
    ])
    assert tokens == ["8.4"]
    assert independent_review.repair_keeps_rejected_figure(
        "Brazil harvested 8.4 million tonnes of coffee in 2019 [1].", tokens,
    ) == ["8.4"]
    assert independent_review.repair_keeps_rejected_figure(
        "Brazil harvested 2.99 million tonnes of coffee in 2019 [1].", tokens,
    ) == []
    canal_tokens = independent_review.rejected_figure_tokens([
        dict(stated=3, sentence="Night closure reduced seepage by 3 millimetres on the lined reaches [3]."),
    ])
    assert canal_tokens == ["3"]
    assert independent_review.repair_keeps_rejected_figure(
        "Night closure reduced seepage by 3 millimetres on the lined reaches [3].", canal_tokens,
    ) == ["3"]
    assert independent_review.repair_keeps_rejected_figure(
        "Night closure reduced seepage on the lined reaches [3].", canal_tokens,
    ) == []


def test_repair_prompt_prefers_the_established_figure_over_a_conflicting_passage():
    prompt = " ".join(independent_review.REPAIR_PROMPT.split())
    assert "conflicts with established records" in prompt
    assert "does not justify keeping it" in prompt
    assert "Do not restore the rejected figure" in prompt
    assert "Do not copy an established value from the finding into the report" in prompt
    assert "supplied official source passage" in prompt


def test_repair_prompt_drops_a_finding_tied_to_an_unretrieved_study():
    prompt = " ".join(independent_review.REPAIR_PROMPT.split())
    assert "study or authority that was not retrieved" in prompt
    assert "only the unrecovered source reports" in prompt
    assert "Keep only what a supplied passage states" in prompt


def test_a_finding_attributed_to_an_unretrieved_survey_is_rejected():
    sentence = "Night closure reduced seepage by 0.6 meters on the lined reaches [1]."
    journal = {"1": {
        "url": "https://doi.org/10.1234/canal",
        "title": "Canal seepage review",
        "passage": "Night closure reduced seepage by 0.6 meters on the lined reaches (District laboratory survey).",
    }}
    retrieved = {
        "1": journal["1"],
        "2": {
            "url": "https://doi.org/10.1234/laboratory",
            "title": "District laboratory survey of canal seepage",
            "passage": "Night closure reduced seepage by 0.6 meters on the lined reaches.",
        },
    }
    assert independent_review.secondary_attributed_finding(sentence, journal)
    assert independent_review.secondary_attributed_finding(sentence, retrieved) == ""
    plain = {"1": {
        "url": "https://doi.org/10.1234/canal",
        "title": "Canal seepage review",
        "passage": "Night closure reduced seepage by 0.6 meters on the lined reaches.",
    }}
    assert independent_review.secondary_attributed_finding(sentence, plain) == ""
    assert independent_review.secondary_attributed_finding(
        "Lined reaches lost less water than unlined reaches [1].", journal,
    ) == ""
    elevated = "Regional monitoring recorded elevated chloride rates in the lower canal district [1]."
    attributed = {"1": {
        "url": "https://doi.org/10.1234/canal-chloride",
        "title": "Canal chloride review",
        "passage": (
            "Lower canal district chloride corridor; elevated chloride rates "
            "versus the basin average (District laboratory studies)."
        ),
    }}
    assert independent_review.secondary_attributed_finding(elevated, attributed)
    retrieved_rate = {
        "1": attributed["1"],
        "2": {
            "url": "https://doi.org/10.1234/laboratory-chloride",
            "title": "District laboratory studies of canal chloride",
            "passage": "Elevated chloride rates were recorded in the lower canal district.",
        },
    }
    assert independent_review.secondary_attributed_finding(elevated, retrieved_rate) == ""
    assert independent_review.secondary_official_figure(
        "Cultivar CN-8 was released for the lined canal reaches [1].",
        {"1": {
            "url": "https://doi.org/10.1234/canal",
            "passage": "Cultivar CN-8 was released for the lined canal reaches (Basin Authority).",
        }},
    ) == ""


def test_a_secondary_passage_cannot_stand_in_for_an_official_rate():
    sentence = (
        "The canal gauge fell 0.4 to 0.9 meters a year, with dry reaches expected by 2040 [1]."
    )
    passage = (
        "The canal gauge fell 0.4 to 0.9 meters a year, with dry reaches expected by 2040 (Basin Authority)."
    )
    journal = {"1": {"url": "https://doi.org/10.1234/canal-gauge", "passage": passage}}
    official = {"1": {"url": "https://statistics.gov.in/canal-gauge", "passage": passage}}
    assert independent_review.secondary_official_figure(sentence, journal)
    assert independent_review.secondary_official_figure(sentence, official) == ""
    study = {"1": {
        "url": "https://doi.org/10.1234/canal-gauge",
        "passage": "The surveyed canal gauge fell 0.4 to 0.9 meters a year on the sampled reaches.",
    }}
    assert independent_review.secondary_official_figure(
        "The surveyed canal gauge fell 0.4 to 0.9 meters a year on the sampled reaches [1].",
        study,
    ) == ""


def test_a_later_repair_cannot_restore_an_unofficial_canal_figure():
    sentence = "National canal rice production reached 48 million tonnes in 2019 [1]."
    removed = (
        "National canal rice production rose after the lined reaches were completed [1]. "
        "The survey calendar is still unresolved."
    )
    finished = "National canal rice production rose after the lined reaches were completed [1]."
    passage = (
        "National canal rice production reached 48 million tonnes in 2019. "
        "National canal rice production rose after the lined reaches were completed. "
        "Canal lining changes how much water reaches the fields. "
        "The lined canal serves the downstream rice plots."
    )
    repairs = []

    def canal_plan():
        plan = report_plan()
        plan["title"] = "Canal rice production"
        plan["body"][0][2][1][1] = "Canal lining changes how much water reaches the fields [1]."
        plan["body"][1][2][1][1] = "The lined canal serves the downstream rice plots. " + sentence
        ledger = [{
            "citation": 1, "title": "Canal rice production",
            "url": "https://doi.org/10.1234/canal-rice", "authors": ["Meera"], "year": 2019,
            "passage": passage, "metadataStatus": "verified", "evidenceScope": "abstract only",
        }]
        plan["refs"] = ["Meera (2019). Canal rice production. https://doi.org/10.1234/canal-rice"]
        plan["evidenceContract"] = evidence.seal({
            "academicVersion": 15, "disciplines": ["interpretive"], "researchLedger": ledger,
        })
        return plan

    def canal_review(payload):
        reviews = {}
        for sid, section in payload["sections"].items():
            claims = []
            findings = []
            for block, content in section["blocks"].items():
                if not isinstance(content, str):
                    continue
                if "[1]" in content:
                    excerpt = next(
                        part.strip() for part in content.split(". ")
                        if "[1]" in part
                    )
                    if not excerpt.endswith("."):
                        excerpt += "."
                    quote = (
                        "Canal lining changes how much water reaches the fields."
                        if "lined reaches" not in excerpt and "48 million" not in excerpt
                        else (
                            "National canal rice production reached 48 million tonnes in 2019."
                            if "48 million" in excerpt
                            else "National canal rice production rose after the lined reaches were completed."
                        )
                    )
                    claims.append(dict(
                        block=block, claim=excerpt, basis="published", citation=1, quote=quote,
                    ))
                else:
                    claims.append(dict(block=block, claim=content, basis="foundational"))
                if "still unresolved" in content:
                    findings.append(independent_review._finding(
                        section, block, "unsupported claim", "major",
                        "The cited source passage does not establish this published claim.",
                        "The survey calendar is still unresolved.",
                    ))
            reviews[sid] = dict(
                verdict="fail" if findings else "pass",
                assessment="The section addresses its heading.",
                claims=claims, findings=findings,
            )
        return {"reviews": reviews}

    async def call(prompt, payload):
        if prompt == independent_review.STATISTIC_PROMPT:
            return {"results": [dict(id=s["id"], correct=True, figures=[]) for s in payload["statements"]]}
        if "statements" in payload:
            return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
        if prompt == independent_review.REPAIR_PROMPT:
            repairs.append(payload)
            block = next(
                key for key, value in payload["blocks"].items()
                if "48 million" in str(value) or "lined reaches" in str(value) or "still unresolved" in str(value)
            )
            prefix = "The lined canal serves the downstream rice plots. "
            if len(repairs) == 1:
                return {"changes": {block: prefix + removed}}
            if len(repairs) == 2:
                return {"changes": {block: prefix + sentence + " The survey calendar is still unresolved."}}
            return {"changes": {block: prefix + finished}}
        return canal_review(payload)

    canal_d = dict(D, input="Canal rice production")
    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("test-restored-canal-figure", {"topic": "canal"}):
                plan, result = asyncio.run(
                    independent_review.enforce(canal_plan(), canal_d, call, max_repairs=3)
                )
    assert result["status"] == "passed"
    assert "48 million" not in plan["body"][1][2][1][1]
    assert len(repairs) == 3
    assert "restored a national or official figure" in repairs[2]["previousRepairRejected"]


def test_undated_national_coffee_production_needs_an_official_passage():
    sentence = "National coffee production reached 48 million tonnes [1]."
    journal = {"1": {
        "url": "https://doi.org/10.1234/coffee-trade",
        "passage": "National coffee production reached 48 million tonnes.",
    }}
    official = {"1": {
        "url": "https://statistics.gov.in/coffee-trade",
        "passage": "National coffee production reached 48 million tonnes.",
    }}
    assert independent_review.unverified_national_figure(sentence, journal)
    assert independent_review.unverified_national_figure(sentence, official) == ""
    assert independent_review.unverified_national_figure(
        "The sampled estate harvested 3 tonnes of coffee [1].",
        journal,
    ) == ""


def test_national_export_status_and_dated_production_need_an_official_passage():
    export = "The 2019 reforms made the country a major coffee exporter [1]."
    production = "By 2019, national coffee production had stagnated [1]."
    journal = {"1": {
        "url": "https://doi.org/10.1234/coffee-trade",
        "passage": "National coffee production stagnated in 2019, and the country became a major coffee exporter.",
    }}
    official = {"1": {
        "url": "https://statistics.gov.in/coffee-trade",
        "passage": "National coffee production stagnated in 2019, and the country became a major coffee exporter.",
    }}
    assert independent_review.unverified_national_figure(export, journal)
    assert independent_review.unverified_national_figure(production, journal)
    assert independent_review.unverified_national_figure(export, official) == ""
    assert independent_review.unverified_national_figure(production, official) == ""
    assert independent_review.unverified_national_figure(
        "Shade trees increased sampled yields by 12 percent between 2010 and 2018 [1].",
        journal,
    ) == ""


def test_an_official_board_figure_needs_an_official_passage():
    sentence = (
        "The River Basin Authority recorded a reservoir drawdown of 1.4 meters in 2019 [1]."
    )
    journal = {"1": {
        "url": "https://doi.org/10.1234/reservoir",
        "passage": "The River Basin Authority recorded a reservoir drawdown of 1.4 meters in 2019.",
    }}
    official = {"1": {
        "url": "https://statistics.gov.in/reservoir-2019",
        "passage": "The River Basin Authority recorded a reservoir drawdown of 1.4 meters in 2019.",
    }}
    assert independent_review.unofficial_official_figure(sentence, journal)
    assert independent_review.unofficial_official_figure(sentence, official) == ""
    assert independent_review.unofficial_official_figure(
        "The River Basin Authority reported its findings in 2019 [1].", journal,
    ) == ""


def test_missing_figures_fail_closed():
    async def call(prompt, payload):
        if prompt == independent_review.STATISTIC_PROMPT:
            return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
        return passing_review(payload)

    with pytest.raises(academic_plan.RecoverableAcademicError):
        asyncio.run(independent_review.technical_findings(_plan_with(WRONG), D, call))
