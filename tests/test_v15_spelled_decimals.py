"""Spelled-out decimals are written as digits so prose numbers can be checked against the analysis."""

from portal.pdf_engine.planner import clean


def test_spelled_decimal_with_digit_sequence_becomes_digits():
    text = clean("The pump moves three point seven five litres per second through the main.")
    assert "3.75 litres per second" in text


def test_compound_whole_part_is_parsed():
    text = clean("The beam deflects by twenty-one point zero four millimetres under load.")
    assert "21.04 millimetres" in text
    text = clean("The orchard yields one hundred twelve point five kilograms per row.")
    assert "112.5 kilograms" in text


def test_multiple_decimals_in_one_sentence_are_converted():
    text = clean("Readings of six point nine two and four point eight three volts were compared.")
    assert "6.92 and 4.83 volts" in text


def test_narrative_uses_of_point_are_unchanged():
    for sentence in (
        "At one point two teams merged their archives.",
        "The key point is that both methods agree.",
        "Each of the three points was mapped twice.",
    ):
        text = clean(sentence)
        assert not any(c.isdigit() for c in text), text
