"""Reconstructed anchors through the production route. The full set runs in scripts/replay_anchors.py."""

import pytest

from scripts import replay_scenarios as sc
from scripts.replay_recorded import audit_export


@pytest.mark.parametrize("name", ["INC-00", "INC-00-exhaust", "live9e", "live9e-exhaust"])
def test_anchor(client, second_client, name):
    assert sc.SCENARIOS[name](client, second_client)["physicalCalls"] == 0


def test_export_audit_rejects_a_deficient_artifact():
    ref = "Rao (2024). Adaptive limits for shared gateways in practice. https://doi.org/10.1/a"
    text = f"7.1 Results This keeps things predictable. 7.2 Benefits Useful. References [1] {ref} [2] {ref}"
    assert [f.split(":")[0] for f in audit_export(text)] == ["duplicate reference", "hollow results"]
    assert not audit_export(f"7.1 Results {'word ' * 40} 7.2 Benefits Useful. References [1] {ref}")
