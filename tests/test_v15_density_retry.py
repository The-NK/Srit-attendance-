"""Density repair states each page's word target and corrects a rejected expansion once."""

import asyncio
from unittest.mock import AsyncMock, patch

from portal.pdf_engine.planner import repair_density_async

ORIGINAL = (
    "The pilot measures runoff from a 50 m2 roof surface [1]. The method records each storm event "
    "with a calibrated tipping bucket and compares the collected volume with the gauge record."
)
ADDITION = (
    " Each record notes the antecedent dry period, the first-flush diversion state and any overflow "
    "observed at the tank inlet, so that losses can be attributed to a specific stage of collection."
)


def plan():
    return {"title": "Rooftop rainwater harvesting", "body": [("Method", "", [("p", ORIGINAL)])]}


def reply(text):
    return {"pages": [{"page": 2, "paragraphs": [text]}]}


def test_overlong_expansion_is_corrected_with_its_word_target():
    draft = plan()
    calls = AsyncMock(side_effect=[reply(ORIGINAL + ADDITION * 3), reply(ORIGINAL + ADDITION)])
    with patch("portal.pdf_engine.planner.provider_call", new=calls):
        assert asyncio.run(repair_density_async("caseStudy", draft, [2], 9))
    assert calls.await_count == 2
    first, second = (call.args[1]["pages"][0] for call in calls.await_args_list)
    words = len(ORIGINAL.split())
    assert first["targetWords"] == f"{int(words * 1.25)}-{int(words * 1.45)}"
    assert "previousAttemptRejected" not in first
    assert second["previousAttemptRejected"].startswith(f"The expansion had {len((ORIGINAL + ADDITION * 3).split())} words")
    assert draft["body"][0][2][0][1].endswith("specific stage of collection.")


def test_page_is_left_unchanged_when_the_correction_also_fails():
    draft = plan()
    calls = AsyncMock(return_value=reply(ORIGINAL + ADDITION * 3))
    with patch("portal.pdf_engine.planner.provider_call", new=calls):
        assert not asyncio.run(repair_density_async("caseStudy", draft, [2], 9))
    assert calls.await_count == 2
    assert draft == plan()


def test_accepted_first_expansion_makes_one_call():
    draft = plan()
    calls = AsyncMock(return_value=reply(ORIGINAL + ADDITION))
    with patch("portal.pdf_engine.planner.provider_call", new=calls):
        assert asyncio.run(repair_density_async("caseStudy", draft, [2], 9))
    assert calls.await_count == 1
