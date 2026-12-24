"""Golden-master validation against ANL BatPaC 6.0 (NMC811-G Energy pouch cell)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from batcraft.domain.energy.electrode import balance_electrodes
from batcraft.domain.energy.models import PositiveLoadingInput
from batcraft.domain.energy.presets import nmc811_graphite_batpac6

GOLDEN_PATH = Path(__file__).resolve().parents[2] / "data" / "batpac6" / "golden_nmc811_pouch.json"


def test_electrode_balancing_matches_batpac6_golden_master() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    cm = golden["cell_metrics"]

    chem = nmc811_graphite_batpac6()
    balanced = balance_electrodes(
        chem, PositiveLoadingInput(coating_thickness_um=cm["pos_coating_thickness_um"])
    )

    # Integral average OCV (10-90% SOC) matches BatPaC 6.0 within 0.01%
    assert chem.voltage_profile.average_voltage_v == pytest.approx(cm["average_ocv_v"], rel=1e-4)

    # Electrode areal capacities, loadings, and negative thickness match BatPaC 6.0 within < 0.1%
    assert balanced.positive.areal_capacity_mah_cm2 == pytest.approx(
        cm["pos_areal_capacity_mah_per_cm2"], rel=1e-3
    )
    assert balanced.negative.areal_capacity_mah_cm2 == pytest.approx(
        cm["neg_areal_capacity_mah_per_cm2"], rel=1e-3
    )
    assert balanced.positive.total_loading_mg_cm2 == pytest.approx(
        cm["pos_mass_loading_mg_per_cm2"], rel=1e-3
    )
    assert balanced.negative.total_loading_mg_cm2 == pytest.approx(
        cm["neg_mass_loading_mg_per_cm2"], rel=1e-3
    )
    assert balanced.negative.coating_thickness_um == pytest.approx(
        cm["neg_coating_thickness_um"], rel=1e-3
    )
    assert balanced.unit_expansion_frac == pytest.approx(cm["cell_expansion_fraction"], abs=0.005)
