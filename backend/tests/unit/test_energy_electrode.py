"""Unit tests for generalized N-component electrode formulation, balancing & voltage profiles."""

from __future__ import annotations

import pytest

from batcraft.domain.energy.electrode import (
    active_mass_fraction,
    balance_electrodes,
    composite_active_specific_capacity_mah_g,
    solid_true_density_g_cm3,
)
from batcraft.domain.energy.errors import DomainValidationError
from batcraft.domain.energy.models import (
    ComponentRole,
    ElectrodeComponent,
    ElectrodeFormulation,
    FoilSpec,
    PositiveLoadingInput,
)
from batcraft.domain.energy.presets import nmc811_graphite_batpac6
from batcraft.domain.energy.voltage import TabulatedOCVProfile, TimeSeriesVoltageProfile


def test_four_component_ssb_cathode_density() -> None:
    """Extensible N-component formulation supports Solid-State Battery solid electrolytes."""
    ssb_cathode = ElectrodeFormulation(
        name="SSB-NMC811-LPSCl",
        components=(
            ElectrodeComponent("NMC811", ComponentRole.ACTIVE, 0.70, 4.65, 200.0),
            ElectrodeComponent("LPSCl", ComponentRole.SOLID_ELECTROLYTE, 0.25, 1.64),
            ElectrodeComponent("VGCF", ComponentRole.CONDUCTIVE, 0.03, 1.85),
            ElectrodeComponent("PTFE", ComponentRole.BINDER, 0.02, 2.20),
        ),
        porosity=0.0,
        foil=FoilSpec("Aluminum", 10.0, 2.70),
    )
    expected_inv = 0.70 / 4.65 + 0.25 / 1.64 + 0.03 / 1.85 + 0.02 / 2.20
    assert solid_true_density_g_cm3(ssb_cathode) == pytest.approx(1.0 / expected_inv, rel=1e-9)
    assert active_mass_fraction(ssb_cathode) == pytest.approx(0.70)
    assert composite_active_specific_capacity_mah_g(ssb_cathode) == pytest.approx(200.0)


def test_multi_active_blend_si_graphite() -> None:
    """Si + Graphite anode blend weights specific capacity across both ACTIVE components."""
    si_gr = ElectrodeFormulation(
        name="10% SiO-Graphite",
        components=(
            ElectrodeComponent("Graphite", ComponentRole.ACTIVE, 0.85, 2.24, 360.0),
            ElectrodeComponent("SiO", ComponentRole.ACTIVE, 0.10, 2.13, 1400.0),
            ElectrodeComponent("CarbonBlack", ComponentRole.CONDUCTIVE, 0.02, 1.95),
            ElectrodeComponent("PAA", ComponentRole.BINDER, 0.03, 1.35),
        ),
        porosity=0.30,
        foil=FoilSpec("Copper", 6.0, 8.96),
    )
    expected_q = (0.85 * 360.0 + 0.10 * 1400.0) / 0.95
    assert composite_active_specific_capacity_mah_g(si_gr) == pytest.approx(expected_q, rel=1e-9)


def test_mass_fraction_must_sum_to_one() -> None:
    with pytest.raises(DomainValidationError, match=r"sum to 1\.0"):
        ElectrodeFormulation(
            name="Bad",
            components=(
                ElectrodeComponent("NMC811", ComponentRole.ACTIVE, 0.90, 4.65, 200.0),
                ElectrodeComponent("PVDF", ComponentRole.BINDER, 0.05, 1.77),
            ),
            porosity=0.25,
            foil=FoilSpec("Aluminum", 10.0, 2.70),
        )


def test_positive_loading_input_modes_equivalent() -> None:
    chem = nmc811_graphite_batpac6()
    b_thick = balance_electrodes(chem, PositiveLoadingInput(coating_thickness_um=92.49636868))
    b_load = balance_electrodes(
        chem, PositiveLoadingInput(active_loading_mg_cm2=b_thick.positive.active_loading_mg_cm2)
    )
    b_cap = balance_electrodes(
        chem, PositiveLoadingInput(areal_capacity_mah_cm2=b_thick.positive.areal_capacity_mah_cm2)
    )
    assert b_load.positive.coating_thickness_um == pytest.approx(
        b_thick.positive.coating_thickness_um, rel=1e-9
    )
    assert b_cap.positive.coating_thickness_um == pytest.approx(
        b_thick.positive.coating_thickness_um, rel=1e-9
    )
    assert b_thick.negative.areal_capacity_mah_cm2 == pytest.approx(
        chem.np_ratio_post_formation * b_thick.positive.areal_capacity_mah_cm2, rel=1e-9
    )


def test_time_series_voltage_profile_integration() -> None:
    """Constant 2 A discharge for 1 hour (3600 s) with linear drop 4.0 V -> 3.0 V."""
    ts = TimeSeriesVoltageProfile(
        time_s=(0.0, 1800.0, 3600.0),
        current_a=(2.0, 2.0, 2.0),
        voltage_v=(4.0, 3.5, 3.0),
    )
    assert ts.capacity_ah == pytest.approx(2.0, rel=1e-9)
    assert ts.energy_wh == pytest.approx(7.0, rel=1e-9)
    assert ts.average_voltage_v == pytest.approx(3.5, rel=1e-9)


def test_tabulated_ocv_validation() -> None:
    with pytest.raises(DomainValidationError, match="strictly increasing"):
        TabulatedOCVProfile(points=((0.5, 3.7), (0.2, 3.5)))
