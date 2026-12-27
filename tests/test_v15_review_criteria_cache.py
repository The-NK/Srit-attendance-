"""Saved section reviews are reused only while the review criteria are unchanged."""

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import patch

from portal.pdf_engine import checkpoints, independent_review
from tests.test_v15_academic import D, passing_review, report_plan


def _review_twice(prompt_change):
    plan = report_plan()
    requested = []

    async def call(prompt, payload):
        requested.append(sorted(payload["sections"]))
        return passing_review(payload)

    with tempfile.TemporaryDirectory() as tmp:
        with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
            with checkpoints.scope("criteria-review", {"topic": "printing"}):
                first = asyncio.run(independent_review.review_sections(plan, D, call))
                with patch.object(
                    independent_review, "REVIEW_PROMPT", independent_review.REVIEW_PROMPT + prompt_change,
                ):
                    second = asyncio.run(independent_review.review_sections(plan, D, call))
    return first, second, requested


def test_unchanged_criteria_reuse_saved_reviews():
    first, second, requested = _review_twice("")
    assert len(requested) == 1
    assert second.keys() == first.keys()


def test_changed_criteria_review_every_section_again():
    first, second, requested = _review_twice("\nAlso flag conclusions that exceed the computed analysis.")
    assert len(requested) == 2
    assert requested[1] == requested[0] == sorted(first)
    assert second.keys() == first.keys()


def test_cache_key_depends_on_criteria_and_content():
    base = independent_review.review_cache_key("review", sid="s1.0", inventory={"a": 1})
    assert base == independent_review.review_cache_key("review", sid="s1.0", inventory={"a": 1})
    assert base != independent_review.review_cache_key("review", sid="s1.0", inventory={"a": 2})
    with patch.object(independent_review, "REVIEW_PROMPT", "different criteria"):
        assert base != independent_review.review_cache_key("review", sid="s1.0", inventory={"a": 1})


def test_prompt_requires_regime_and_error_type_correctness():
    prompt = " ".join(independent_review.REVIEW_PROMPT.split())
    assert "input sizes and conditions" in prompt
    assert "false positive or a false negative" in prompt
    assert "may claim only what the" in prompt
