# Enables `python -m unittest discover -v` from the repository root.
import sys
import unittest

from . import egress_guard
from .legacy_pipeline import pipeline_for

egress_guard.install()

_original_run = unittest.TestCase.run


def _run_with_pipeline(self, result=None):
    with pipeline_for(type(self).__module__):
        outcome = _original_run(self, result)
    if "pytest" not in sys.modules and result is not None:  # pytest reports these in conftest.
        attempts = egress_guard.drain()
        if attempts:
            try:
                raise AssertionError("Blocked outbound network access: " + ", ".join(sorted(set(attempts))))
            except AssertionError:
                result.addFailure(self, sys.exc_info())
    return outcome


unittest.TestCase.run = _run_with_pipeline
