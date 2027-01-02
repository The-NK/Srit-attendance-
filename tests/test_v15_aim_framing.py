"""What one paper sets out to achieve is not established practice (found by the live9d full-path replay)."""

import pytest

from tests.test_v15_direct_support import judged

CLAIM = "Engineers widely use an adaptive sliding data collection window to raise fault tolerance [3]."


@pytest.mark.parametrize("passage", [
    "The goal of the work is to increase the fault tolerance of a microservice by dynamically adjusting the "
    "sliding data collection window size.",
    "The aim of this paper is to raise fault tolerance with an adaptive sliding data collection window.",
    "This study aims to raise fault tolerance with an adaptive sliding data collection window.",
    "We aim to raise fault tolerance with an adaptive sliding data collection window.",
    "The main objective of the research was to raise fault tolerance with an adaptive sliding data collection window.",
])
def test_stated_aim_is_not_established_practice(passage):
    row = judged(CLAIM.replace("[3]", "[1]"), passage)
    assert not row["ok"] and "established practice" in row["reason"]


@pytest.mark.parametrize("claim, passage", [
    ("One study aims to raise fault tolerance with an adaptive sliding data collection window [1].",
     "The goal of the work is to raise fault tolerance with an adaptive sliding data collection window."),
    ("Engineers widely use an adaptive sliding data collection window [1].",
     "The aim of this paper is to survey the adaptive sliding data collection window, which is widely used."),
    ("Engineers use an adaptive sliding data collection window to raise fault tolerance [1].",
     "The goal of an adaptive sliding data collection window is to raise fault tolerance."),
])
def test_faithful_or_supported_aim_claims_pass(claim, passage):
    assert judged(claim, passage)["ok"]
