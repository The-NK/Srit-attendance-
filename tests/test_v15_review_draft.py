"""A passed review supersedes its saved draft, and a resumed draft is aligned with the analysis."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from portal.pdf_engine import analysis_chain, checkpoints, independent_review
from tests.test_v15_unit_rows import BEAM


def draft_plan():
    return {
        "title": "Beam",
        "units": [["F", "kN", "Applied force"], ["sigma", "dimensionless", "Flexural stress"]],
        "academicPlan": {"analysis": analysis_chain.solve(BEAM)},
    }


class ReviewDraftTests(unittest.TestCase):
    def test_draft_is_aligned_and_cleared_after_a_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("portal.db.get_db_path", return_value=str(Path(tmp) / "fixture.db")):
                with checkpoints.scope("test-review-draft", {"topic": "beam"}):
                    job = checkpoints.current.get()
                    job.put(independent_review.PENDING_REVIEW, dict(plan=draft_plan(), findings=[], history=[]))
                    fresh = {"title": "Fresh"}
                    resumed = independent_review.review_input(fresh, job)
                    self.assertEqual(resumed["units"], [["F", "N", "Applied force"], ["σ", "Pa", "Flexural stress"]])

                    independent_review.record_passed(job, "hash")
                    self.assertIsNone(job.get(independent_review.PENDING_REVIEW))
                    self.assertEqual(job.get("independent-review-passed-v15"), {"contentHash": "hash"})
                    self.assertIs(independent_review.review_input(fresh, job), fresh)

    def test_without_a_job_the_plan_is_reviewed_as_given(self):
        plan = {"title": "Plan"}
        self.assertIs(independent_review.review_input(plan, None), plan)
        independent_review.record_passed(None, "hash")


if __name__ == "__main__":
    unittest.main()
