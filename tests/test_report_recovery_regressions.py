import asyncio
import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from portal import ai_provider
from portal.pdf_engine import planner, research
from portal.pdf_engine.formula_recovery import checked_formula


def test_formula_constants_preserve_dimensions():
    spec = {
        "expression": "0.5 * rho * A * v^3 * Cp",
        "variables": {
            "rho": {"value": 1025, "unit": "kg/m^3"},
            "A": {"value": 0.2, "unit": "m^2"},
            "v": {"value": 1.5, "unit": "m/s"},
            "Cp": {"value": 0.35, "unit": "1"},
        },
        "output": "P",
        "unit": "W",
        "assumption": "Assume uniform steady flow through the rotor area.",
    }
    _, text = checked_formula(spec)
    assert "121.078 W" in text
    with pytest.raises(ValueError):
        checked_formula(dict(spec, unit="N"))
    with pytest.raises(ValueError):
        checked_formula(dict(spec, expression="rho.__class__ * A * v * Cp"))


@pytest.mark.parametrize(
    "code,label,expected",
    [
        ("x = 2\nprint(x)", "SQL · Power Estimate", "Python · Power Estimate"),
        ("SELECT name FROM users;", "Python · User Query", "SQL · User Query"),
        ("SELECT name FROM users;", "SQL · User Query", "SQL · User Query"),
        ("x = 2\nprint(x)", "Illustrative calculation", "Illustrative calculation"),
    ],
)
def test_code_label_matches_snippet_language(code, label, expected):
    assert planner._clean_code_snippet(code, label)[2] == expected


def test_internal_prompt_names_are_removed_from_prose():
    assert planner._proofread_prose("Assume a uniform load, as specified in serverExample.") == "Assume a uniform load."
    assert "serverExample" not in planner._proofread_prose("The serverExample uses axial tension.")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ('{"pages":[{{"heading":"Introduction"}]}', {"pages": [{"heading": "Introduction"}]}),
        ('{"table":{"title":"Checks",\n-rows: [["A","B"]]}}', {"table": {"title": "Checks", "rows": [["A", "B"]]}}),
    ],
)
def test_recover_complete_json_with_stray_syntax(raw, expected):
    assert ai_provider._parse_llm_json_lenient(raw) == expected


def test_json_repair_preserves_strings_and_rejects_truncation():
    value = {"text": 'Literal [{{"heading":"x"}} and , -rows: text'}
    raw = json.dumps(value)[:-1] + ",}"
    assert ai_provider._parse_llm_json_lenient(raw) == value
    with pytest.raises(json.JSONDecodeError):
        ai_provider._parse_llm_json_lenient('{"pages":[{{"heading":"Introduction"}')


def test_broader_search_keeps_relevant_sources_and_rejects_unrelated_ones():
    abstract = "Bloom filters represent a set compactly and can report false positives when testing membership. This property makes them useful for reducing unnecessary lookups."
    rows = [
        ("Compressed Bloom filters", "10.1109/tnet.2002.803864", abstract),
        ("Compressed Bloom filters", "10.1109/tnet.2002.803864", abstract),
        ("Unrelated study of marine ecosystems", "10.1000/unrelated", abstract),
        ("Retracted: Bloom filters", "10.1000/retracted", abstract),
    ]
    with patch.object(research, "_openalex", AsyncMock(return_value=rows)):
        with patch.object(httpx.AsyncClient, "get", AsyncMock(side_effect=httpx.ConnectError("offline"))):
            found = asyncio.run(research.broader_scholarly_sources("Bloom Filters for Detecting Duplicate Web Crawler URLs"))
    assert [row[0] for row in found] == ["Compressed Bloom filters"]


def test_discovery_uses_broader_search_only_when_needed():
    papers = [
        (f"Research on Bloom filters, part {i}", f"https://doi.org/10.1000/paper{i}", "A retrieved abstract describing the requested subject.")
        for i in range(1, 4)
    ]
    broader = AsyncMock(return_value=papers)
    with patch.object(planner, "_cached_call", AsyncMock(return_value=[])), \
         patch.object(planner, "scholarly_sources", AsyncMock(return_value=[])), \
         patch.object(research, "broader_scholarly_sources", broader):
        found, facts, _ = asyncio.run(planner.discover_sources("Bloom filters for web crawlers", kind="caseStudy"))
    assert len(found) == 3
    assert all(f"Source [{i}]" in facts for i in range(1, 4))
    broader.assert_awaited_once()

    broader.reset_mock()
    with patch.object(planner, "_cached_call", AsyncMock(return_value=[])), \
         patch.object(planner, "scholarly_sources", AsyncMock(return_value=papers)), \
         patch.object(research, "broader_scholarly_sources", broader):
        found, _, _ = asyncio.run(planner.discover_sources("Bloom filters for web crawlers", kind="mini"))
    assert len(found) == 3
    broader.assert_not_awaited()

def test_overflow_repair_keeps_valid_paragraphs_and_preserves_evidence(monkeypatch):
    first = "The rotor converts the kinetic energy of moving water into mechanical shaft power [1]."
    second = "The illustrative axial load is 120 kN and the member area is 1500 mm2."
    plan = {"body": [("Analysis", "", [("p", first), ("p", second)])]}
    reply = AsyncMock(return_value={"paragraphs": [
        "The rotor converts water energy into shaft power [1].",
        "The axial load is 100 kN.",
    ]})
    monkeypatch.setattr(planner, "_cached_call", reply)
    assert asyncio.run(planner.repair_length_async("mini", plan, "Content on page 8 is too long. Shorten it and regenerate."))
    assert plan["body"][0][2][0][1] == "The rotor converts water energy into shaft power [1]."
    assert plan["body"][0][2][1][1] == second
