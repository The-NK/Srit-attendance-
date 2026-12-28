"""Identity steps print once, and percentage steps computed as x * 100 print with a percent sign."""

from portal.pdf_engine import analysis_chain
from portal.pdf_engine.quality_gate import check_inline_arithmetic


def chain(steps):
    return analysis_chain.solve({
        "type": "chain",
        "assumptions": "Constant demand.",
        "inputs": {
            "use": {"value": 0.4, "unit": "m^3/day", "meaning": "daily use"},
            "days": {"value": 45, "unit": "day", "meaning": "days without supply"},
            "cap": {"value": 25, "unit": "m^3", "meaning": "tank capacity"},
        },
        "steps": steps,
    })


def test_identity_step_does_not_repeat_its_value():
    out = chain([
        {"symbol": "need", "label": "volume needed", "expression": "use * days", "unit": "m^3"},
        {"symbol": "store", "label": "required storage", "expression": "need", "unit": "m^3"},
        {"symbol": "storeL", "label": "required storage in litres", "expression": "need", "unit": "L"},
    ])
    text = " ".join(out["paragraphs"])
    assert "Required storage: store = need = 18 m³." in text
    assert "Required storage in litres: storeL = need = 18000 L." in text
    assert "= 18 = 18" not in text
    assert check_inline_arithmetic(text) == []


def test_percentage_step_prints_a_percent_sign():
    out = chain([
        {"symbol": "need", "label": "volume needed", "expression": "use * days", "unit": "m^3"},
        {"symbol": "share", "label": "tank share of need in percent", "expression": "cap / need * 100", "unit": "1"},
    ])
    text = " ".join(out["paragraphs"])
    assert "share = cap / need × 100 = 25 / 18 × 100 = 138.89%." in text
    assert out["table"]["rows"][2][2] == "138.89%"
    assert check_inline_arithmetic(text) == []


def test_dimensionless_ratio_without_percent_wording_is_unchanged():
    out = chain([
        {"symbol": "need", "label": "volume needed", "expression": "use * days", "unit": "m^3"},
        {"symbol": "ratio", "label": "capacity ratio", "expression": "cap / need * 100", "unit": "1"},
    ])
    assert out["table"]["rows"][2][2] == "138.89"
