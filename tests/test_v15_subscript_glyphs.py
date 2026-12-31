"""Unicode subscript and superscript letters written by the model must render with the server fonts."""

import pytest

from portal.pdf_engine import report
from portal.pdf_engine.quality_gate import normalize_math_and_prose

LETTERS = [chr(c) for c in range(0x2090, 0x209D)] + list("ᵢⱼᵣᵤᵥᵦᵧᵨᵩᵪⁱⁿ")


@pytest.mark.parametrize("font", ["Ser", "SerB"])
def test_every_subscript_letter_renders_after_normalization(font):
    for ch in LETTERS:
        text = normalize_math_and_prose(f"The headway h{ch} and the residual R{ch}{ch} are compared.")
        report.require_glyphs(text, font)


def test_word_subscript_reads_as_plain_letters():
    assert "Gtotal" in normalize_math_and_prose("The effective green time Gₜₒₜₐₗ is distributed between phases.")
