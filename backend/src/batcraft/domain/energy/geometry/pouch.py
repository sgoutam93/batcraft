"""Stacked pouch cell geometry solver (Geometry-Constrained and Target-Capacity modes).

Key engineering detail (user Phase 0 audit):
- When `outer_anodes_double_sided=True` (default), N_an = N_cat + 1 double-sided anode sheets.
  The 2 outermost anode faces do NOT face a cathode, so they do NOT contribute to capacity/energy.
  However, their mass, volume, pore electrolyte, and BoM/cost ARE counted as inactive excess.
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
class PouchCellGeometry:
    """Outer envelope and internal packaging allowances for a stacked pouch cell."""

    outer_length_mm: float
    outer_width_mm: float
    outer_thickness_mm: float | None = None  # required for GEOMETRY_CONSTRAINED mode

    # BatPaC 6.0 default overhangs (mm)
    neg_overhang_mm: float = 2.0  # added to both length and width (1 mm per side)
    sep_width_overhang_mm: float = 2.0
    sep_length_overhang_mm: float = 4.0

    # Packaging & pouch foil allowances
    pouch_foil_thickness_um: float = 150.0  # PET-Al-PP laminate thickness per face
    pouch_foil_density_g_cm3: float = 1.90
    length_seal_allowance_mm: float = 20.0  # tab seal + end folds
    width_seal_allowance_mm: float = 10.0  # side seals (5 mm each side)
    stack_packing_factor: float = 0.97  # BatPaC 6.0 default packing density
    tab_mass_g: float = 8.0  # Al + Ni-Cu external terminals combined

    # Default True per Phase 0 audit: 2 outermost anode coatings are inactive waste in BoM.
    outer_anodes_double_sided: bool = True

    def __post_init__(self) -> None:
        if self.outer_length_mm <= self.length_seal_allowance_mm:
            raise DomainValidationError("outer_length_mm must exceed length_seal_allowance_mm.")
        if self.outer_width_mm <= self.width_seal_allowance_mm:
            raise DomainValidationError("outer_width_mm must exceed width_seal_allowance_mm.")
        if self.outer_thickness_mm is not None and self.outer_thickness_mm <= 0:
            raise DomainValidationError("outer_thickness_mm must be > 0.")
        if not (0.5 <= self.stack_packing_factor <= 1.0):
            raise DomainValidationError("stack_packing_factor must be in [0.5, 1.0].")


class PouchCellSolver:
    """Stacked pouch cell solver supporting both Geometry-Constrained & Target-Capacity modes."""

    def __init__(self, geometry: PouchCellGeometry) -> None:
        self.geometry = geometry

    def solve(
        self,
        chemistry: CellChemistry,
        pos_input: PositiveLoadingInput,
        target_capacity_ah: float | None = None,
    ) -> CellDesignResult:
        g = self.geometry
        balanced = balance_electrodes(chemistry, pos_input)

        # Active positive sheet footprint inside pouch seal margins
        pos_len_mm = g.outer_length_mm - g.length_seal_allowance_mm - g.sep_length_overhang_mm
        pos_wid_mm = g.outer_width_mm - g.width_seal_allowance_mm - g.sep_width_overhang_mm
        if pos_len_mm <= 0 or pos_wid_mm <= 0:
            raise InfeasibleGeometryError(
                "Outer pouch dimensions are too small after seal and separator overhang allowances."
            )

        neg_len_mm = pos_len_mm + g.neg_overhang_mm
        neg_wid_mm = pos_wid_mm + g.neg_overhang_mm
        sep_len_mm = pos_len_mm + g.sep_length_overhang_mm
        sep_wid_mm = pos_wid_mm + g.sep_width_overhang_mm

        pos_sheet_cm2 = (pos_len_mm * pos_wid_mm) / 100.0
        neg_sheet_cm2 = (neg_len_mm * neg_wid_mm) / 100.0
        sep_sheet_cm2 = (sep_len_mm * sep_wid_mm) / 100.0

        # Outer anode sheet thickness (1 extra sheet closing the stack)
        outer_an_thickness_um = (
            balanced.negative.double_sided_thickness_um
            if g.outer_anodes_double_sided
            else (balanced.negative.coating_thickness_um + balanced.negative.foil_thickness_um)
        )
        pouch_walls_mm = 2.0 * g.pouch_foil_thickness_um / 1000.0

        if target_capacity_ah is not None:
            if target_capacity_ah <= 0:
                raise DomainValidationError("target_capacity_ah must be > 0.")
            solve_mode = SolveMode.TARGET_CAPACITY
            cap_per_cat_sheet_ah = (
                2.0 * pos_sheet_cm2 * balanced.positive.areal_capacity_mah_cm2 / 1000.0
            )
            n_cat = max(1, math.ceil(target_capacity_ah / cap_per_cat_sheet_ah))
            stack_bol_um = (
                n_cat * balanced.unit_stack_thickness_bol_um
                + outer_an_thickness_um
                + balanced.separator_thickness_um
            )
            outer_t_bol_mm = (stack_bol_um / 1000.0) / g.stack_packing_factor + pouch_walls_mm
        else:
            if g.outer_thickness_mm is None:
                raise DomainValidationError(
                    "Provide outer_thickness_mm (geometry mode) or target_capacity_ah."
                )
            solve_mode = SolveMode.GEOMETRY_CONSTRAINED
            inner_t_mm = g.outer_thickness_mm - pouch_walls_mm
            if inner_t_mm <= 0:
                raise InfeasibleGeometryError(
                    "outer_thickness_mm is smaller than pouch foil walls."
                )
            usable_stack_um = inner_t_mm * 1000.0 * g.stack_packing_factor
            overhead_um = outer_an_thickness_um + balanced.separator_thickness_um
            n_cat = math.floor(
                (usable_stack_um - overhead_um) / balanced.unit_stack_thickness_bol_um
            )
            if n_cat < 1:
                raise InfeasibleGeometryError(
                    f"Cannot fit even 1 bicell layer inside {g.outer_thickness_mm:.2f} mm pouch."
                )
            outer_t_bol_mm = g.outer_thickness_mm
            stack_bol_um = n_cat * balanced.unit_stack_thickness_bol_um + overhead_um

        n_an = n_cat + 1
        n_sep = 2 * n_cat

        # Active vs. coated areas (cm2)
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

        # Pouch laminate casing mass (2 faces + side fold perimeter)
        pouch_area_cm2 = (
            2.0 * (g.outer_length_mm * g.outer_width_mm)
            + 2.0 * outer_t_bol_mm * (g.outer_length_mm + g.outer_width_mm)
        ) / 100.0
        pouch_foil_g = (
            pouch_area_cm2 * (g.pouch_foil_thickness_um * 1e-4) * g.pouch_foil_density_g_cm3
        )
        casing_and_hw_g = pouch_foil_g + g.tab_mass_g

        # Expanded outer thickness at 100% SOC
        stack_exp_um = stack_bol_um + n_cat * (
            2.0 * balanced.positive.expansion_um + 2.0 * balanced.negative.expansion_um
        )
        if g.outer_anodes_double_sided:
            stack_exp_um += 2.0 * balanced.negative.expansion_um
        else:
            stack_exp_um += balanced.negative.expansion_um
        outer_t_exp_mm = max(
            outer_t_bol_mm,
            (stack_exp_um / 1000.0) / g.stack_packing_factor + pouch_walls_mm,
        )
        cell_exp_frac = (outer_t_exp_mm - outer_t_bol_mm) / outer_t_bol_mm

        vol_bol_l = (g.outer_length_mm * g.outer_width_mm * outer_t_bol_mm) / 1_000_000.0
        vol_exp_l = (g.outer_length_mm * g.outer_width_mm * outer_t_exp_mm) / 1_000_000.0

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
            form_factor=FormFactor.POUCH,
            solve_mode=solve_mode,
            outer_dimensions_mm={
                "length_mm": g.outer_length_mm,
                "width_mm": g.outer_width_mm,
                "thickness_bol_mm": outer_t_bol_mm,
                "thickness_expanded_mm": outer_t_exp_mm,
            },
            outer_volume_bol_l=vol_bol_l,
            outer_volume_expanded_l=vol_exp_l,
            cell_expansion_frac=cell_exp_frac,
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
                "outer_anodes_double_sided": g.outer_anodes_double_sided,
                "pos_sheet_length_mm": pos_len_mm,
                "pos_sheet_width_mm": pos_wid_mm,
            },
            breakdown=breakdown,
        )
