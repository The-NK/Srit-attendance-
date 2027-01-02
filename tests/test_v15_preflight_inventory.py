"""Preflight MAP: every error code and exception class on the assignment path is mapped."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("inventory", ROOT / "scripts/build_failure_inventory.py")
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


@pytest.fixture(scope="module")
def built():
    return inventory.build(coverage=False)


def test_no_unmapped_codes(built):
    assert built["unmapped"] == []
    assert built["summary"]["codes"] >= 40 and built["summary"]["producerSites"] >= 60


def test_every_mapped_code_has_a_status_and_message(built):
    for row in built["codes"]:
        if row["producers"]:
            assert row["httpStatus"] and row["publicMessage"] and row["nextAction"], row["code"]


def test_new_codes_and_classes_are_flagged(tmp_path):
    (tmp_path / "portal/pdf_engine").mkdir(parents=True)
    (tmp_path / "portal/pdf_engine/new.py").write_text(
        "class Surprise(ValueError):\n    pass\n"
        "def f(e):\n    e.provider_code = 'AI_BRAND_NEW'\n"
        "    raise ReliabilityError(FailureKind.RETRYABLE, 'NEW_FAILURE', 'm', 'a', 503)\n"
        "def g():\n    raise AIProviderError('m', 'AI_OTHER_NEW', 500)\n")
    flagged = {row["code"] for row in inventory.build(tmp_path, coverage=False)["unmapped"]}
    assert {"Surprise", "AI_BRAND_NEW", "NEW_FAILURE", "AI_OTHER_NEW"} <= flagged


def test_every_provider_code_reaches_a_public_mapping(built):
    from portal import routes_assignments as routes
    from portal.pdf_engine import recovery_engine as engine

    for row in built["codes"]:
        if row["code"].startswith("AI_"):
            error = ValueError("private")
            error.provider_failure, error.provider_code = True, row["code"]
            public = routes._service_error(error).failure
            assert "private" not in public.message
            assert engine.classify(public.code, error)[0] == engine.provider_class(row["code"])
            assert (public.status == 502) == (row["cause"] == "malformed_output")


def test_committed_inventory_names_real_regressions():
    saved = json.loads(inventory.OUT.read_text(encoding="utf-8"))
    assert saved["corpus"]["failures"]["raw"] == len(saved["corpus"]["occurrences"])
    for row in saved["readBackPaths"]:
        if "::" in row["regression"]:
            name, test = row["regression"].split("::")
            assert f"def {test}(" in (ROOT / "tests" / name).read_text(encoding="utf-8")


def test_every_code_has_a_named_test(built):
    index = inventory.tests_index(ROOT)
    assert [row["code"] for row in built["codes"] if not index.get(row["code"])] == []
