import pytest

from scripts import verify_assignment_pdfs as verify


def test_existing_and_selected_verification_commands(tmp_path):
    _, default = verify.parse_args([str(tmp_path)])
    assert default.path == tmp_path
    assert default.cases is None
    assert verify.select_cases(None, None) == ["orders", "policy", "survey", "archive"]

    _, live = verify.parse_args([str(tmp_path), "--live"])
    assert live.live
    assert live.cases[0] == "truss"
    assert set(verify.EXTRA_CASES) <= set(live.cases)
    assert set(verify.LIVE_CHALLENGES + verify.DEFAULT_CASES) <= set(live.cases)
    assert len(live.cases) == len(set(live.cases))

    _, selected = verify.parse_args([
        str(tmp_path), "--case", "truss,motor", "--cases", "humanities", "--case", "truss"
    ])
    assert selected.cases == ["truss", "motor", "humanities"]

    _, everything = verify.parse_args([str(tmp_path), "--cases", "all"])
    assert set(verify.DEFAULT_CASES) <= set(everything.cases)
    assert {
        "truss", "motor", "normalization", "algorithm", "mathematics",
        "experiment", "humanities", "title-only", "detailed-notes",
    } <= set(everything.cases)
    assert verify.EXTRA_CASES["truss"][2] == 17
    assert verify.EXTRA_CASES["title-only"][4:] == ("title", "")
    assert verify.EXTRA_CASES["detailed-notes"][5]


@pytest.mark.parametrize("args", [[], ["out", "--case", "unknown"]])
def test_invalid_verification_arguments(args):
    with pytest.raises(SystemExit) as exc:
        verify.parse_args(args)
    assert exc.value.code == 2


def test_custom_cases_from_file_inline_json_and_flags(tmp_path):
    import json

    spec = tmp_path / "cases.json"
    spec.write_text(json.dumps({
        "glacier-melt": {"kind": "mini", "pages": 14, "topic": "Glacier mass balance in the Andes",
                         "course": "Environmental Science", "notes": "Synthetic stake readings: 1.2 m, 0.8 m."},
        "jazz-harmony": {"kind": "seminar", "topic": "Modal harmony in 1950s jazz", "mode": "topic"},
    }), encoding="utf-8")
    inline = json.dumps([{"name": "tax-policy", "kind": "caseStudy", "pages": 8, "topic": "Carbon tax incidence"}])
    _, args = verify.parse_args([
        str(tmp_path), "--live", "--custom", str(spec), "--custom", inline,
        "--topic", "Error-correcting codes in deep-space links", "--name", "deep-space",
        "--kind", "mini", "--pages", "16", "--branch", "ece",
    ])
    assert args.cases == ["glacier-melt", "jazz-harmony", "tax-policy", "deep-space"]
    assert args.custom["glacier-melt"]["pages"] == 14
    assert args.custom["glacier-melt"]["notes"].startswith("Synthetic")
    assert args.custom["jazz-harmony"] == dict(
        kind="seminar", pages=9, topic="Modal harmony in 1950s jazz", course="General Studies",
        mode="topic", notes="", branch="",
    )
    assert args.custom["tax-policy"]["pages"] == 8
    assert args.custom["deep-space"]["branch"] == "ECE"

    _, mixed = verify.parse_args([str(tmp_path), "--live", "--custom", inline, "--case", "truss,tax-policy"])
    assert mixed.cases == ["truss", "tax-policy"]


@pytest.mark.parametrize("case", [
    {"kind": "mini", "pages": 11, "topic": "Valid topic"},
    {"kind": "caseStudy", "pages": 19, "topic": "Valid topic"},
    {"kind": "seminar", "pages": 10, "topic": "Valid topic"},
    {"kind": "mini", "pages": True, "topic": "Valid topic"},
    {"kind": "thesis", "topic": "Valid topic"},
    {"kind": "mini", "topic": "ab"},
    {"kind": "mini", "topic": "x" * 241},
    {"kind": "mini", "topic": "Valid topic", "mode": "outline"},
    {"kind": "mini", "topic": "Valid topic", "notes": "n" * 4001},
    {"kind": "mini", "topic": "Valid topic", "sources": []},
    {"name": "truss", "kind": "mini", "topic": "Valid topic"},
    {"name": "Bad Name", "kind": "mini", "topic": "Valid topic"},
])
def test_invalid_custom_cases_are_rejected(tmp_path, case):
    import json

    with pytest.raises(SystemExit) as exc:
        verify.parse_args([str(tmp_path), "--live", "--custom", json.dumps([{"name": "case", **case}])])
    assert exc.value.code == 2


@pytest.mark.parametrize("args", [
    ["--topic", "Soil liquefaction during earthquakes"],
    ["--live", "--custom", "{not json"],
    ["--live", "--custom", "42"],
    ["--live", "--custom", '[{"name": "a", "topic": "First topic"}, {"name": "a", "topic": "Second topic"}]'],
])
def test_custom_cases_need_live_mode_and_valid_json(tmp_path, args):
    with pytest.raises(SystemExit) as exc:
        verify.parse_args([str(tmp_path), *args])
    assert exc.value.code == 2


def test_verify_refuses_custom_topics_offline(tmp_path):
    name, case = verify.custom_case("ocean", {"topic": "Ocean acidification and coral calcification"})
    with pytest.raises(SystemExit, match="--live"):
        verify.verify(tmp_path, False, [name], {name: case})


def test_wrapped_reference_url_is_not_treated_as_truncated_citation():
    from portal.pdf_engine.quality_gate import _audit_references
    from unittest.mock import patch

    errors = []
    refs = [
        (1, "UK Parliament, The Corn Laws. https://www.parliament.uk/about/living-heritage/tradeindustry/ "
            "importexport/overview/corn-laws/"),
        (2, "An unfinished reference about the"),
    ]
    with patch("portal.pdf_engine.quality_gate._split_references", return_value=("", refs)):
        _audit_references([{"text": ""}], "caseStudy", errors, [])
    assert not any(e.startswith("Reference [1]") for e in errors)
    assert any(e.startswith("Reference [2]") for e in errors)


def test_author_year_citation_counts_as_citing_the_reference():
    from portal.pdf_engine.quality_gate import _audit_references
    from unittest.mock import patch

    warnings = []
    refs = [(1, "Nair (2018). Canal seepage on clay soils. https://doi.org/10.1234/canal")]
    pages = [
        {"text": "Seepage losses follow the recorded canal lining (Nair, 2018)."},
        {"text": "[1] Nair (2018). Canal seepage on clay soils."},
    ]

    def split(page, kind):
        if page["text"].startswith("[1]"):
            return "", refs
        return page["text"], []

    with patch("portal.pdf_engine.quality_gate._split_references", side_effect=split):
        _audit_references(pages, "caseStudy", [], warnings)
    assert not any("never cited" in item for item in warnings)
