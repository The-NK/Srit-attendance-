from portal.pdf_engine import analysis_chain


def tank_spec(assumptions):
    return {
        "type": "chain",
        "assumptions": assumptions,
        "inputs": {
            "V": {"value": 12.5, "unit": "m^3", "meaning": "tank volume"},
            "q": {"value": 0.25, "unit": "m^3/s", "meaning": "inflow rate"},
        },
        "steps": [{"symbol": "t", "label": "filling time", "expression": "V / q", "unit": "s"}],
    }


def test_assumption_sentence_that_only_lists_input_values_is_not_repeated():
    result = analysis_chain.solve(tank_spec("Tank volume is 12.5 m³ and the inflow rate is 0.25 m³/s."))
    assert result["paragraphs"][0] == (
        "Illustrative assumptions only. Inputs: tank volume V = 12.5 m³; inflow rate q = 0.25 m³/s."
    )


def test_real_assumptions_are_kept_beside_a_dropped_value_list():
    result = analysis_chain.solve(tank_spec(
        "Tank volume is 12.5 m³ and the inflow rate is 0.25 m³/s. Outflow is neglected during filling."
    ))
    assert result["paragraphs"][0].startswith(
        "Illustrative assumptions only. Outflow is neglected during filling. Inputs:"
    )


def test_assumption_sentences_with_values_and_modelling_conditions_are_kept():
    text = "Steady inflow of 0.25 m³/s into a 12.5 m³ tank."
    result = analysis_chain.solve(tank_spec(text))
    assert result["paragraphs"][0].startswith(f"Illustrative assumptions only. {text.rstrip('.')}. Inputs:")


def test_values_that_are_not_inputs_keep_the_sentence():
    text = "Tank volume is 12.5 m³ and the inlet pipe is 0.05 m wide."
    result = analysis_chain.solve(tank_spec(text))
    assert text.rstrip(".") in result["paragraphs"][0]
