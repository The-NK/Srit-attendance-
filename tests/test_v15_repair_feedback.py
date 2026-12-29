"""A repair rejected by validation is retried with the rejection reason, not repeated blindly."""

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import patch

from portal.pdf_engine import checkpoints, independent_review
from tests.test_v15_citation_placement import D, SELF, SOURCED, _reviewer, reef_plan


def test_a_valid_block_repair_is_kept_when_another_block_is_invalid():
    calls = []
    moved = (
        "Coral bleaching followed temperatures above the summer maximum [1, 2]. "
        + SELF.replace(" [2]", "")
    )
    plan = reef_plan()
    plan["body"][0][2].append(("table", [["Stage", "Weeks"], ["Heat", "3"]], [], "Event length"))

    async def call(prompt, payload):
        if "statements" in payload:
            return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
        if prompt == independent_review.REPAIR_PROMPT:
            calls.append(payload)
            table = next(key for key, text in payload["blocks"].items() if isinstance(text, dict))
            if len(calls) == 1:
                paragraph = next(key for key, text in payload["blocks"].items() if isinstance(text, str))
                return {"changes": {
                    paragraph: moved,
                    table: {"rows": [["Only one column"], ["Still one"]]},
                }}
            return {"changes": {table: {"rows": [["Stage", "Weeks"], ["Heat", "4"]]}}}
        answer = _reviewer(payload)
        for sid, section in payload["sections"].items():
            for block, content in section["blocks"].items():
                if isinstance(content, dict) and content.get("rows") == [["Stage", "Weeks"], ["Heat", "3"]]:
                    answer["reviews"][sid]["verdict"] = "fail"
                    answer["reviews"][sid]["findings"].append(dict(
                        block=block, severity="major", category="incorrect fact",
                        message="The table gives the wrong event length.",
                        evidence="Heat | 3",
                    ))
                    answer["reviews"][sid]["claims"].append(dict(
                        block=block, claim="Heat | 3", basis="foundational",
                    ))
        return answer

    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("test-partial-repair", {"topic": "reefs"}):
                repaired, result = asyncio.run(independent_review.enforce(plan, D, call))
    assert result["status"] == "passed"
    assert moved in repaired["body"][0][2][1][1]
    assert repaired["body"][0][2][-1][1] == [["Stage", "Weeks"], ["Heat", "4"]]
    assert len(calls) == 2


def test_second_repair_receives_the_first_rejection_reason():
    payloads = []

    async def call(prompt, payload):
        if "statements" in payload:
            return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
        if prompt == independent_review.REPAIR_PROMPT:
            payloads.append(payload)
            block = payload["findings"][0]["block"]
            if len(payloads) == 1:
                return {"changes": {block: SOURCED + " Reef resilience is examined further in source [7]."}}
            return {"changes": {block: (
                "Coral bleaching followed temperatures above the summer maximum [1, 2]. "
                + SELF.replace(" [2]", "")
            )}}
        return _reviewer(payload)

    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("test-repair-feedback", {"topic": "reefs"}):
                plan, result = asyncio.run(independent_review.enforce(reef_plan(), D, call))
    assert result["status"] == "passed"
    assert "previousRepairRejected" not in payloads[0]
    assert payloads[1]["previousRepairRejected"] == result["history"][0]["repairError"]
    assert payloads[1]["previousRepairRejected"]
