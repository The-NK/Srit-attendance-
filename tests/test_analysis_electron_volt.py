"""An energy divided by the elementary charge and declared in eV is the standard J-to-eV conversion."""

import pytest

from portal.pdf_engine.analysis_chain import solve_chain


def spec(energy_expression, energy_unit="eV", charge=1.602176634e-19, charge_unit="C"):
    return {
        "type": "chain",
        "assumptions": "Single photon absorbed by a free electron at rest; illustrative values.",
        "inputs": {
            "hPlanck": {"value": 6.62607015e-34, "unit": "J*s", "meaning": "Planck constant"},
            "fLight": {"value": 6.0e14, "unit": "Hz", "meaning": "light frequency"},
            "qElec": {"value": charge, "unit": charge_unit, "meaning": "elementary charge"},
            "phiWork": {"value": 1.8, "unit": "eV", "meaning": "work function"},
        },
        "steps": [
            {"symbol": "EJ", "label": "photon energy", "expression": "hPlanck * fLight", "unit": "J"},
            {"symbol": "EeV", "label": "photon energy in eV", "expression": energy_expression, "unit": energy_unit},
            {"symbol": "Kmax", "label": "kinetic energy", "expression": "EeV - phiWork", "unit": "eV"},
        ],
        "checks": [],
    }


def test_energy_over_elementary_charge_declared_in_ev_is_accepted():
    solved = solve_chain(spec("EJ / qElec"))
    values = {row["symbol"]: row["value"] for row in solved["steps"]}
    assert values["EeV"] == pytest.approx(6.62607015e-34 * 6.0e14 / 1.602176634e-19, rel=1e-9)
    assert values["Kmax"] == pytest.approx(values["EeV"] - 1.8, rel=1e-9)


def test_declaring_the_energy_directly_in_ev_gives_the_same_value():
    direct = {r["symbol"]: r["value"] for r in solve_chain(spec("EJ"))["steps"]}
    divided = {r["symbol"]: r["value"] for r in solve_chain(spec("EJ / qElec"))["steps"]}
    assert divided["EeV"] == pytest.approx(direct["EeV"], rel=1e-9)


@pytest.mark.parametrize("charge,charge_unit", [(1.0, "C"), (3.2e-19, "C")])
def test_other_charges_are_still_incompatible(charge, charge_unit):
    with pytest.raises(ValueError, match="Incompatible units for EeV"):
        solve_chain(spec("EJ / qElec", charge=charge, charge_unit=charge_unit))


def test_a_voltage_declared_as_energy_without_the_charge_is_still_incompatible():
    bad = spec("EJ / qElec")
    bad["inputs"]["vBias"] = {"value": 2.0, "unit": "V", "meaning": "bias voltage"}
    bad["steps"][1]["expression"] = "vBias"
    with pytest.raises(ValueError, match="Incompatible units for EeV"):
        solve_chain(bad)
