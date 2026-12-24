"""Unit tests for Pouch, Prismatic, and Cylindrical cell geometry solvers."""

from __future__ import annotations

import pytest

from batcraft.domain.energy.errors import InfeasibleGeometryError
from batcraft.domain.energy.geometry.cylindrical import (
    CylindricalCellSolver,
    cylindrical_preset_4680_tabless,
    cylindrical_preset_21700,
)
from batcraft.domain.energy.geometry.pouch import PouchCellGeometry, PouchCellSolver
from batcraft.domain.energy.geometry.prismatic import PrismaticCellGeometry, PrismaticCellSolver
from batcraft.domain.energy.models import (
    ComponentRole,
    ElectrodeComponent,
    ElectrodeFormulation,
    FormFactor,
    PositiveLoadingInput,
    SeparatorSpec,
    SolveMode,
)
from batcraft.domain.energy.presets import AL_FOIL_10UM, CU_FOIL_6UM, nmc811_graphite_batpac6
from batcraft.domain.energy.voltage import ConstantVoltageProfile


def test_pouch_outer_anodes_double_sided_waste_counted_in_mass_not_capacity() -> None:
    """User audit rule: 2 outer anode faces add zero energy, but DO add mass/volume/electrolyte."""
    chem = nmc811_graphite_batpac6()
    pos_in = PositiveLoadingInput(coating_thickness_um=75.0)

    r_ds = PouchCellSolver(
        PouchCellGeometry(300.0, 100.0, outer_thickness_mm=10.0, outer_anodes_double_sided=True)
    ).solve(chem, pos_in)
    r_ss = PouchCellSolver(
        PouchCellGeometry(300.0, 100.0, outer_thickness_mm=10.0, outer_anodes_double_sided=False)
    ).solve(chem, pos_in)

    assert r_ds.breakdown.neg_waste_outer_coatings_g > 0.0
    assert r_ss.breakdown.neg_waste_outer_coatings_g == pytest.approx(0.0)
    assert r_ds.neg_coated_area_cm2 > r_ds.neg_active_area_cm2
    assert r_ss.neg_coated_area_cm2 == pytest.approx(r_ss.neg_active_area_cm2)


def test_pouch_target_capacity_mode() -> None:
    chem = nmc811_graphite_batpac6()
    solver = PouchCellSolver(PouchCellGeometry(300.0, 100.0))
    res = solver.solve(
        chem, PositiveLoadingInput(coating_thickness_um=80.0), target_capacity_ah=50.0
    )
    assert res.solve_mode == SolveMode.TARGET_CAPACITY
    assert res.capacity_ah >= 50.0
    assert res.outer_dimensions_mm["thickness_bol_mm"] > 0


def test_cylindrical_21700_and_4680_realistic_energy_density() -> None:
    chem = nmc811_graphite_batpac6()
    pos_in = PositiveLoadingInput(coating_thickness_um=75.0)

    r_21700 = CylindricalCellSolver(cylindrical_preset_21700()).solve(chem, pos_in)
    r_4680 = CylindricalCellSolver(cylindrical_preset_4680_tabless()).solve(chem, pos_in)

    assert r_21700.form_factor == FormFactor.CYLINDRICAL
    assert 200.0 < r_21700.gravimetric_energy_density_wh_kg < 360.0
    assert 500.0 < r_21700.volumetric_energy_density_expanded_wh_l < 900.0
    # 4680 should pack substantially more capacity than 21700
    assert r_4680.capacity_ah > 4.0 * r_21700.capacity_ah
    assert r_4680.geometry_metrics["tabless"] is True


def test_cylindrical_target_capacity_solves_height() -> None:
    chem = nmc811_graphite_batpac6()
    base = cylindrical_preset_21700()
    res = CylindricalCellSolver(base).solve(
        chem, PositiveLoadingInput(coating_thickness_um=70.0), target_capacity_ah=5.0
    )
    assert res.solve_mode == SolveMode.TARGET_CAPACITY
    assert res.capacity_ah == pytest.approx(5.0, rel=1e-6)
    assert res.outer_dimensions_mm["height_mm"] > 30.0


def test_prismatic_geometry_and_target_capacity_modes() -> None:
    chem = nmc811_graphite_batpac6()
    pos_in = PositiveLoadingInput(coating_thickness_um=85.0)

    r_geom = PrismaticCellSolver(
        PrismaticCellGeometry(outer_length_mm=148.0, outer_height_mm=91.0, outer_thickness_mm=26.5)
    ).solve(chem, pos_in)
    assert r_geom.form_factor == FormFactor.PRISMATIC
    assert r_geom.gravimetric_energy_density_wh_kg > 200.0

    r_cap = PrismaticCellSolver(
        PrismaticCellGeometry(outer_length_mm=148.0, outer_height_mm=91.0)
    ).solve(chem, pos_in, target_capacity_ah=60.0)
    assert r_cap.solve_mode == SolveMode.TARGET_CAPACITY
    assert r_cap.capacity_ah >= 60.0


def test_infeasible_pouch_thickness_raises_domain_error() -> None:
    chem = nmc811_graphite_batpac6()
    solver = PouchCellSolver(PouchCellGeometry(300.0, 100.0, outer_thickness_mm=0.4))
    with pytest.raises(InfeasibleGeometryError):
        solver.solve(chem, PositiveLoadingInput(coating_thickness_um=90.0))


def test_dense_solid_state_zero_porosity_zero_liquid_electrolyte() -> None:
    """When porosity=0 on both electrodes and separator, liquid electrolyte mass is strictly 0."""
    ssb_pos = ElectrodeFormulation(
        name="SSB-Cat",
        components=(
            ElectrodeComponent("NMC811", ComponentRole.ACTIVE, 0.72, 4.65, 200.0),
            ElectrodeComponent("LPSCl", ComponentRole.SOLID_ELECTROLYTE, 0.25, 1.64),
            ElectrodeComponent("Carbon", ComponentRole.CONDUCTIVE, 0.03, 1.85),
        ),
        porosity=0.0,
        foil=AL_FOIL_10UM,
    )
    ssb_neg = ElectrodeFormulation(
        name="SSB-An",
        components=(
            ElectrodeComponent("Graphite", ComponentRole.ACTIVE, 0.75, 2.24, 360.0),
            ElectrodeComponent("LPSCl", ComponentRole.SOLID_ELECTROLYTE, 0.25, 1.64),
        ),
        porosity=0.0,
        foil=CU_FOIL_6UM,
    )
    base = nmc811_graphite_batpac6()
    from batcraft.domain.energy.models import CellChemistry

    ssb_chem = CellChemistry(
        name="SSB-NMC811-LPSCl-Gr",
        positive=ssb_pos,
        negative=ssb_neg,
        separator=SeparatorSpec(thickness_um=25.0, porosity=0.0, apparent_density_g_cm3=1.64),
        electrolyte=base.electrolyte,
        voltage_profile=ConstantVoltageProfile(3.75),
    )
    res = PouchCellSolver(PouchCellGeometry(200.0, 80.0, outer_thickness_mm=8.0)).solve(
        ssb_chem, PositiveLoadingInput(coating_thickness_um=70.0)
    )
    assert res.breakdown.pore_volume_cm3 == pytest.approx(0.0)
    assert res.breakdown.electrolyte_g == pytest.approx(0.0)
    assert res.gravimetric_energy_density_wh_kg > 150.0
