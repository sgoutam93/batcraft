"""Shared geometry solver protocol and mass/volume roll-up helpers."""

from __future__ import annotations

from typing import Protocol

from batcraft.domain.energy.models import (
    BalancedElectrodePair,
    CellChemistry,
    CellDesignResult,
    CellMassVolumeBreakdown,
    FormFactor,
    PositiveLoadingInput,
    SolveMode,
)


class CellGeometrySolver(Protocol):
    """Unified Strategy interface for Pouch, Prismatic, and Cylindrical cell solvers."""

    def solve(
        self,
        chemistry: CellChemistry,
        pos_input: PositiveLoadingInput,
        target_capacity_ah: float | None = None,
    ) -> CellDesignResult: ...


def compute_electrode_and_electrolyte_breakdown(
    chemistry: CellChemistry,
    balanced: BalancedElectrodePair,
    *,
    pos_active_area_cm2: float,
    neg_active_area_cm2: float,
    neg_coated_area_cm2: float,
    pos_foil_area_cm2: float,
    neg_foil_area_cm2: float,
    separator_area_cm2: float,
    casing_and_hardware_g: float,
) -> CellMassVolumeBreakdown:
    """Compute exact component mass (g) and volume (cm3) breakdown.

    Note:
    - `neg_coated_area_cm2` may exceed `neg_active_area_cm2` (e.g., double-sided outer anodes
      in pouch cells). The excess coating is tracked explicitly in `neg_waste_outer_coatings_g`
      and IS included in total anode mass, volume, pore electrolyte, and downstream BoM cost.
    - When total pore volume is 0 (e.g., dense Solid-State Battery), electrolyte mass is 0.
    """
    pos = balanced.positive
    neg = balanced.negative

    # Coating masses [g] = area [cm2] * loading [mg/cm2] / 1000
    pos_total_coat_g = pos_active_area_cm2 * pos.total_loading_mg_cm2 / 1000.0
    pos_active_g = pos_active_area_cm2 * pos.active_loading_mg_cm2 / 1000.0
    pos_inactive_solids_g = pos_total_coat_g - pos_active_g

    neg_total_coat_g = neg_coated_area_cm2 * neg.total_loading_mg_cm2 / 1000.0
    neg_active_g = neg_coated_area_cm2 * neg.active_loading_mg_cm2 / 1000.0
    neg_inactive_solids_g = neg_total_coat_g - neg_active_g

    waste_area_cm2 = max(0.0, neg_coated_area_cm2 - neg_active_area_cm2)
    neg_waste_outer_coatings_g = waste_area_cm2 * neg.total_loading_mg_cm2 / 1000.0

    # Foil masses [g] = area [cm2] * thickness [cm] * density [g/cm3]
    pos_foil_vol_cm3 = pos_foil_area_cm2 * (pos.foil_thickness_um * 1e-4)
    neg_foil_vol_cm3 = neg_foil_area_cm2 * (neg.foil_thickness_um * 1e-4)
    pos_foil_g = pos_foil_vol_cm3 * chemistry.positive.foil.density_g_cm3
    neg_foil_g = neg_foil_vol_cm3 * chemistry.negative.foil.density_g_cm3

    # Coating volumes [cm3]
    pos_coat_vol_cm3 = pos_active_area_cm2 * (pos.coating_thickness_um * 1e-4)
    neg_coat_vol_cm3 = neg_coated_area_cm2 * (neg.coating_thickness_um * 1e-4)
    neg_waste_outer_vol_cm3 = waste_area_cm2 * (neg.coating_thickness_um * 1e-4)

    # Separator volume [cm3] and mass [g]
    sep_vol_cm3 = separator_area_cm2 * (chemistry.separator.thickness_um * 1e-4)
    sep_g = sep_vol_cm3 * chemistry.separator.apparent_density_g_cm3

    # Pore volume & liquid electrolyte wetting [cm3, g]
    pore_vol_cm3 = (
        pos_coat_vol_cm3 * pos.porosity_0_soc
        + neg_coat_vol_cm3 * neg.porosity_0_soc
        + sep_vol_cm3 * chemistry.separator.porosity
    )
    el_vol_cm3 = pore_vol_cm3 * chemistry.electrolyte.excess_wetting_factor
    el_g = el_vol_cm3 * chemistry.electrolyte.density_g_cm3

    return CellMassVolumeBreakdown(
        pos_active_g=pos_active_g,
        pos_inactive_solids_g=pos_inactive_solids_g,
        pos_foil_g=pos_foil_g,
        neg_active_g=neg_active_g,
        neg_inactive_solids_g=neg_inactive_solids_g,
        neg_foil_g=neg_foil_g,
        neg_waste_outer_coatings_g=neg_waste_outer_coatings_g,
        separator_g=sep_g,
        electrolyte_g=el_g,
        casing_and_hardware_g=casing_and_hardware_g,
        pos_coating_volume_cm3=pos_coat_vol_cm3,
        neg_coating_volume_cm3=neg_coat_vol_cm3,
        neg_waste_outer_volume_cm3=neg_waste_outer_vol_cm3,
        foils_volume_cm3=pos_foil_vol_cm3 + neg_foil_vol_cm3,
        separator_volume_cm3=sep_vol_cm3,
        electrolyte_volume_cm3=el_vol_cm3,
        pore_volume_cm3=pore_vol_cm3,
    )


def assemble_result(
    *,
    chemistry: CellChemistry,
    balanced: BalancedElectrodePair,
    form_factor: FormFactor,
    solve_mode: SolveMode,
    outer_dimensions_mm: dict[str, float],
    outer_volume_bol_l: float,
    outer_volume_expanded_l: float,
    cell_expansion_frac: float,
    pos_active_area_cm2: float,
    neg_active_area_cm2: float,
    neg_coated_area_cm2: float,
    separator_area_cm2: float,
    pos_foil_area_cm2: float,
    neg_foil_area_cm2: float,
    geometry_metrics: dict[str, float | int | bool],
    breakdown: CellMassVolumeBreakdown,
) -> CellDesignResult:
    avg_v = chemistry.voltage_profile.average_voltage_v
    capacity_ah = pos_active_area_cm2 * balanced.positive.areal_capacity_mah_cm2 / 1000.0
    energy_wh = capacity_ah * avg_v
    total_mass_kg = breakdown.total_mass_g / 1000.0

    return CellDesignResult(
        chemistry_name=chemistry.name,
        form_factor=form_factor,
        solve_mode=solve_mode,
        voltage_profile_label=chemistry.voltage_profile.label,
        balanced=balanced,
        outer_dimensions_mm=outer_dimensions_mm,
        outer_volume_bol_l=outer_volume_bol_l,
        outer_volume_expanded_l=outer_volume_expanded_l,
        cell_expansion_frac=cell_expansion_frac,
        pos_active_area_cm2=pos_active_area_cm2,
        neg_active_area_cm2=neg_active_area_cm2,
        neg_coated_area_cm2=neg_coated_area_cm2,
        separator_area_cm2=separator_area_cm2,
        pos_foil_area_cm2=pos_foil_area_cm2,
        neg_foil_area_cm2=neg_foil_area_cm2,
        geometry_metrics=geometry_metrics,
        breakdown=breakdown,
        average_voltage_v=avg_v,
        capacity_ah=capacity_ah,
        energy_wh=energy_wh,
        total_mass_kg=total_mass_kg,
        gravimetric_energy_density_wh_kg=energy_wh / total_mass_kg,
        volumetric_energy_density_bol_wh_l=energy_wh / outer_volume_bol_l,
        volumetric_energy_density_expanded_wh_l=energy_wh / outer_volume_expanded_l,
    )
