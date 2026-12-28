"""Written prose that restates the server-inserted analysis is removed before assembly."""

from portal.pdf_engine import planner, semantic_v9

ANALYSIS = {
    "paragraphs": [
        "Illustrative assumptions only. A school roof drains to one tank. " + "INPUTS",
        "HARVEST NET",
    ],
}
INPUTS = ("Inputs: catchment roof area A = 120 m²; annual rainfall depth P = 0.85 m; "
          "runoff coefficient C = 0.8; annual water demand D = 70 m³.")
HARVEST = "Annual harvestable roof volume for the school: V = C × P × A = 0.8 × 0.85 × 120 = 81.6 m³."
NET = "Net annual surplus after school demand: N = V − D = 81.6 − 70 = 11.6 m³ of stored water."
ANALYSIS["paragraphs"] = [
    ANALYSIS["paragraphs"][0].replace("INPUTS", INPUTS),
    HARVEST + " " + NET,
]


def page(paragraphs):
    return {"pageId": 3, "sections": [{"heading": "Worked Example", "paragraphs": paragraphs}]}


def test_copied_analysis_sentences_are_dropped_and_original_prose_kept():
    own = "The surplus shows that the tank can cover a short dry spell when the demand stays fixed [1]."
    copied = INPUTS + " " + HARVEST
    result = planner._drop_analysis_echo(page([own + " " + copied, copied]), ANALYSIS)
    assert result["sections"][0]["paragraphs"] == [own]


def test_paraphrase_with_different_numbers_is_kept():
    other = "A larger 150 m² roof with the same 0.8 coefficient would collect proportionally more water."
    result = planner._drop_analysis_echo(page([other]), ANALYSIS)
    assert result["sections"][0]["paragraphs"] == [other]


def test_assembled_page_no_longer_fails_the_repetition_gate():
    copied = ANALYSIS["paragraphs"][0] + " " + ANALYSIS["paragraphs"][1]
    written = planner._drop_analysis_echo(page([copied]), ANALYSIS)
    body = [["Worked Example", "", [["h", "Worked Example"]]
             + [["p", p] for p in written["sections"][0]["paragraphs"]]
             + [["p", p] for p in ANALYSIS["paragraphs"]]]]
    assert semantic_v9.repetition_issues({"body": body}) == []
    unfiltered = [["Worked Example", "", [["h", "Worked Example"], ["p", copied]]
                   + [["p", p] for p in ANALYSIS["paragraphs"]]]]
    assert semantic_v9.repetition_issues({"body": unfiltered})


def test_reworded_sentence_with_the_full_derivation_is_dropped():
    steps = dict(ANALYSIS, steps=[
        {"symbol": "V", "expression": "C * P * A", "substitution": "0.8 * 0.85 * 120", "value": 81.6},
        {"symbol": "N", "expression": "V - D", "substitution": "81.6 - 70", "value": 11.6},
    ])
    own = "Storage matters most in the dry months, when the school relies on the tank alone [2]."
    reworded = "The harvestable volume is therefore computed as V = C * P * A = 0.8 * 0.85 * 120 = 81.6 m³ [example]."
    mention = "The resulting volume V of 81.6 m³ exceeds the 70 m³ demand."
    result = planner._drop_analysis_echo(page([own + " " + reworded, mention]), steps)
    assert result["sections"][0]["paragraphs"] == [own, mention]


def test_without_analysis_pages_are_unchanged():
    original = page(["Any paragraph at all."])
    assert planner._drop_analysis_echo(original, None) is original
