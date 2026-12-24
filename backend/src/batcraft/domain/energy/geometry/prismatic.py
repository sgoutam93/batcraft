"""Prismatic hard-can cell geometry solver (Geometry-Constrained & Target-Capacity modes)."""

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
class PrismaticCellGeometry:
    """Rigid aluminum-can prismatic cell dimensions and hardware allowances."""

    outer_length_mm: float
    outer_height_mm: float
    outer_thickness_mm: float | None = None  # required for GEOMETRY_CONSTRAINED mode

    can_wall_thickness_mm: float = 0.6
    can_base_thickness_mm: float = 0.8
    lid_and_headspace_mm: float = 8.0
    insulator_clearance_mm: float = 1.0  # total per axis
    can_density_g_cm3: float = 2.70  # Aluminum 3003
    lid_and_terminals_mass_g: float = 35.0
    stack_packing_factor: float = 0.94

    neg_overhang_mm: float = 2.0
    sep_width_overhang_mm: float = 2.0
    sep_length_overhang_mm: float = 4.0
    outer_anodes_double_sided: bool = True

    def __post_init__(self) -> None:
        if self.outer_length_mm <= 2.0 * self.can_wall_thickness_mm + self.insulator_clearance_mm:
            raise DomainValidationError("outer_length_mm too small for prismatic can walls.")
        if self.outer_height_mm <= self.can_base_thickness_mm + self.lid_and_headspace_mm:
            raise DomainValidationError("outer_height_mm too small for prismatic base + headspace.")
        if (
            self.outer_thickness_mm is not None
            and self.outer_thickness_mm <= 2.0 * self.can_wall_thickness_mm
        ):
            raise DomainValidationError("outer_thickness_mm too small for prismatic can walls.")
        if not (0.5 <= self.stack_packing_factor <= 1.0):
            raise DomainValidationError("stack_packing_factor must be in [0.5, 1.0].")


class PrismaticCellSolver:
    """Stacked prismatic hard-can solver supporting Geometry-Constrained & Target-Capacity modes."""

    def __init__(self, geometry: PrismaticCellGeometry) -> None:
        self.geometry = geometry

    def solve(
        self,
        chemistry: CellChemistry,
        pos_input: PositiveLoadingInput,
        target_capacity_ah: float | None = None,
    ) -> CellDesignResult:
        g = self.geometry
        balanced = balance_electrodes(chemistry, pos_input)

        pos_len_mm = (
            g.outer_length_mm
            - 2.0 * g.can_wall_thickness_mm
            - g.insulator_clearance_mm
            - g.sep_length_overhang_mm
        )
        pos_ht_mm = (
            g.outer_height_mm
            - g.can_base_thickness_mm
            - g.lid_and_headspace_mm
            - g.sep_width_overhang_mm
        )
        if pos_len_mm <= 0 or pos_ht_mm <= 0:
            raise InfeasibleGeometryError(
                "Prismatic outer dimensions cannot accommodate overhangs and headspace."
            )

        neg_len_mm = pos_len_mm + g.neg_overhang_mm
        neg_ht_mm = pos_ht_mm + g.neg_overhang_mm
        sep_len_mm = pos_len_mm + g.sep_length_overhang_mm
        sep_ht_mm = pos_ht_mm + g.sep_width_overhang_mm

        pos_sheet_cm2 = (pos_len_mm * pos_ht_mm) / 100.0
        neg_sheet_cm2 = (neg_len_mm * neg_ht_mm) / 100.0
        sep_sheet_cm2 = (sep_len_mm * sep_ht_mm) / 100.0

        outer_an_thickness_um = (
            balanced.negative.double_sided_thickness_um
            if g.outer_anodes_double_sided
            else (balanced.negative.coating_thickness_um + balanced.negative.foil_thickness_um)
        )
        walls_t_mm = 2.0 * g.can_wall_thickness_mm + g.insulator_clearance_mm
        overhead_um = outer_an_thickness_um + balanced.separator_thickness_um

        if target_capacity_ah is not None:
            if target_capacity_ah <= 0:
                raise DomainValidationError("target_capacity_ah must be > 0.")
            solve_mode = SolveMode.TARGET_CAPACITY
            cap_per_cat_sheet_ah = (
                2.0 * pos_sheet_cm2 * balanced.positive.areal_capacity_mah_cm2 / 1000.0
            )
            n_cat = max(1, math.ceil(target_capacity_ah / cap_per_cat_sheet_ah))
            stack_bol_um = n_cat * balanced.unit_stack_thickness_bol_um + overhead_um
            outer_t_mm = (stack_bol_um / 1000.0) / g.stack_packing_factor + walls_t_mm
        else:
            if g.outer_thickness_mm is None:
                raise DomainValidationError(
                    "Provide outer_thickness_mm (geometry mode) or target_capacity_ah."
                )
            solve_mode = SolveMode.GEOMETRY_CONSTRAINED
            inner_t_mm = g.outer_thickness_mm - walls_t_mm
            if inner_t_mm <= 0:
                raise InfeasibleGeometryError("outer_thickness_mm is smaller than can walls.")
            usable_stack_um = inner_t_mm * 1000.0 * g.stack_packing_factor
            n_cat = math.floor(
                (usable_stack_um - overhead_um) / balanced.unit_stack_thickness_bol_um
            )
            if n_cat < 1:
                raise InfeasibleGeometryError(
                    "Cannot fit even 1 bicell layer inside "
                    f"{g.outer_thickness_mm:.2f} mm prismatic can."
                )
            outer_t_mm = g.outer_thickness_mm
            stack_bol_um = n_cat * balanced.unit_stack_thickness_bol_um + overhead_um

        n_an = n_cat + 1
        n_sep = 2 * n_cat

        pos_active_area_cm2 = 2.0 * n_cat * pos_sheet_cm2
        neg_active_area_cm2 = 2.0 * n_cat * neg_sheet_cm2
        neg_coated_area_cm2 = (
            2.0 * n_an * neg_sheet_cm2
            if g.outer_anodes_double_sided
            else 2.0 * n_cat * neg_sheet_cm2
        )
        pos_foil_area_cm2 = n_cat * pos_sheet_cm2
        neg_foil_area_cm2 = n_an * neg_sheet_cm2
        sep_area_cm2 = n_sep * sep_sheet_cm2

        # Exact aluminum shell volume (mm3 -> cm3)
        outer_vol_mm3 = g.outer_length_mm * g.outer_height_mm * outer_t_mm
        inner_vol_mm3 = (
            (g.outer_length_mm - 2.0 * g.can_wall_thickness_mm)
            * (outer_t_mm - 2.0 * g.can_wall_thickness_mm)
            * (g.outer_height_mm - g.can_base_thickness_mm)
        )
        can_shell_g = ((outer_vol_mm3 - inner_vol_mm3) / 1000.0) * g.can_density_g_cm3
        casing_and_hw_g = can_shell_g + g.lid_and_terminals_mass_g

        # Rigid prismatic can maintains outer volume; track internal stack expansion fraction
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
            form_factor=FormFactor.PRISMATIC,
            solve_mode=solve_mode,
            outer_dimensions_mm={
                "length_mm": g.outer_length_mm,
                "height_mm": g.outer_height_mm,
                "thickness_mm": outer_t_mm,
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
                "n_cathode_sheets": n_cat,
                "n_anode_sheets": n_an,
                "n_separator_sheets": n_sep,
                "can_shell_mass_g": can_shell_g,
                "outer_anodes_double_sided": g.outer_anodes_double_sided,
            },
            breakdown=breakdown,
        )
