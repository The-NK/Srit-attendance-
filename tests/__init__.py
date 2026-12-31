# Enables `python -m unittest discover -v` from the repository root.
import unittest

from .legacy_pipeline import pipeline_for

_original_run = unittest.TestCase.run


def _run_with_pipeline(self, result=None):
    with pipeline_for(type(self).__module__):
        return _original_run(self, result)


unittest.TestCase.run = _run_with_pipeline
