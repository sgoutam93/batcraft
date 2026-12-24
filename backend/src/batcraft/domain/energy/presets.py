"""Pre-built physical chemistry presets (zero pricing data — pure physics)."""

from __future__ import annotations

from batcraft.domain.energy.models import (
    CellChemistry,
    ComponentRole,
    ElectrodeComponent,
    ElectrodeFormulation,
    ElectrolyteSpec,
    FoilSpec,
    SeparatorSpec,
)
from batcraft.domain.energy.voltage import ConstantVoltageProfile, TabulatedOCVProfile

AL_FOIL_10UM = FoilSpec(material="Aluminum", thickness_um=10.0, density_g_cm3=2.70)
CU_FOIL_6UM = FoilSpec(material="Copper", thickness_um=6.0, density_g_cm3=8.96)
STD_SEPARATOR_15UM = SeparatorSpec(thickness_um=15.0, porosity=0.50, apparent_density_g_cm3=0.473)
STD_ELECTROLYTE = ElectrolyteSpec(density_g_cm3=1.20, excess_wetting_factor=1.30)


def nmc811_graphite_batpac6() -> CellChemistry:
    """Exact BatPaC 6.0 NMC811-G (Energy) physical parameters."""
    pos = ElectrodeFormulation(
        name="NMC811",
        components=(
            ElectrodeComponent("NMC811", ComponentRole.ACTIVE, 0.96, 4.65, 213.6, -0.05),
            ElectrodeComponent("CarbonBlack", ComponentRole.CONDUCTIVE, 0.02, 1.825),
            ElectrodeComponent("PVDF", ComponentRole.BINDER, 0.02, 1.77),
        ),
        porosity=0.27,
        foil=AL_FOIL_10UM,
        solvent_name="NMP",
    )
    neg = ElectrodeFormulation(
        name="Graphite",
        components=(
            ElectrodeComponent("Graphite", ComponentRole.ACTIVE, 0.98, 2.24, 360.4, 0.10),
            ElectrodeComponent("CMC/SBR", ComponentRole.BINDER, 0.02, 1.10),
        ),
        porosity=0.25,
        foil=CU_FOIL_6UM,
        solvent_name="Water",
    )
    ocv = TabulatedOCVProfile(
        points=(
            (0.0, 3.000000),
            (0.1, 3.479336),
            (0.2, 3.556137),
            (0.3, 3.617432),
            (0.4, 3.657865),
            (0.5, 3.713205),
            (0.6, 3.809467),
            (0.7, 3.916383),
            (0.8, 4.031719),
            (0.9, 4.131059),
            (1.0, 4.250000),
        ),
        soc_min=0.10,
        soc_max=0.90,
        source_label="batpac6_nmc811_g_ocv_10_90",
    )
    return CellChemistry(
        name="NMC811-G (Energy)",
        positive=pos,
        negative=neg,
        separator=STD_SEPARATOR_15UM,
        electrolyte=STD_ELECTROLYTE,
        voltage_profile=ocv,
        np_ratio_post_formation=1.05,
    )


def lfp_graphite_energy() -> CellChemistry:
    """Typical high-energy LFP-G cell chemistry (zero price dependencies)."""
    pos = ElectrodeFormulation(
        name="LFP",
        components=(
            ElectrodeComponent("LFP", ComponentRole.ACTIVE, 0.96, 3.60, 160.0, 0.0),
            ElectrodeComponent("CarbonBlack", ComponentRole.CONDUCTIVE, 0.02, 1.825),
            ElectrodeComponent("PVDF", ComponentRole.BINDER, 0.02, 1.77),
        ),
        porosity=0.28,
        foil=AL_FOIL_10UM,
        solvent_name="NMP",
    )
    neg = ElectrodeFormulation(
        name="Graphite",
        components=(
            ElectrodeComponent("Graphite", ComponentRole.ACTIVE, 0.96, 2.24, 355.0, 0.10),
            ElectrodeComponent("CarbonBlack", ComponentRole.CONDUCTIVE, 0.01, 1.95),
            ElectrodeComponent("CMC/SBR", ComponentRole.BINDER, 0.03, 1.10),
        ),
        porosity=0.25,
        foil=CU_FOIL_6UM,
        solvent_name="Water",
    )
    return CellChemistry(
        name="LFP-G (Energy)",
        positive=pos,
        negative=neg,
        separator=STD_SEPARATOR_15UM,
        electrolyte=STD_ELECTROLYTE,
        voltage_profile=ConstantVoltageProfile(3.25, "lfp_nominal_3.25v"),
        np_ratio_post_formation=1.08,
    )
