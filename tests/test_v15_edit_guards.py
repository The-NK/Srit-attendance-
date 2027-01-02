"""Dropped hedges, flipped negations and exchanged items in close restatements."""

import json
from pathlib import Path

import pytest

from portal.pdf_engine import claim_guards as cg, edit_guards as eg, guard_repair
from tests.test_v15_grounded_repair import job  # noqa: F401
from tests.test_v15_guard_repair import MORE, engine, recover, swap, text_of  # noqa: F401
from tests.test_v15_preflight_mutations import judge, report, source

DEV = json.loads((Path(__file__).parent / "fixtures" / "edit_dev.json").read_text("utf8"))


def conflict(claim, quote):
    return cg.conflict(claim, quote, {"passage": quote})


def test_development_edits_are_refused_with_a_repairable_reason():
    rows = [(q, c) for label, q, c in DEV if label == "conflict"]
    assert len(rows) >= 100
    assert [c for q, c in rows if not guard_repair.guarded(eg.conflict(c, q))] == []
    assert [c for q, c in rows if not guard_repair.guarded(conflict(c, q))] == []


def test_development_restatements_pass():
    rows = [(q, c) for label, q, c in DEV if label == "faithful"]
    assert len(rows) >= 150
    assert [(c, conflict(c, q)) for q, c in rows if conflict(c, q)] == []


def test_a_plain_statement_elsewhere_in_the_passage_supports_the_claim():
    quote = "Preliminary data suggest that the antibody may slow cognitive decline in older adults."
    claim = "The antibody slows cognitive decline in older adults."
    assert conflict(claim, quote)
    passage = f"{quote} A later trial confirmed that the antibody slows cognitive decline in older adults."
    assert not cg.conflict(claim, quote, {"passage": passage})


REPAIRS = {
    "negation": ("The consensus protocol tolerates the failure of a minority of replicas.",
                 "The consensus protocol tolerates failure of a minority of replicas [1].",
                 "The consensus protocol does not tolerate the failure of a minority of replicas [1].",
                 "reverses the negation"),
    "hedge": ("Preliminary data suggest that the antibody may slow cognitive decline in older adults.",
              "The antibody may slow cognitive decline in older adults [1].",
              "The antibody slows cognitive decline in older adults [1].", "states as a certainty"),
    "polarity": ("The subsidy raised household consumption and lowered household savings.",
                 "The subsidy lowered household savings and raised household consumption [1].",
                 "The subsidy lowered household consumption and raised household savings [1].",
                 "opposite direction"),
    "population": ("Iron supplementation improved attention in women and sleep quality in men.",
                   "Iron supplementation improved sleep quality in men and attention in women [1].",
                   "Iron supplementation improved attention in men and sleep quality in women [1].",
                   "changes the group studied"),
    "year": ("The dam opened in 1998 and the canal opened in 2007.",
             "The canal opened in 2007 and the dam opened in 1998 [1].",
             "The dam opened in 2007 and the canal opened in 1998 [1].", "gives the year 2007"),
    "month": ("Planting begins in March, and the harvest is finished by October.",
              "The harvest is finished by October, and planting begins in March [1].",
              "Planting begins in October, and the harvest is finished by March [1].",
              "conflicts with the source on date"),
    "uncertainty": ("Gut bacteria influence digestion and may influence mood regulation.",
                    "Gut bacteria may influence mood regulation and influence digestion [1].",
                    "Gut bacteria may influence digestion and influence mood regulation [1].",
                    "states as a certainty"),
}


@pytest.mark.parametrize("name", REPAIRS)
def test_each_refusal_is_repaired_in_the_loop(name):
    passage, good, bad, why = REPAIRS[name]
    assert why in eg.conflict(bad, passage)
    verdict, _ = judge(bad, passage)
    assert not verdict["ok"] and guard_repair.guarded(verdict["reason"]), verdict
    out, result = recover(report(f"{MORE} {bad}", ledger=[source(1, passage)]), fix=swap(bad, good))
    assert good in text_of(out) and bad not in text_of(out)
    assert result["history"][0]["findings"][0]["category"] == "unsupported claim"
