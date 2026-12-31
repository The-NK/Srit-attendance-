import copy
import io

import pytest
from reportlab.pdfgen.canvas import Canvas

from portal.pdf_engine import analysis_chain, evidence, provenance, quality_gate
from portal.pdf_engine.display_consistency import normalize_generated_display
from tests.test_v15_live_regressions import POWER


def table_plan(result):
    table = copy.deepcopy(result["table"])
    return {
        "abstract": [],
        "body": [("Analysis", "", [("table", table["rows"], None, table["title"])])],
        "refs": [],
    }


def test_equivalent_display_notation_preserves_verified_table():
    result = analysis_chain.solve(POWER)
    plan = table_plan(result)
    normalize_generated_display(plan, "")
    assert "V³" in str(plan["body"][0][2][0][1])
    analysis_chain.validate_plan_tables(plan, result)

    altered = copy.deepcopy(plan)
    rows = altered["body"][0][2][0][1]
    rows[-1][1] = rows[-1][1].replace("V³", "V²")
    with pytest.raises(ValueError, match="altered"):
        analysis_chain.validate_plan_tables(altered, result)

    altered = copy.deepcopy(plan)
    altered["body"][0][2][0][1][-1][2] = "1 W"
    with pytest.raises(ValueError, match="altered"):
        analysis_chain.validate_plan_tables(altered, result)


def test_indexed_variables_are_distinct_from_physical_units():
    spec = {
        "type": "chain",
        "assumptions": "Compare the larger memory size m2 with the original size.",
        "inputs": {
            "m1": {"value": 100, "unit": "1", "meaning": "original size"},
            "m2": {"value": 200, "unit": "1", "meaning": "larger size"},
        },
        "steps": [
            {"symbol": "ratio", "label": "Memory ratio", "expression": "m2 / m1", "unit": "1"},
        ],
        "checks": [{"label": "Equivalent memory size", "left": "ratio * m1", "right": "m2"}],
    }
    original = copy.deepcopy(spec)
    result = analysis_chain.solve(spec)
    assert spec == original
    assert result["steps"][0]["value"] == 2
    assert result["steps"][0]["expression"] == "mIndex2 / m1"
    assert "m₂" in result["assumptions"]
    shown = " ".join(result["paragraphs"] + result["checks"] + [c for r in result["table"]["rows"] for c in r])
    assert "Index" not in shown and "m₂ = 200" in shown and "ratio = m₂ / m₁" in shown
    plan = {"abstract": [], "body": [("Analysis", "", [("p", p) for p in result["paragraphs"]])], "refs": []}
    token = evidence.active.set({"analysisSpec": spec})
    try:
        provenance.verify_claims(plan, "", "")
        plan["body"][0][2].append(("p", "The device occupies 987 m^2."))
        with pytest.raises(provenance.UnsupportedQuantity):
            provenance.verify_claims(plan, "", "")
    finally:
        evidence.active.reset(token)


@pytest.mark.parametrize("unit", ["people", "ops", "nodes"])
def test_count_units_are_dimensionless_and_keep_their_labels(unit):
    spec = {
        "type": "chain",
        "assumptions": "Illustrative counts.",
        "inputs": {"n": {"value": 40, "unit": unit, "meaning": "initial count"}},
        "steps": [{"symbol": "half", "label": "Half count", "expression": "n / 2", "unit": unit}],
    }
    result = analysis_chain.solve(spec)
    assert result["steps"][0]["value"] == 20
    assert result["table"]["rows"][1][2] == f"20 {unit}"

    spec["steps"][0]["unit"] = "m"
    with pytest.raises(ValueError, match="Incompatible units"):
        analysis_chain.solve(spec)


def test_unknown_analysis_unit_is_a_repairable_validation_error():
    spec = copy.deepcopy(POWER)
    spec["inputs"]["v"]["unit"] = "unknownmeasurement"
    with pytest.raises(ValueError, match="Unknown analysis unit"):
        analysis_chain.solve(spec)


@pytest.mark.parametrize("terminal", [".", ""])
def test_planned_caption_boundary_excludes_following_paragraph(terminal):
    from portal.pdf_engine.report import Report

    caption = "Sequence of analysis for an event coalescing algorithm" + terminal
    output = io.BytesIO()
    report = object.__new__(Report)
    report.c = Canvas(output)
    report.text(150, "Figure 1. " + caption, 10.5, 13.2, font="It", align=1)
    report.text(163.2, "The diagram summarizes the sequence used to examine the algorithm and", 12, 14.8)
    report.c.save()
    pages = quality_gate._page_texts_and_geometry(output.getvalue())
    plan = {"body": [("Chapter", "", [("fig", "flow", caption, [])])]}
    errors = []
    quality_gate._audit_captions(pages, errors, plan=plan)
    if terminal:
        assert errors == []
    else:
        assert len(errors) == 1
        assert "full stop" in errors[0]
