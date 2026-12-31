"""Every renderer length failure is repairable both before and after the independent review."""

import inspect

import pytest

from portal import routes_assignments as routes


@pytest.mark.parametrize("message", [
    "Content on page 7 is too long. Shorten it and regenerate.",
    "Table overflow on page 4.",
    "Shorten the opening summary to fit below the course table.",
])
def test_length_failures_are_repairable(message):
    assert routes._length_repairable(message)


@pytest.mark.parametrize("message", [
    "Start the report with text.",
    "Unsupported quantity 40 m. No verified evidence supports this figure.",
])
def test_other_failures_are_not_length_repairs(message):
    assert not routes._length_repairable(message)


def test_render_loops_share_one_classification():
    source = inspect.getsource(routes._render_impl)
    assert source.count("_length_repairable(") == 2
    assert '"too long"' not in source
