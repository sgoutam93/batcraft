"""Hypothesis property-based tests verifying physical invariants across random valid designs."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from batcraft.domain.energy.geometry.cylindrical import (
    CylindricalCellSolver,
    cylindrical_preset_21700,
)
from batcraft.domain.energy.geometry.pouch import PouchCellGeometry, PouchCellSolver
from batcraft.domain.energy.models import (
    CellChemistry,
    PositiveLoadingInput,
    SeparatorSpec,
)
from batcraft.domain.energy.presets import nmc811_graphite_batpac6


@given(
    thickness_um=st.floats(min_value=30.0, max_value=140.0),
    outer_t_mm=st.floats(min_value=6.0, max_value=25.0),
)
def test_pouch_mass_conservation_and_non_negativity(thickness_um: float, outer_t_mm: float) -> None:
    chem = nmc811_graphite_batpac6()
    res = PouchCellSolver(PouchCellGeometry(300.0, 100.0, outer_thickness_mm=outer_t_mm)).solve(
        chem, PositiveLoadingInput(coating_thickness_um=thickness_um)
    )
    summed_g = sum(res.breakdown.component_mass_dict_g.values())
    assert summed_g == pytest.approx(res.total_mass_kg * 1000.0, rel=1e-9)
    assert all(v >= 0.0 for v in res.breakdown.component_mass_dict_g.values())
    assert res.gravimetric_energy_density_wh_kg > 0.0
    assert res.volumetric_energy_density_bol_wh_l >= res.volumetric_energy_density_expanded_wh_l


@given(
    p_low=st.floats(min_value=0.10, max_value=0.40),
    delta_p=st.floats(min_value=0.05, max_value=0.35),
)
def test_increasing_separator_porosity_monotonically_increases_electrolyte_mass(
    p_low: float, delta_p: float
) -> None:
    base = nmc811_graphite_batpac6()
    chem_low = CellChemistry(
        name="LowP",
        positive=base.positive,
        negative=base.negative,
        separator=SeparatorSpec(15.0, p_low, 0.473),
        electrolyte=base.electrolyte,
        voltage_profile=base.voltage_profile,
    )
    chem_high = CellChemistry(
        name="HighP",
        positive=base.positive,
        negative=base.negative,
        separator=SeparatorSpec(15.0, p_low + delta_p, 0.473),
        electrolyte=base.electrolyte,
        voltage_profile=base.voltage_profile,
    )
    pos_in = PositiveLoadingInput(coating_thickness_um=70.0)
    r_low = CylindricalCellSolver(cylindrical_preset_21700()).solve(chem_low, pos_in)
    r_high = CylindricalCellSolver(cylindrical_preset_21700()).solve(chem_high, pos_in)
    assert r_high.breakdown.electrolyte_g > r_low.breakdown.electrolyte_g
