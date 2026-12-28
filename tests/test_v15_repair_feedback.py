"""A repair rejected by validation is retried with the rejection reason, not repeated blindly."""

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import patch

from portal.pdf_engine import checkpoints, independent_review
from tests.test_v15_citation_placement import D, SELF, SOURCED, _reviewer, reef_plan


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
            return {"changes": {block: SOURCED.replace("[1]", "[1, 2]") + " " + SELF.replace(" [2]", "")}}
        return _reviewer(payload)

    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("test-repair-feedback", {"topic": "reefs"}):
                plan, result = asyncio.run(independent_review.enforce(reef_plan(), D, call))
    assert result["status"] == "passed"
    assert "previousRepairRejected" not in payloads[0]
    assert payloads[1]["previousRepairRejected"] == result["history"][0]["repairError"]
    assert payloads[1]["previousRepairRejected"]
