"""Generalized N-component electrode formulation, N/P balancing, and swelling calculations.

Equations match BatPaC 6.0 (Battery Design) and Betz et al. (2019), generalized to an arbitrary
number of solid components so Solid-State Battery solid electrolytes & blends plug in cleanly.
"""

from __future__ import annotations

from batcraft.domain.energy.models import (
    BalancedElectrodePair,
    CellChemistry,
    ComponentRole,
    ElectrodeFormulation,
    ElectrodeLayerMetrics,
    PositiveLoadingInput,
)


def solid_true_density_g_cm3(electrode: ElectrodeFormulation) -> float:
    """rho_solid = (sum_i w_i / rho_i)^(-1)  [g/cm3]."""
    inv_rho = sum(c.mass_fraction / c.density_g_cm3 for c in electrode.components)
    return 1.0 / inv_rho


def active_mass_fraction(electrode: ElectrodeFormulation) -> float:
    """Total mass fraction of all ACTIVE-role components."""
    return sum(c.mass_fraction for c in electrode.components if c.role == ComponentRole.ACTIVE)


def composite_active_specific_capacity_mah_g(electrode: ElectrodeFormulation) -> float:
    """Mass-weighted practical specific capacity across all ACTIVE components [mAh/g]."""
    w_act = active_mass_fraction(electrode)
    weighted = sum(
        c.mass_fraction * c.specific_capacity_mah_g
        for c in electrode.components
        if c.role == ComponentRole.ACTIVE
    )
    return weighted / w_act


def effective_expansion_fraction(electrode: ElectrodeFormulation) -> float:
    """Volume-fraction-weighted expansion of solid components at 100% SOC.

    Matches BatPaC 6.0 Battery Design R310-R331 where expansion applies to active material
    scaled by its share of solid volume.
    """
    rho_solid = solid_true_density_g_cm3(electrode)
    return sum(
        (c.mass_fraction / c.density_g_cm3) * rho_solid * c.expansion_at_100_soc_frac
        for c in electrode.components
        if c.role == ComponentRole.ACTIVE
    )


def _compute_swelling_um(
    coating_thickness_um: float,
    porosity_0: float,
    critical_min_porosity: float,
    solid_expansion_frac: float,
) -> tuple[float, float]:
    """Compute BatPaC 6.0 reversible coating expansion (um) and porosity at 100% SOC.

    Rule:
    - During initial expansion (or contraction), pore void volume stays constant until porosity
      hits `critical_min_porosity` (default 20%).
    - Any further expansion beyond that point occurs at constant void fraction.
    """
    if coating_thickness_um <= 0 or solid_expansion_frac == 0.0:
        return 0.0, porosity_0

    void_0_um = coating_thickness_um * porosity_0
    solid_0_um = coating_thickness_um * (1.0 - porosity_0)
    solid_final_um = solid_0_um * (1.0 + solid_expansion_frac)

    if solid_expansion_frac < 0.0:
        # Contraction (e.g., NMC811 -5%): keep void volume constant (matches BatPaC R331).
        expansion_um = solid_final_um - solid_0_um
        final_thickness_um = max(coating_thickness_um + expansion_um, 1e-9)
        return expansion_um, void_0_um / final_thickness_um

    # Expansion (e.g., Graphite +10%): check whether void_0 hits critical porosity floor.
    delta_solid_um = solid_final_um - solid_0_um
    t_const_void_um = coating_thickness_um + delta_solid_um
    eps_const_void = void_0_um / t_const_void_um

    if eps_const_void >= critical_min_porosity:
        return delta_solid_um, eps_const_void

    # Transition to constant critical porosity beyond the floor.
    solid_at_crit_um = void_0_um * (1.0 - critical_min_porosity) / critical_min_porosity
    t_phase1_um = solid_at_crit_um + void_0_um
    t_phase2_um = solid_final_um / (1.0 - critical_min_porosity)
    total_expansion_um = (t_phase1_um - coating_thickness_um) + (t_phase2_um - t_phase1_um)
    return total_expansion_um, critical_min_porosity


def _build_layer_metrics(
    electrode: ElectrodeFormulation,
    coating_thickness_um: float,
) -> ElectrodeLayerMetrics:
    rho_solid = solid_true_density_g_cm3(electrode)
    rho_coat = rho_solid * (1.0 - electrode.porosity)
    w_act = active_mass_fraction(electrode)
    q_act = composite_active_specific_capacity_mah_g(electrode)

    # 1 g/cm3 * 1 um = 0.1 mg/cm2
    total_loading_mg_cm2 = rho_coat * coating_thickness_um * 0.1
    active_loading_mg_cm2 = total_loading_mg_cm2 * w_act
    areal_capacity_mah_cm2 = active_loading_mg_cm2 * q_act / 1000.0

    exp_frac = effective_expansion_fraction(electrode)
    expansion_um, porosity_100 = _compute_swelling_um(
        coating_thickness_um=coating_thickness_um,
        porosity_0=electrode.porosity,
        critical_min_porosity=electrode.critical_min_porosity,
        solid_expansion_frac=exp_frac,
    )

    return ElectrodeLayerMetrics(
        name=electrode.name,
        solid_true_density_g_cm3=rho_solid,
        coating_bulk_density_g_cm3=rho_coat,
        active_mass_fraction=w_act,
        active_specific_capacity_mah_g=q_act,
        coating_thickness_um=coating_thickness_um,
        total_loading_mg_cm2=total_loading_mg_cm2,
        active_loading_mg_cm2=active_loading_mg_cm2,
        areal_capacity_mah_cm2=areal_capacity_mah_cm2,
        porosity_0_soc=electrode.porosity,
        porosity_100_soc=porosity_100,
        expansion_um=expansion_um,
        foil_thickness_um=electrode.foil.thickness_um,
        double_sided_thickness_um=2.0 * coating_thickness_um + electrode.foil.thickness_um,
    )


def balance_electrodes(
    chemistry: CellChemistry,
    pos_input: PositiveLoadingInput,
) -> BalancedElectrodePair:
    """Resolve positive and N/P-balanced negative single-side electrode metrics."""
    pos_rho_solid = solid_true_density_g_cm3(chemistry.positive)
    pos_rho_coat = pos_rho_solid * (1.0 - chemistry.positive.porosity)
    pos_w_act = active_mass_fraction(chemistry.positive)
    pos_q_act = composite_active_specific_capacity_mah_g(chemistry.positive)

    if pos_input.coating_thickness_um is not None:
        pos_t_um = pos_input.coating_thickness_um
    elif pos_input.active_loading_mg_cm2 is not None:
        total_loading = pos_input.active_loading_mg_cm2 / pos_w_act
        pos_t_um = total_loading / (0.1 * pos_rho_coat)
    else:
        assert pos_input.areal_capacity_mah_cm2 is not None
        active_loading = pos_input.areal_capacity_mah_cm2 * 1000.0 / pos_q_act
        total_loading = active_loading / pos_w_act
        pos_t_um = total_loading / (0.1 * pos_rho_coat)

    pos_metrics = _build_layer_metrics(chemistry.positive, pos_t_um)

    # Effective N/P ratio accounts for optional negative first-cycle coulombic efficiency.
    effective_np = chemistry.np_ratio_post_formation
    if chemistry.negative_ice is not None:
        effective_np = chemistry.np_ratio_post_formation / chemistry.negative_ice

    neg_areal_cap_req = effective_np * pos_metrics.areal_capacity_mah_cm2
    neg_rho_solid = solid_true_density_g_cm3(chemistry.negative)
    neg_rho_coat = neg_rho_solid * (1.0 - chemistry.negative.porosity)
    neg_w_act = active_mass_fraction(chemistry.negative)
    neg_q_act = composite_active_specific_capacity_mah_g(chemistry.negative)

    neg_active_loading = neg_areal_cap_req * 1000.0 / neg_q_act
    neg_total_loading = neg_active_loading / neg_w_act
    neg_t_um = neg_total_loading / (0.1 * neg_rho_coat)
    neg_metrics = _build_layer_metrics(chemistry.negative, neg_t_um)

    sep_t_um = chemistry.separator.thickness_um
    unit_bol_um = (
        pos_metrics.double_sided_thickness_um
        + neg_metrics.double_sided_thickness_um
        + 2.0 * sep_t_um
    )
    unit_exp_um = unit_bol_um + 2.0 * pos_metrics.expansion_um + 2.0 * neg_metrics.expansion_um
    unit_exp_frac = max(0.0, (unit_exp_um - unit_bol_um) / unit_bol_um)

    return BalancedElectrodePair(
        positive=pos_metrics,
        negative=neg_metrics,
        separator_thickness_um=sep_t_um,
        unit_stack_thickness_bol_um=unit_bol_um,
        unit_stack_thickness_expanded_um=unit_exp_um,
        unit_expansion_frac=unit_exp_frac,
        effective_np_ratio=effective_np,
    )
