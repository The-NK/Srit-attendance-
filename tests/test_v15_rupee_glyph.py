"""The rupee sign, which the bundled fonts lack, renders as Rs. and keeps amounts visible to the number checks."""

import re

import pytest

from portal.pdf_engine import provenance, report
from portal.pdf_engine.quality_gate import normalize_math_and_prose


@pytest.mark.parametrize("font", ["Ser", "SerB", "Sans", "SansB"])
def test_rupee_amounts_render_with_the_server_fonts(font):
    text = normalize_math_and_prose("A bus pass costs ₹750 a month and a fine adds ₹ 120.")
    assert "Rs. 750" in text and "Rs. 120" in text
    assert "Rs.  " not in text
    report.require_glyphs(text, font)


def test_rupee_amounts_remain_checked_numbers():
    text = normalize_math_and_prose("A bus pass costs ₹750 a month.")
    assert "750" in re.findall(provenance.NUMBER, text)
