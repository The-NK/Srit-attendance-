"""LaTeX fractions keep compound numerators and denominators grouped, and old saved plans are rebuilt."""

from portal.pdf_engine.planner import TEXT_VERSION, clean_soft, saved_text_issue
from portal.pdf_engine.quality_gate import normalize_math_and_prose


def test_compound_denominator_is_grouped():
    out = normalize_math_and_prose(r"H(j\omega) = \frac{1}{1 + j\omega RC}", equation=True)
    assert out == "H(jω) = (1/(1 + jω RC))"


def test_planner_cleaning_groups_compound_parts():
    assert clean_soft(r"v = \frac{d_2 - d_1}{t}", "", is_equation=True) == "v = ((d2 - d1)/t)"


def test_simple_fraction_is_unchanged():
    assert normalize_math_and_prose(r"a = \frac{v^2}{r}", equation=True) == "a = (v^2/r)"


def test_saved_plan_from_an_earlier_text_version_is_rebuilt():
    assert saved_text_issue({"body": []})
    assert saved_text_issue({"textVersion": TEXT_VERSION - 1})
    assert saved_text_issue({"textVersion": TEXT_VERSION}) == ""
