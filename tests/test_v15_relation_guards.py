"""Reversed relations in cited claims: deterministic detection, per-dimension verdicts and repair."""

import asyncio
import json
from pathlib import Path

import pytest

from portal.pdf_engine import claim_guards as cg, entailment, guard_repair, relation_guards as rg
from tests.test_v15_grounded_repair import job
from tests.test_v15_guard_repair import MORE, engine, recover, swap, text_of
from tests.test_v15_preflight_mutations import D, POLICY, findings, judge, report, source
from portal.pdf_engine import independent_review as review

DEV = json.loads((Path(__file__).parent / "fixtures" / "relation_dev.json").read_text("utf8"))
DIMS = [name for name, _ in rg.CHECKS]


def conflict(claim, quote):
    return cg.conflict(claim, quote, {"passage": quote})


@pytest.mark.parametrize("dim", DIMS)
def test_development_conflicts_are_refused_with_a_repairable_reason(dim):
    rows = [(q, c) for d, label, q, c in DEV if d == dim and label == "conflict"]
    found = [conflict(c, q) for q, c in rows]
    assert sum(map(bool, found)) >= len(rows) - 1, [c for (_, c), f in zip(rows, found) if not f]
    assert all(guard_repair.guarded(f) for f in found if f)


@pytest.mark.parametrize("dim", DIMS)
def test_development_paraphrases_pass(dim):
    assert [(c, conflict(c, q)) for d, label, q, c in DEV
            if d == dim and label == "faithful" and conflict(c, q)] == []


def test_title_can_supply_the_group_studied():
    quote = "Daily walking lowered blood pressure in elderly patients."
    claim = "Daily walking lowered blood pressure in children."
    assert cg.conflict(claim, quote, {"passage": quote})
    assert not cg.conflict(claim, quote, {"passage": quote, "title": "Walking in children and the elderly"})


def test_same_figure_with_opposite_direction():
    quote = "We find that HYVs increased yields by 44% between 1965 and 2010"
    assert "opposite direction" in conflict("The adoption of these varieties decreased crop yields by 44 percent.",
                                            quote)
    assert not conflict("The adoption of these varieties increased crop yields by 44 percent.", quote)


@pytest.mark.parametrize("quote,claim", [
    ("Salmon runs in restored streams were larger than in channelised streams.",
     "Salmon runs in channelised streams were smaller than in restored streams."),
    ("The viscosity of the oil drops when it is heated and climbs when it is cooled.",
     "When the oil is cooled, its viscosity climbs."),
])
def test_restated_conditions_pass(quote, claim):
    assert not conflict(claim, quote)


# (quote, the same comparison from the other side, a genuine reversal)
CONVERSE = [
    ("Firms that exported paid higher average wages than firms that sold only domestically.",
     "Average wages at firms selling only domestically were lower than those at exporting firms.",
     "Average wages at firms selling only domestically were higher than those at exporting firms."),
    ("Firms that exported paid higher average wages than firms that sold only domestically.",
     "Firms that sold only domestically paid lower average wages than firms that exported.",
     "Firms that exported paid lower average wages than firms that sold only domestically."),
    ("Students who attended tutoring earned higher exam scores than students who studied alone.",
     "Exam scores among students studying alone were lower than among students attending tutoring.",
     "Students who studied alone earned higher exam scores than students who attended tutoring."),
    ("Households with solar panels had lower electricity bills than households with diesel generators.",
     "Electricity bills for households with diesel generators were higher than for households with solar panels.",
     "Households with solar panels had higher electricity bills than households with diesel generators."),
    ("Workers trained online showed lower error rates than workers trained in classrooms.",
     "Workers trained in classrooms showed higher error rates than workers trained online.",
     "Workers trained online showed higher error rates than workers trained in classrooms."),
    ("Workers trained online showed lower error rates than workers trained in classrooms.",
     "Compared with workers trained online, workers trained in classrooms showed higher error rates.",
     "Workers trained in classrooms showed lower error rates than workers trained online."),
    ("Plots receiving compost produced higher maize yields than plots receiving urea.",
     "Maize yields on plots receiving urea were lower than on plots receiving compost.",
     "Maize yields on plots receiving compost were lower than on plots receiving urea."),
]


@pytest.mark.parametrize("quote,good,bad", CONVERSE)
def test_comparison_restated_from_the_other_side(quote, good, bad):
    assert not conflict(good, quote)
    assert guard_repair.guarded(conflict(bad, quote))


def test_converse_comparison_does_not_excuse_another_change():
    quote = ("Drip irrigation produced higher yields than furrow irrigation. "
             "Mulching reduced evaporation losses from the topsoil.")
    claim = ("Furrow irrigation produced lower yields than drip irrigation. "
             "Mulching increased evaporation losses from the topsoil.")
    assert "opposite direction" in conflict(claim, quote)


def test_gallons_for_litres():
    assert "different unit" in conflict("The tank holds 450 gallons.", "The tank holds 450 litres.")


# ------------------------------------------------------------------ repair routes

REPAIRS = {
    "cause": ("Turbulence in the wake is caused by blade vibration.",
              "Blade vibration causes turbulence in the wake [1].",
              "Blade vibration is caused by turbulence in the wake [1].", "reverses cause and effect"),
    "association": ("Coffee intake was associated with lower dementia incidence in the cohort.",
                    "Coffee intake was linked to lower dementia incidence in the cohort [1].",
                    "Coffee intake causes lower dementia incidence in the cohort [1].",
                    "turns an association into a cause"),
    "comparison": ("Drip irrigation produced higher yields than furrow irrigation.",
                   "Drip irrigation gave higher yields than furrow irrigation [1].",
                   "Furrow irrigation produced higher yields than drip irrigation [1].", "reverses the comparison"),
    "comparator": ("The algorithm achieved higher accuracy than logistic regression.",
                   "The algorithm reached higher accuracy than logistic regression [1].",
                   "The algorithm achieved higher accuracy than gradient boosting [1].", "changes the comparator"),
    "added comparison": ("Mangrove restoration stores carbon in coastal sediments.",
                         "Mangrove restoration stores carbon within coastal sediments [1].",
                         "Mangrove restoration outperformed seagrass planting at storing carbon in coastal "
                         "sediments [1].", "adds a comparison"),
    "population": ("Microcredit raised savings among rural households.",
                   "Among rural households, microcredit raised savings [1].",
                   "Among urban households, microcredit raised savings [1].", "changes the group studied"),
    "widened": ("In a single-centre pilot study, the therapy shortened recovery in infants.",
                "In a single-centre pilot study, the therapy shortened the recovery of infants [1].",
                "The therapy shortened recovery worldwide [1].", "widens the group studied"),
    "direction": ("Caching shortens response latency for repeated queries.",
                  "For repeated queries, caching shortens response latency [1].",
                  "For repeated queries, caching prolongs response latency [1].", "opposite direction"),
    "negation": ("Mindfulness training had no significant effect on exam anxiety.",
                 "Mindfulness training showed no significant effect on exam anxiety [1].",
                 "Mindfulness training significantly reduced exam anxiety [1].", "reverses the negation"),
    "certainty": ("Exposure to the solvent may damage peripheral nerves.",
                  "Exposure to the solvent might damage peripheral nerves [1].",
                  "Exposure to the solvent damages peripheral nerves [1].", "states as a certainty"),
}


@pytest.mark.parametrize("name", REPAIRS)
def test_each_refusal_is_repaired_in_the_loop(name):
    passage, good, bad, why = REPAIRS[name]
    verdict, _ = judge(bad, passage)
    assert not verdict["ok"] and why in verdict["reason"], verdict
    out, result = recover(report(f"{MORE} {bad}", ledger=[source(1, passage)]), fix=swap(bad, good))
    assert good in text_of(out) and bad not in text_of(out)
    assert result["history"][0]["findings"][0]["category"] == "unsupported claim"


# ------------------------------------------------------------------ per-dimension verdicts

QUOTE = "Turbulence in the wake is caused by blade vibration."
CLAIM = "Blade vibration causes turbulence in the wake [1]."
ALL_OK = dict.fromkeys(entailment.DIMENSIONS, "ok")


def ask(answers, claims=(CLAIM,)):
    """Run the judge; ``answers(n, claim)`` gives the fields of each result."""
    src, calls = {"1": source(1, QUOTE)}, []

    async def call(prompt, payload):
        calls.append(payload)
        return {"results": [dict(dict(id=c["id"], supported=True, evidence=[1], reason=""),
                                 **answers(len(calls), c["claim"])) for c in payload["claims"]]}

    async def go():
        with entailment.scope(POLICY):
            await entailment.judge(list(claims), src, call)
            return [entailment.verdict(c, src["1"]) for c in claims]
    return asyncio.run(go()), calls


def test_prompt_and_payload_ask_per_dimension():
    for dim in entailment.DIMENSIONS:
        assert f"- {dim}:" in entailment.PROMPT and f'"{dim}":' in entailment.PROMPT
    (v,), calls = ask(lambda n, c: dict(checks=ALL_OK))
    assert "causality" in calls[0]["claims"][0]["focus"]
    assert v == dict(ok=True, quote=QUOTE, checks=ALL_OK) and len(calls) == 1


@pytest.mark.parametrize("dim", entailment.DIMENSIONS)
def test_one_conflicting_dimension_overrides_approval(dim):
    (v,), calls = ask(lambda n, c: dict(checks=dict(ALL_OK, **{dim: "conflict"})))
    assert not v["ok"] and dim in v["reason"] and guard_repair.guarded(v["reason"]) and len(calls) == 1


def test_conflicting_refusal_cannot_be_kept_as_textbook_knowledge():
    (v,), _ = ask(lambda n, c: dict(supported=False, evidence=[], standard=True, reason="Differs.",
                                    checks=dict(ALL_OK, causality="conflict")))
    assert not v.get("standard") and v["reason"].endswith("Differs.")


def test_incomplete_checks_are_asked_once_more():
    (v,), calls = ask(lambda n, c: dict(checks={"direction": "ok"} if n == 1 else ALL_OK))
    assert v["ok"] and len(calls) == 2


@pytest.mark.parametrize("bad", [{"direction": "ok"}, dict(ALL_OK, causality="maybe"), "fine", ["ok"]])
def test_persistently_unusable_checks_fail_closed_within_budget(bad):
    (v,), calls = ask(lambda n, c: dict(checks=bad))
    assert not v["ok"] and len(calls) == 2 and guard_repair.guarded(v["reason"])


def test_omitted_checks_in_a_structured_answer_are_not_accepted():
    other = "Turbulence in the wake results from blade vibration [1]."
    (a, b), calls = ask(lambda n, c: dict(checks=ALL_OK) if c.startswith("Blade") else {}, (CLAIM, other))
    assert a["ok"] and not b["ok"] and len(calls) == 2


def test_batch_and_retry_limits_are_unchanged():
    assert entailment.BATCH == 20 and entailment.GUARDS == "claim-guards-v6"


def test_dimension_refusal_is_repaired_in_the_loop():
    bad = "Blade vibration causes turbulence in the wake of the rotor [1]."
    inner = engine(swap(bad, CLAIM))

    async def call(prompt, payload):
        out = await inner(prompt, payload)
        if prompt == entailment.PROMPT:
            for c, r in zip(payload["claims"], out["results"]):
                r["checks"] = dict(ALL_OK, population="conflict" if "rotor" in c["claim"] else "na")
        return out

    with job():
        out, result = asyncio.run(review.enforce(report(f"{MORE} {bad}", ledger=[source(1, QUOTE)]), D, call,
                                                 grounded=True))
    assert result["status"] == "passed" and findings(out, D) == []
    assert CLAIM in text_of(out) and bad not in text_of(out)
