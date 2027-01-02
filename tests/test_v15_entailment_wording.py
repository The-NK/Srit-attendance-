"""Lexical entailment guards must not refuse wording the passage does state."""

import asyncio

import pytest

from portal.pdf_engine import entailment


def judged(claim, passage):
    sources = {"1": dict(title="Source", url="https://doi.org/10.1234/w1", passage=passage,
                         metadataStatus="verified", evidenceScope="abstract only")}

    async def call(prompt, payload):
        return {"results": [dict(id=c["id"], supported=True, evidence=[1], reason="") for c in payload["claims"]]}

    with entailment.scope({"entailment": entailment.VERSION}):
        asyncio.run(entailment.judge([claim], sources, call))
        return entailment.verdict(claim, sources["1"])


RUSSIAN = ("Полученные результаты представляют практическую ценность для разработчиков информационных "
           "систем и сервисов, которым необходимо поддерживать высокий уровень доступности.")


def test_foreign_script_passage_is_left_to_the_judge():
    claim = "The results help developers who must maintain high service availability [1]."
    assert entailment.unsupported_addition(claim, RUSSIAN) == ""
    assert judged(claim, RUSSIAN)["ok"]
    assert entailment.unsupported_attachment(
        "These turbines improve service availability for developers [1].",
        RUSSIAN + " service availability developers") == ""


@pytest.mark.parametrize("claim,passage", [
    ("The limiter improves service reliability for all users [1].",
     "With the limiter in place, usage becomes more responsive, reliable, and efficient for all users."),
    ("The limiter keeps usage reliable for all users [1].",
     "The limiter raises the reliability of usage for all users."),
    ("The bound tokens must stay inside the trusted boundary [1].",
     "Trusted boundaries keep the tokens inside, and tokens must stay there."),
    ("The bound tokens must stay inside trusted boundaries [1].",
     "A trusted boundary keeps the tokens inside, and tokens must stay there."),
    ("The controller handles execution of queued jobs [1].",
     "The controller is executing queued jobs in arrival order."),
    ("Clients adhere to the published quota each hour [1].",
     "Each client adheres to the published quota every hour."),
])
def test_another_form_of_the_same_word_is_not_an_addition(claim, passage):
    assert entailment.unsupported_addition(claim, passage) == ""


@pytest.mark.parametrize("claim,passage,added", [
    ("The limiter improves service reliability [1].", "The limiter reduces latency.", "reliability"),
    ("The limiter improves service reliability [1].", "The limiter makes usage unreliable.", "reliability"),
    ("The limiter must drop traffic [1].", "The limiter drops traffic.", "must"),
    ("The limiter fully drops traffic [1].", "The bucket is full of traffic.", "fully"),
])
def test_real_additions_stay_refused(claim, passage, added):
    assert entailment.unsupported_addition(claim, passage) == added


API = "Thus, this research makes a positive contribution to enhancing the performance and security of the API services."


@pytest.mark.parametrize("verb", ["contributes", "facilitates", "enhances", "improves", "ensures", "results in"])
def test_a_verb_is_not_taken_for_the_subject(verb):
    claim = f"This approach {verb} to enhancing the performance and security of the API services [1]."
    assert entailment._subject_head(claim) == "approach"
    assert entailment.unsupported_attachment(claim, API) == ""


def test_a_foreign_subject_before_such_a_verb_stays_refused():
    claim = "This turbine contributes to enhancing the performance and security of the API services [1]."
    assert entailment.unsupported_attachment(claim, API) == "turbine"
