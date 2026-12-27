import asyncio
from unittest.mock import AsyncMock

import pytest

from portal.pdf_engine import checkpoints, planner
from portal.pdf_engine.formula_recovery import (
    checked_formula,
    resolve_formula,
    RequiredFormulaError,
)
from tests.test_subject_review import SPEC
from tests.test_pdf_contracts import _mock_ai_provider

TOPIC = "Design and Analysis of a Steel Truss Bridge"


def test_unicode_and_conversion():
    spec, example = checked_formula(
        dict(SPEC, expression="F = m × a", unit="kg · m / s²")
    )
    assert spec["expression"] == "m * a"
    assert "8 kg*m/s^2" in example
    assert "8000 mN" in checked_formula(dict(SPEC, unit="mN"))[1]


def test_bridge_no_user_inputs():
    call = AsyncMock()
    spec, example = asyncio.run(
        resolve_formula(dict(SPEC, unit="Hz"), TOPIC, "", True, call)
    )
    call.assert_not_awaited()
    assert spec["expression"] == "F / A"
    assert "80 MPa" in example and "120 kN" in example and "1500 mm^2" in example


@pytest.mark.parametrize(
    "bad",
    [
        dict(SPEC, unit="Hz"),
        dict(SPEC, expression="m * (a"),
        dict(SPEC, unit="NotAUnit"),
        dict(
            SPEC,
            expression="m / a",
            variables={"m": dict(value=1, unit="m"), "a": dict(value=0, unit="s")},
        ),
    ],
)
def test_repair_only_formula(bad):
    call = AsyncMock(return_value={"workedFormula": SPEC})
    result, example = asyncio.run(
        resolve_formula(bad, "Cart mechanics", "", True, call)
    )
    assert result == SPEC and "8 N" in example
    call.assert_awaited_once()
    assert set(call.await_args.args[1]) == {
        "subject",
        "notes",
        "proposal",
        "issue",
        "attempt",
    }


def test_invalid_formula_optional_only():
    call = AsyncMock(return_value={})
    assert asyncio.run(
        resolve_formula({"expression": "bad"}, "Literature", "", False, call)
    ) == (None, "")
    with pytest.raises(RequiredFormulaError):
        asyncio.run(resolve_formula({}, "Mechanics", "", True, call))
    assert call.await_count == 3


def test_same_job_retries_with_fresh_formula(tmp_path, monkeypatch):
    monkeypatch.setenv("PORTAL_DB_PATH", str(tmp_path / "portal.db"))
    d = dict(
        input="Physics of uniform travel",
        modeInput="topic",
        pages=9,
        kind="caseStudy",
        notes="",
    )
    calls = []

    async def provider(prompt, payload, search=False):
        if "proposal" in payload:
            calls.append("repair")
            return {}
        if search:
            calls.append("search")
        if not search and "finalTitle" in payload:
            raise RuntimeError("stop after verified outline")
        result = await _mock_ai_provider(prompt, payload, search)
        if not search and "abstract" in result:
            calls.append("outline")
            result["workedFormula"] = (
                dict(SPEC, unit="Hz") if calls.count("outline") == 1 else SPEC
            )
        return result

    monkeypatch.setattr(planner, "provider_call", provider)
    for error in (RequiredFormulaError, RuntimeError, RuntimeError):
        with checkpoints.scope("same-id", d), pytest.raises(error):
            asyncio.run(planner.automatic_async(d))
    assert calls.count("outline") == 2
    assert calls.count("repair") == 2
    assert calls.count("search") == 1
