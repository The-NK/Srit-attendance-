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
