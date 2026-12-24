"""Cylindrical cell geometry solver using the Archimedean spiral jellyroll equation.

Supports 18650, 21700, 4680 (conventional tabbed or tabless), and custom cylindrical formats
in both Geometry-Constrained and Target-Capacity modes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from batcraft.domain.energy.electrode import balance_electrodes
from batcraft.domain.energy.errors import DomainValidationError, InfeasibleGeometryError
from batcraft.domain.energy.geometry.base import (
    assemble_result,
    compute_electrode_and_electrolyte_breakdown,
)
from batcraft.domain.energy.models import (
    CellChemistry,
    CellDesignResult,
    FormFactor,
    PositiveLoadingInput,
    SolveMode,
)


@dataclass(frozen=True, slots=True)
class CylindricalCellGeometry:
    """Cylindrical can dimensions, mandrel core, and headspace allowances."""

    outer_diameter_mm: float
    outer_height_mm: float | None = None  # required for GEOMETRY_CONSTRAINED mode

    can_wall_thickness_mm: float = 0.20  # 0.20 mm steel (18650/21700), ~0.50 mm (4680)
    can_base_thickness_mm: float = 0.30
    mandrel_radius_mm: float = 1.50
    radial_clearance_mm: float = 0.15
    headspace_mm: float = 5.5  # crimp + CID + insulator (smaller for tabless 4680)
    can_density_g_cm3: float = 7.85  # nickel-plated steel (2.70 for Al)
    cap_and_tabs_mass_g: float = 3.5

    neg_width_overhang_mm: float = 2.0
    sep_width_overhang_mm: float = 4.0
    tabless: bool = False

    def __post_init__(self) -> None:
        if self.outer_diameter_mm <= 2.0 * (self.can_wall_thickness_mm + self.mandrel_radius_mm):
            raise DomainValidationError("outer_diameter_mm too small for walls and mandrel core.")
        if self.outer_height_mm is not None and self.outer_height_mm <= self.headspace_mm:
            raise DomainValidationError("outer_height_mm must exceed headspace_mm.")
        if self.mandrel_radius_mm <= 0:
            raise DomainValidationError("mandrel_radius_mm must be > 0.")


def cylindrical_preset_18650() -> CylindricalCellGeometry:
    return CylindricalCellGeometry(outer_diameter_mm=18.0, outer_height_mm=65.0)


def cylindrical_preset_21700() -> CylindricalCellGeometry:
    return CylindricalCellGeometry(outer_diameter_mm=21.0, outer_height_mm=70.0)


def cylindrical_preset_4680_tabless() -> CylindricalCellGeometry:
    return CylindricalCellGeometry(
        outer_diameter_mm=46.0,
        outer_height_mm=80.0,
        can_wall_thickness_mm=0.50,
        can_base_thickness_mm=0.60,
        mandrel_radius_mm=3.0,
        headspace_mm=5.0,
        cap_and_tabs_mass_g=16.0,
        tabless=True,
    )


class CylindricalCellSolver:
    """Archimedean spiral jellyroll solver for cylindrical cells."""

    def __init__(self, geometry: CylindricalCellGeometry) -> None:
        self.geometry = geometry

    def solve(
        self,
        chemistry: CellChemistry,
        pos_input: PositiveLoadingInput,
        target_capacity_ah: float | None = None,
    ) -> CellDesignResult:
        g = self.geometry
        balanced = balance_electrodes(chemistry, pos_input)

        r_in_mm = g.mandrel_radius_mm
        r_out_mm = g.outer_diameter_mm / 2.0 - g.can_wall_thickness_mm - g.radial_clearance_mm
        if r_out_mm <= r_in_mm:
            raise InfeasibleGeometryError("No radial winding space left inside cylindrical can.")

        t_unit_mm = balanced.unit_stack_thickness_bol_um / 1000.0
        # Archimedean spiral closed-form length: L = pi * (r_out^2 - r_in^2) / t_unit
        jellyroll_length_mm = math.pi * (r_out_mm**2 - r_in_mm**2) / t_unit_mm
        num_turns = (r_out_mm - r_in_mm) / t_unit_mm

        if target_capacity_ah is not None:
            if target_capacity_ah <= 0:
                raise DomainValidationError("target_capacity_ah must be > 0.")
            solve_mode = SolveMode.TARGET_CAPACITY
            # Q_ah = 2 * (L_mm * W_pos_mm / 100) * Q''_pos / 1000
            pos_width_mm = (
                target_capacity_ah
                * 1000.0
                * 100.0
                / (2.0 * jellyroll_length_mm * balanced.positive.areal_capacity_mah_cm2)
            )
            outer_height_mm = (
                pos_width_mm + g.sep_width_overhang_mm + g.headspace_mm + g.can_base_thickness_mm
            )
        else:
            if g.outer_height_mm is None:
                raise DomainValidationError(
                    "Provide outer_height_mm (geometry mode) or target_capacity_ah."
                )
            solve_mode = SolveMode.GEOMETRY_CONSTRAINED
            outer_height_mm = g.outer_height_mm
            pos_width_mm = (
                outer_height_mm - g.headspace_mm - g.can_base_thickness_mm - g.sep_width_overhang_mm
            )
            if pos_width_mm <= 0:
                raise InfeasibleGeometryError(
                    "outer_height_mm is too short for headspace, base, and separator overhang."
                )

        neg_width_mm = pos_width_mm + g.neg_width_overhang_mm
        sep_width_mm = pos_width_mm + g.sep_width_overhang_mm

        # Double-sided jellyroll areas [cm2]
        pos_foil_area_cm2 = (jellyroll_length_mm * pos_width_mm) / 100.0
        neg_foil_area_cm2 = (jellyroll_length_mm * neg_width_mm) / 100.0
        pos_active_area_cm2 = 2.0 * pos_foil_area_cm2
        neg_active_area_cm2 = 2.0 * neg_foil_area_cm2
        neg_coated_area_cm2 = neg_active_area_cm2
        sep_area_cm2 = 2.0 * (jellyroll_length_mm * sep_width_mm) / 100.0

        # Exact cylindrical can shell mass
        r_ext_mm = g.outer_diameter_mm / 2.0
        r_int_mm = r_ext_mm - g.can_wall_thickness_mm
        outer_vol_mm3 = math.pi * r_ext_mm**2 * outer_height_mm
        inner_vol_mm3 = math.pi * r_int_mm**2 * (outer_height_mm - g.can_base_thickness_mm)
        can_shell_g = ((outer_vol_mm3 - inner_vol_mm3) / 1000.0) * g.can_density_g_cm3
        casing_and_hw_g = can_shell_g + g.cap_and_tabs_mass_g

        vol_l = outer_vol_mm3 / 1_000_000.0
        breakdown = compute_electrode_and_electrolyte_breakdown(
            chemistry,
            balanced,
            pos_active_area_cm2=pos_active_area_cm2,
            neg_active_area_cm2=neg_active_area_cm2,
            neg_coated_area_cm2=neg_coated_area_cm2,
            pos_foil_area_cm2=pos_foil_area_cm2,
            neg_foil_area_cm2=neg_foil_area_cm2,
            separator_area_cm2=sep_area_cm2,
            casing_and_hardware_g=casing_and_hw_g,
        )

        return assemble_result(
            chemistry=chemistry,
            balanced=balanced,
            form_factor=FormFactor.CYLINDRICAL,
            solve_mode=solve_mode,
            outer_dimensions_mm={
                "diameter_mm": g.outer_diameter_mm,
                "height_mm": outer_height_mm,
            },
            outer_volume_bol_l=vol_l,
            outer_volume_expanded_l=vol_l,
            cell_expansion_frac=balanced.unit_expansion_frac,
            pos_active_area_cm2=pos_active_area_cm2,
            neg_active_area_cm2=neg_active_area_cm2,
            neg_coated_area_cm2=neg_coated_area_cm2,
            separator_area_cm2=sep_area_cm2,
            pos_foil_area_cm2=pos_foil_area_cm2,
            neg_foil_area_cm2=neg_foil_area_cm2,
            geometry_metrics={
                "jellyroll_length_mm": jellyroll_length_mm,
                "spiral_turns": num_turns,
                "pos_strip_width_mm": pos_width_mm,
                "can_shell_mass_g": can_shell_g,
                "tabless": g.tabless,
            },
            breakdown=breakdown,
        )
