"""Immutable, unit-explicit domain models for price-independent cell physics.

Key design principles:
1. Generalized N-component electrodes (ready for Solid-State Battery solid electrolytes & blends).
2. Zero dependency on pricing, plant economics, FastAPI, or SQLAlchemy.
3. Explicit unit suffixes on every physical attribute.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from batcraft.domain.energy.errors import DomainValidationError
from batcraft.domain.energy.voltage import VoltageProfile


class ComponentRole(StrEnum):
    """Physical role of a solid component within an electrode composite."""

    ACTIVE = "active"
    CONDUCTIVE = "conductive"
    BINDER = "binder"
    SOLID_ELECTROLYTE = "solid_electrolyte"
    ADDITIVE = "additive"


class FormFactor(StrEnum):
    POUCH = "pouch"
    PRISMATIC = "prismatic"
    CYLINDRICAL = "cylindrical"


class SolveMode(StrEnum):
    GEOMETRY_CONSTRAINED = "geometry_constrained"
    TARGET_CAPACITY = "target_capacity"


@dataclass(frozen=True, slots=True)
class ElectrodeComponent:
    """One solid component in an electrode coating formulation."""

    name: str
    role: ComponentRole
    mass_fraction: float  # 0 < w <= 1
    density_g_cm3: float  # true solid density > 0
    specific_capacity_mah_g: float = 0.0  # practical capacity (for ACTIVE role)
    expansion_at_100_soc_frac: float = 0.0  # e.g., -0.05 for NMC811, +0.10 for Graphite

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise DomainValidationError("Component name cannot be empty.")
        if not (0.0 <= self.mass_fraction <= 1.0):
            raise DomainValidationError(
                f"Component '{self.name}' mass_fraction must be in [0, 1], "
                f"got {self.mass_fraction}."
            )
        if self.density_g_cm3 <= 0:
            raise DomainValidationError(
                f"Component '{self.name}' density must be > 0, got {self.density_g_cm3} g/cm3."
            )
        if self.role == ComponentRole.ACTIVE and self.mass_fraction > 0:
            if self.specific_capacity_mah_g <= 0:
                raise DomainValidationError(
                    f"Active component '{self.name}' must have specific_capacity_mah_g > 0."
                )
        elif self.specific_capacity_mah_g < 0:
            raise DomainValidationError(
                f"Component '{self.name}' specific_capacity_mah_g cannot be negative."
            )


@dataclass(frozen=True, slots=True)
class FoilSpec:
    """Current collector metal foil specification."""

    material: str
    thickness_um: float
    density_g_cm3: float

    def __post_init__(self) -> None:
        if self.thickness_um <= 0:
            raise DomainValidationError(f"Foil thickness must be > 0, got {self.thickness_um} um.")
        if self.density_g_cm3 <= 0:
            raise DomainValidationError(
                f"Foil density must be > 0, got {self.density_g_cm3} g/cm3."
            )


@dataclass(frozen=True, slots=True)
class ElectrodeFormulation:
    """Generalized N-component solid electrode specification."""

    name: str
    components: tuple[ElectrodeComponent, ...]
    porosity: float  # volume fraction [0, 0.8)
    foil: FoilSpec
    critical_min_porosity: float = 0.20  # BatPaC 6.0 default for swelling transition
    solvent_name: str = "NMP"

    def __post_init__(self) -> None:
        if not self.components:
            raise DomainValidationError(f"Electrode '{self.name}' must have >= 1 component.")
        total_w = sum(c.mass_fraction for c in self.components)
        if not math.isclose(total_w, 1.0, abs_tol=1e-5):
            raise DomainValidationError(
                f"Electrode '{self.name}' component mass fractions must sum to 1.0, "
                f"got {total_w:.6f}."
            )
        active_w = sum(c.mass_fraction for c in self.components if c.role == ComponentRole.ACTIVE)
        if active_w <= 0:
            raise DomainValidationError(
                f"Electrode '{self.name}' must contain at least one active component with w > 0."
            )
        if not (0.0 <= self.porosity < 0.80):
            raise DomainValidationError(
                f"Electrode '{self.name}' porosity must be in [0, 0.80), got {self.porosity}."
            )
        if not (0.0 <= self.critical_min_porosity < 0.80):
            raise DomainValidationError("critical_min_porosity must be in [0, 0.80).")


@dataclass(frozen=True, slots=True)
class SeparatorSpec:
    """Separator membrane (or dense solid electrolyte layer when porosity=0)."""

    thickness_um: float
    porosity: float  # [0, 0.90)
    apparent_density_g_cm3: float  # bulk density of porous separator sheet (BatPaC: 0.473 g/cm3)

    def __post_init__(self) -> None:
        if self.thickness_um <= 0:
            raise DomainValidationError(
                f"Separator thickness must be > 0, got {self.thickness_um}."
            )
        if not (0.0 <= self.porosity < 0.90):
            raise DomainValidationError(
                f"Separator porosity must be in [0, 0.90), got {self.porosity}."
            )
        if self.apparent_density_g_cm3 <= 0:
            raise DomainValidationError(
                f"Separator apparent density must be > 0, got {self.apparent_density_g_cm3}."
            )


@dataclass(frozen=True, slots=True)
class ElectrolyteSpec:
    """Liquid electrolyte wetting specification (ignored when total pore volume == 0)."""

    density_g_cm3: float = 1.20  # BatPaC 6.0 default
    excess_wetting_factor: float = 1.30  # practical excess over strict pore volume (>= 1.0)

    def __post_init__(self) -> None:
        if self.density_g_cm3 <= 0:
            raise DomainValidationError(
                f"Electrolyte density must be > 0, got {self.density_g_cm3}."
            )
        if self.excess_wetting_factor < 1.0:
            raise DomainValidationError(
                f"excess_wetting_factor must be >= 1.0, got {self.excess_wetting_factor}."
            )


@dataclass(frozen=True, slots=True)
class CellChemistry:
    """Complete physical chemistry definition — zero cost/price fields."""

    name: str
    positive: ElectrodeFormulation
    negative: ElectrodeFormulation
    separator: SeparatorSpec
    electrolyte: ElectrolyteSpec
    voltage_profile: VoltageProfile
    np_ratio_post_formation: float = 1.05  # BatPaC 6.0 default for graphite energy couples
    negative_ice: float | None = None  # optional first-cycle coulombic efficiency (0, 1]

    def __post_init__(self) -> None:
        if self.np_ratio_post_formation < 1.0:
            raise DomainValidationError(
                f"N/P ratio must be >= 1.0, got {self.np_ratio_post_formation}."
            )
        if self.negative_ice is not None and not (0.0 < self.negative_ice <= 1.0):
            raise DomainValidationError(f"negative_ice must be in (0, 1], got {self.negative_ice}.")


@dataclass(frozen=True, slots=True)
class PositiveLoadingInput:
    """Specify exactly ONE of positive single-side thickness, active loading, or areal capacity."""

    coating_thickness_um: float | None = None
    active_loading_mg_cm2: float | None = None
    areal_capacity_mah_cm2: float | None = None

    def __post_init__(self) -> None:
        provided = [
            v is not None
            for v in (
                self.coating_thickness_um,
                self.active_loading_mg_cm2,
                self.areal_capacity_mah_cm2,
            )
        ]
        if sum(provided) != 1:
            raise DomainValidationError(
                "Specify exactly ONE of coating_thickness_um, active_loading_mg_cm2, "
                "or areal_capacity_mah_cm2."
            )
        for name, val in (
            ("coating_thickness_um", self.coating_thickness_um),
            ("active_loading_mg_cm2", self.active_loading_mg_cm2),
            ("areal_capacity_mah_cm2", self.areal_capacity_mah_cm2),
        ):
            if val is not None and val <= 0:
                raise DomainValidationError(f"{name} must be > 0, got {val}.")


@dataclass(frozen=True, slots=True)
class ElectrodeLayerMetrics:
    """Calculated single-side electrode coating & swelling properties."""

    name: str
    solid_true_density_g_cm3: float
    coating_bulk_density_g_cm3: float
    active_mass_fraction: float
    active_specific_capacity_mah_g: float
    coating_thickness_um: float
    total_loading_mg_cm2: float
    active_loading_mg_cm2: float
    areal_capacity_mah_cm2: float
    porosity_0_soc: float
    porosity_100_soc: float
    expansion_um: float
    foil_thickness_um: float
    double_sided_thickness_um: float


@dataclass(frozen=True, slots=True)
class BalancedElectrodePair:
    """Balanced cathode + anode + separator repeating unit stack."""

    positive: ElectrodeLayerMetrics
    negative: ElectrodeLayerMetrics
    separator_thickness_um: float
    unit_stack_thickness_bol_um: float
    unit_stack_thickness_expanded_um: float
    unit_expansion_frac: float
    effective_np_ratio: float


@dataclass(frozen=True, slots=True)
class CellMassVolumeBreakdown:
    """Exact mass (g) and volume (cm3) accounting for every cell constituent."""

    pos_active_g: float
    pos_inactive_solids_g: float
    pos_foil_g: float
    neg_active_g: float
    neg_inactive_solids_g: float
    neg_foil_g: float
    neg_waste_outer_coatings_g: float  # > 0 for double-sided outer pouch anodes
    separator_g: float
    electrolyte_g: float
    casing_and_hardware_g: float

    pos_coating_volume_cm3: float
    neg_coating_volume_cm3: float
    neg_waste_outer_volume_cm3: float
    foils_volume_cm3: float
    separator_volume_cm3: float
    electrolyte_volume_cm3: float
    pore_volume_cm3: float

    @property
    def total_mass_g(self) -> float:
        return (
            self.pos_active_g
            + self.pos_inactive_solids_g
            + self.pos_foil_g
            + self.neg_active_g
            + self.neg_inactive_solids_g
            + self.neg_foil_g
            + self.separator_g
            + self.electrolyte_g
            + self.casing_and_hardware_g
        )

    @property
    def component_mass_dict_g(self) -> dict[str, float]:
        return {
            "pos_active_g": self.pos_active_g,
            "pos_inactive_solids_g": self.pos_inactive_solids_g,
            "pos_foil_g": self.pos_foil_g,
            "neg_active_g": self.neg_active_g,
            "neg_inactive_solids_g": self.neg_inactive_solids_g,
            "neg_foil_g": self.neg_foil_g,
            "separator_g": self.separator_g,
            "electrolyte_g": self.electrolyte_g,
            "casing_and_hardware_g": self.casing_and_hardware_g,
        }


@dataclass(frozen=True, slots=True)
class CellDesignResult:
    """Complete price-independent result of a cell design calculation."""

    chemistry_name: str
    form_factor: FormFactor
    solve_mode: SolveMode
    voltage_profile_label: str

    balanced: BalancedElectrodePair

    # Geometry outputs
    outer_dimensions_mm: dict[str, float]
    outer_volume_bol_l: float
    outer_volume_expanded_l: float
    cell_expansion_frac: float

    # Areas (total across all active vs. coated faces, in cm2)
    pos_active_area_cm2: float
    neg_active_area_cm2: float
    neg_coated_area_cm2: float  # includes inactive outer pouch anode faces when double-sided
    separator_area_cm2: float
    pos_foil_area_cm2: float
    neg_foil_area_cm2: float

    # Form-factor count / spiral metrics
    geometry_metrics: dict[str, float | int | bool]

    # Mass & volume breakdown
    breakdown: CellMassVolumeBreakdown

    # Top-level electrochemical & energy-density metrics
    average_voltage_v: float
    capacity_ah: float
    energy_wh: float
    total_mass_kg: float
    gravimetric_energy_density_wh_kg: float
    volumetric_energy_density_bol_wh_l: float
    volumetric_energy_density_expanded_wh_l: float
