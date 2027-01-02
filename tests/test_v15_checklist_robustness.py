"""The per-dimension checklist survives realistic model formatting, and relation guards spare ordinary prose."""

import asyncio
import json

import pytest

from portal.pdf_engine import claim_guards as cg, entailment, guard_repair
from tests.test_v15_preflight_mutations import POLICY, source

QUOTE = "Turbulence in the wake is caused by blade vibration."
CLAIM = "Blade vibration causes turbulence in the wake [1]."
DIMS = entailment.DIMENSIONS
OK = dict.fromkeys(DIMS, "ok")
BAD = dict(OK, causality="conflict")


def ask(fields, outer=None):
    src, calls = {"1": source(1, QUOTE)}, []

    async def call(prompt, payload):
        calls.append(payload)
        rows = [dict(dict(id=c["id"], supported=True, evidence=[1], reason=""), **fields) for c in payload["claims"]]
        return dict({"results": rows}, **(outer(rows[0]["id"]) if outer else {}))

    async def go():
        with entailment.scope(POLICY):
            await entailment.judge([CLAIM], src, call)
            return entailment.verdict(CLAIM, src["1"])
    return asyncio.run(go()), len(calls)


SHAPES = {
    "extra key": lambda d: dict(d, numbers="ok", notes="nothing else"),
    "underscored": lambda d: {k: "not_applicable" if v == "ok" else v for k, v in d.items()},
    "null": lambda d: {k: None if k != "causality" and v == "ok" else v for k, v in d.items()},
    "annotated": lambda d: {k: f"{v}: see the source" for k, v in d.items()},
    "nested": lambda d: {k: {"status": v, "reason": ""} for k, v in d.items()},
    "records": lambda d: [{"dimension": k, "status": v} for k, v in d.items()],
    "single keys": lambda d: [{k: v} for k, v in d.items()],
    "pairs": lambda d: [[k, v] for k, v in d.items()],
    "positional": lambda d: [d[k] for k in DIMS],
    "strings": lambda d: [f"{k}: {v}" for k, v in d.items()],
    "one string": lambda d: ", ".join(f"{k}={v}" for k, v in d.items()),
    "json string": json.dumps,
    "aliases": lambda d: {("causation" if k == "causality" else k.title()): v.upper() for k, v in d.items()},
}


@pytest.mark.parametrize("shape", SHAPES)
def test_formatted_approval_passes_on_the_first_call(shape):
    v, calls = ask({"checks": SHAPES[shape](OK)})
    assert v["ok"] and calls == 1, v


@pytest.mark.parametrize("shape", SHAPES)
def test_formatted_conflict_still_binds(shape):
    v, calls = ask({"checks": SHAPES[shape](BAD)})
    assert not v["ok"] and "causality" in v["reason"] and calls == 1, v


@pytest.mark.parametrize("word", ["conflicting", "contradiction", "not_ok", "partial conflict", "Conflict (reversed)"])
def test_other_words_for_a_conflict_bind(word):
    v, _ = ask({"checks": dict(OK, causality=word)})
    assert not v["ok"] and "causality" in v["reason"]


def test_conflict_under_an_unknown_key_binds():
    v, _ = ask({"checks": dict(OK, magnitude="conflict")})
    assert not v["ok"] and guard_repair.guarded(v["reason"])


@pytest.mark.parametrize("fields", [{"checklist": BAD}, BAD])
def test_conflict_placed_elsewhere_in_the_result_binds(fields):
    v, _ = ask(fields)
    assert not v["ok"] and "causality" in v["reason"]


def test_conflict_in_a_top_level_checklist_binds():
    v, _ = ask({}, lambda cid: {"checks": {cid: BAD}})
    assert not v["ok"] and "causality" in v["reason"]


@pytest.mark.parametrize("checks", [dict.fromkeys(DIMS, False), dict.fromkeys(DIMS, True), {"causality": "ok"}])
def test_repeated_approval_with_no_conflict_on_exposed_points_stands(checks):
    v, calls = ask({"checks": checks})
    assert v["ok"] and calls == 2, v


@pytest.mark.parametrize("checks", [dict(dict.fromkeys(DIMS, True), causality=False),
                                    dict.fromkeys(DIMS, None), {"causality": "ok", "direction": "unclear"},
                                    {"direction": "ok"}])
def test_ambiguous_or_missing_answers_fail_closed(checks):
    v, calls = ask({"checks": checks})
    assert not v["ok"] and calls == 2, v


def test_empty_checklist_everywhere_counts_as_no_checklist():
    v, calls = ask({"checks": {}})
    assert v["ok"] and calls == 1


def test_prompt_shows_checks_inside_a_result_and_limits_conflicts():
    example = json.loads(entailment.PROMPT.strip().splitlines()[-1].rstrip("."))
    assert set(example["checks"]) == set(DIMS) and "supported" in example
    assert "never true, false or null" in entailment.PROMPT and "still answer all six" in entailment.PROMPT


def test_focus_ignores_unrelated_sentences():
    passage = f"{QUOTE} Costs may rise. Children were not asked. Rural adults might refuse."
    assert entailment.focus(CLAIM, passage) == ["direction", "causality", "certainty"]


def conflict(claim, quote):
    return cg.conflict(claim, quote, {"passage": quote})


@pytest.mark.parametrize("quote,claim", [
    ("Nurses reported higher burnout than physicians.", "Physicians reported less burnout than nurses."),
    ("Renters had lower savings than owners.", "Owners had more savings than renters."),
    ("Income is inversely related to crime in cities.", "Crime in cities is directly related to income."),
    ("Education increases earnings.", "Earnings increase with education."),
    ("Napoleon decisively defeated the Austrian army, which may have ended the coalition.",
     "Napoleon decisively defeated the Austrian army."),
    ("The treaty guarantees fishing rights that coastal states may exercise.",
     "Coastal states hold guaranteed fishing rights under the treaty, which guarantees fishing rights."),
    ("Readers may refer to the appendix for derivations.", "Derivations are in the appendix for readers."),
    ("Settlers in New England cleared forests for farming.", "Settlers in America cleared forests for farming."),
    ("Researchers at Stanford studied sleep in adolescents in Japan.",
     "Sleep in Japanese adolescents was studied by American researchers."),
    ("Migration from villages swelled the labour force.", "Migrants to cities swelled the labour force."),
    ("Mosquito nets reduced malaria transmission.", "Bed nets reduced malaria transmission among people."),
    ("Users navigate the interface with a mouse.", "People navigate the interface using a pointing device."),
    ("Fish consumption lowered cardiovascular risk.", "Eating seafood lowered cardiovascular risk in humans."),
    ("Childhood adversity predicts depression later in life.", "Depression in adults is predicted by early adversity."),
])
def test_ordinary_restatements_pass(quote, claim):
    assert not conflict(claim, quote)


@pytest.mark.parametrize("quote,claim", [
    ("Nurses reported higher burnout than physicians.", "Nurses reported less burnout than physicians."),
    ("Nurses reported higher burnout than physicians.", "Physicians reported more burnout than nurses."),
    ("Income is inversely proportional to crime in cities.", "Income is directly proportional to crime in cities."),
    ("Education increases earnings.", "Earnings increase education."),
    ("The solvent may decisively damage peripheral nerves.", "The solvent decisively damages peripheral nerves."),
    ("Settlers in England cleared forests for farming.", "Settlers in America cleared forests for farming."),
    ("Microcredit raised savings among rural households.", "Microcredit raised savings among urban households."),
    ("The compound reduced tumour growth in mice.", "The compound reduced tumour growth in humans."),
    ("Daily walking lowered blood pressure in children.", "Daily walking lowered blood pressure in adults."),
])
def test_nearby_reversals_stay_refused(quote, claim):
    assert conflict(claim, quote)


@pytest.mark.parametrize("passage", [
    "The limiter reduces latency and improves the reliability of the gateway.",
    "The limiter improves reliability and reduces latency.",
])
def test_a_loss_in_a_neighbouring_clause_does_not_doubt_the_quality(passage):
    assert entailment.unsupported_addition("The limiter keeps the gateway reliable [1].", passage) == ""


@pytest.mark.parametrize("passage", [
    "The limiter does not reduce latency and improve the reliability of the gateway.",
    "The limiter reduces latency and reliability of the gateway.",
    "The limiter improves throughput and reduces the reliability of the gateway.",
])
def test_a_loss_that_reaches_the_quality_still_doubts_it(passage):
    assert entailment.unsupported_addition("The limiter keeps the gateway reliable [1].", passage) == "reliable"


def test_mathematical_letters_do_not_make_a_passage_foreign():
    passage = "Let " + " ".join(["\U0001d465\U0001d466\U0001d467"] * 8) + " be the inputs."
    assert entailment.unsupported_addition("The inputs must be positive.", passage) == "must"
