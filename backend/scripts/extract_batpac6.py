"""Extract structured baseline parameters and golden-master fixtures from ANL BatPaC 6.0.

Usage:
    cd backend && uv run python scripts/extract_batpac6.py

Reads the local gitignored workbook:
    ../BatPac-Shared/BatPaC 6.0 2026-04-02.xlsm

Writes deterministic, human-readable JSON artifacts to:
    backend/data/batpac6/
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKBOOK_PATH = REPO_ROOT / "BatPac-Shared" / "BatPaC 6.0 2026-04-02.xlsm"
OUTPUT_DIR = REPO_ROOT / "backend" / "data" / "batpac6"


def _num(val: Any) -> float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    return None


def _str(val: Any) -> str | None:
    if val is None:
        return None
    text = str(val).strip()
    return text if text else None


def extract_cam_precursors(ws: Worksheet) -> dict[str, Any]:
    """Extract precursors, CAM molar ratios, conversion baselines, and expected $/kg."""
    rows = list(ws.iter_rows(min_row=1, max_row=35, max_col=26, values_only=True))

    precursors: list[dict[str, Any]] = []
    for r_idx in range(11, 21):  # Excel rows 12..21
        row = rows[r_idx]
        name = _str(row[1])
        if not name:
            continue
        precursors.append(
            {
                "row_excel": r_idx + 1,
                "name": name,
                "element": _str(row[2]),
                "purity": _str(row[3]),
                "default_cost_usd_per_kg": _num(row[4]),
                "molar_mass_g_per_mol": _num(row[7]),
                "atoms_of_element": _num(row[8]),
                "usd_per_mol_metal": _num(row[9]),
                "usd_per_kg_metal": _num(row[10]),
            }
        )

    cams: list[dict[str, Any]] = []
    header_row = rows[8]  # Excel row 9: CAM abbreviations (cols 14..26 -> idx 13..25)
    molar_mass_row = rows[9]  # Excel row 10
    mat_cost_row = rows[23]  # Excel row 24
    mfg_class_row = rows[25]  # Excel row 26
    baseline_mfg_row = rows[27]  # Excel row 28
    margin_pct_row = rows[29]  # Excel row 30
    margin_usd_row = rows[30]  # Excel row 31
    total_cost_row = rows[33]  # Excel row 34

    for c_idx in range(13, 26):
        abbrev = _str(header_row[c_idx])
        if not abbrev:
            continue
        molar_ratios: dict[str, float] = {}
        for p_offset, prec in enumerate(precursors):
            ratio = _num(rows[11 + p_offset][c_idx])
            if ratio and ratio > 0:
                molar_ratios[prec["name"]] = ratio

        cams.append(
            {
                "code": abbrev,
                "molar_mass_g_per_mol": _num(molar_mass_row[c_idx]),
                "precursor_molar_ratios": molar_ratios,
                "mfg_class": _str(mfg_class_row[c_idx]),
                "baseline_mfg_cost_usd_per_kg": _num(baseline_mfg_row[c_idx]),
                "margin_and_loss_fraction": _num(margin_pct_row[c_idx]),
                "expected_material_cost_usd_per_kg": _num(mat_cost_row[c_idx]),
                "expected_margin_usd_per_kg": _num(margin_usd_row[c_idx]),
                "expected_total_cost_usd_per_kg": _num(total_cost_row[c_idx]),
            }
        )

    return {
        "source": "BatPaC 6.0 (2026-04-02) - Tool-CAM Cost",
        "precursors": precursors,
        "cathode_active_materials": cams,
    }


def extract_chemistries(ws: Worksheet) -> dict[str, Any]:
    """Extract all chemistry couples from the Chem sheet (5-column blocks from col K)."""
    max_col = ws.max_column or 300
    rows = list(ws.iter_rows(min_row=1, max_row=125, max_col=max_col, values_only=True))

    couples: list[dict[str, Any]] = []
    # Blocks start at col 11 (0-based idx 10) where row 1 == 'Chemistry'
    r1 = rows[0]
    for c_idx in range(10, len(r1) - 1):
        if _str(r1[c_idx]) != "Chemistry":
            continue
        system_id = _str(r1[c_idx + 1])
        if not system_id:
            continue
        val_col = c_idx + 1

        def g(excel_row: int, col: int = val_col) -> Any:
            return rows[excel_row - 1][col]

        ocv_curve: dict[str, float] = {}
        for soc, excel_row in zip(range(0, 101, 10), range(100, 111), strict=True):
            v = _num(g(excel_row))
            if v is not None:
                ocv_curve[str(soc)] = v

        couples.append(
            {
                "system_id": system_id,
                "batpac_id": _num(r1[c_idx + 3]) if c_idx + 3 < len(r1) else None,
                "is_uncommercialized_flag": "*" in system_id,
                "positive_electrode": {
                    "active_material": _str(g(7)),
                    "specific_capacity_mah_per_g": _num(g(8)),
                    "active_wt_pct": _num(g(11)),
                    "carbon_wt_pct": _num(g(12)),
                    "binder_wt_pct": _num(g(13)),
                    "solvent": _str(g(14)),
                    "active_density_g_per_cm3": _num(g(17)),
                    "carbon_density_g_per_cm3": _num(g(18)),
                    "binder_density_g_per_cm3": _num(g(19)),
                    "solvent_density_g_per_cm3": _num(g(20)),
                    "expansion_at_100_soc_pct": _num(g(22)),
                    "porosity_pct": _num(g(25)),
                    "foil_material": _str(g(33)),
                    "foil_thickness_um": _num(g(34)),
                },
                "negative_electrode": {
                    "active_material": _str(g(38)),
                    "np_ratio_after_formation": _num(g(39)),
                    "specific_capacity_mah_per_g": _num(g(40)),
                    "active_wt_pct": _num(g(43)),
                    "carbon_wt_pct": _num(g(44)),
                    "binder_wt_pct": _num(g(45)),
                    "solvent": _str(g(46)),
                    "active_density_g_per_cm3": _num(g(49)),
                    "carbon_density_g_per_cm3": _num(g(50)),
                    "binder_density_g_per_cm3": _num(g(51)),
                    "solvent_density_g_per_cm3": _num(g(52)),
                    "expansion_at_100_soc_pct": _num(g(54)),
                    "porosity_pct": _num(g(57)),
                    "foil_material": _str(g(63)),
                    "foil_thickness_um": _num(g(64)),
                },
                "separator": {
                    "thickness_um": _num(g(67)),
                    "porosity_pct": _num(g(68)),
                    "density_g_per_cm3": _num(g(69)),
                },
                "electrolyte": {
                    "density_g_per_cm3": _num(g(72)),
                    "li_concentration_g_per_l": _num(g(73)),
                },
                "electrochemistry": {
                    "max_charging_current_density_ma_per_cm2": _num(g(97)),
                    "ocv_curve_v": ocv_curve,
                    "integral_avg_ocv_10_90_v": _num(g(112)),
                },
            }
        )

    return {
        "source": "BatPaC 6.0 (2026-04-02) - Chem",
        "couple_count": len(couples),
        "couples": couples,
    }


@dataclass(frozen=True)
class ProcessStepSpec:
    code: str
    name: str
    section: str
    driver_metric: str
    labor_row: int
    capex_row: int
    area_row: int
    power_row: int
    extra_power_row: int | None = None
    in_dry_room: bool = False


CELL_PROCESS_STEPS: tuple[ProcessStepSpec, ...] = (
    ProcessStepSpec(
        "mixing_pos",
        "Positive Materials Preparation & Mixing",
        "electrode_processing",
        "positive_slurry_l_yr",
        139,
        140,
        141,
        142,
    ),
    ProcessStepSpec(
        "mixing_neg",
        "Negative Materials Preparation & Mixing",
        "electrode_processing",
        "negative_slurry_l_yr",
        146,
        147,
        148,
        149,
    ),
    ProcessStepSpec(
        "coating_pos",
        "Positive Electrode Coating & Drying",
        "electrode_processing",
        "positive_electrode_area_m2_yr",
        155,
        156,
        157,
        158,
        extra_power_row=159,
    ),
    ProcessStepSpec(
        "coating_neg",
        "Negative Electrode Coating & Drying",
        "electrode_processing",
        "negative_electrode_area_m2_yr",
        164,
        165,
        166,
        167,
        extra_power_row=168,
    ),
    ProcessStepSpec(
        "calendering_pos",
        "Positive Electrode Calendering",
        "electrode_processing",
        "positive_electrode_area_m2_yr",
        173,
        174,
        175,
        176,
    ),
    ProcessStepSpec(
        "calendering_neg",
        "Negative Electrode Calendering",
        "electrode_processing",
        "negative_electrode_area_m2_yr",
        180,
        181,
        182,
        183,
    ),
    ProcessStepSpec(
        "notching_pos",
        "Positive Electrode Notching",
        "electrode_processing",
        "positive_electrode_area_m2_yr",
        188,
        189,
        190,
        191,
    ),
    ProcessStepSpec(
        "notching_neg",
        "Negative Electrode Notching",
        "electrode_processing",
        "negative_electrode_area_m2_yr",
        195,
        196,
        197,
        198,
    ),
    ProcessStepSpec(
        "vacuum_drying_pos",
        "Positive Electrode Vacuum Drying",
        "electrode_processing",
        "positive_electrode_area_m2_yr",
        203,
        204,
        205,
        206,
    ),
    ProcessStepSpec(
        "vacuum_drying_neg",
        "Negative Electrode Vacuum Drying",
        "electrode_processing",
        "negative_electrode_area_m2_yr",
        210,
        211,
        212,
        213,
    ),
    ProcessStepSpec(
        "slitting_dry_room",
        "Electrode Slitting (Positive & Negative)",
        "cell_assembly_dry_room",
        "total_electrode_area_m2_yr",
        218,
        219,
        220,
        221,
        in_dry_room=True,
    ),
    ProcessStepSpec(
        "cell_stacking",
        "Cell Stacking / Winding",
        "cell_assembly_dry_room",
        "cells_yield_adjusted_yr",
        226,
        227,
        228,
        229,
        in_dry_room=True,
    ),
    ProcessStepSpec(
        "current_collector_welding",
        "Current Collector Welding",
        "cell_assembly_dry_room",
        "cells_yield_adjusted_yr",
        233,
        234,
        235,
        236,
        in_dry_room=True,
    ),
    ProcessStepSpec(
        "xray_inspection",
        "X-Ray Inspection",
        "cell_assembly_dry_room",
        "cells_yield_adjusted_yr",
        240,
        241,
        242,
        243,
        in_dry_room=True,
    ),
    ProcessStepSpec(
        "enclosure_insertion",
        "Inserting Cell in Container",
        "cell_assembly_dry_room",
        "cells_yield_adjusted_yr",
        247,
        248,
        249,
        250,
        in_dry_room=True,
    ),
    ProcessStepSpec(
        "electrolyte_filling_sealing",
        "Electrolyte Filling & Cell Sealing",
        "cell_assembly_dry_room",
        "cells_yield_adjusted_yr",
        254,
        255,
        256,
        257,
        in_dry_room=True,
    ),
    ProcessStepSpec(
        "dry_room_airlock",
        "Dry Room Airlock & Control System",
        "cell_assembly_dry_room",
        "max_cells_or_area_ratio",
        261,
        262,
        263,
        264,
        in_dry_room=True,
    ),
    ProcessStepSpec(
        "formation_cycling",
        "Formation Cycling, Aging & Testing",
        "formation_finishing",
        "cells_yield_adjusted_yr",
        270,
        271,
        272,
        273,
    ),
    ProcessStepSpec(
        "cell_warehouse",
        "Cell Warehouse & Storage",
        "warehouse",
        "cell_energy_kwh_yr",
        295,
        296,
        297,
        298,
    ),
    ProcessStepSpec(
        "solvent_recovery",
        "NMP Solvent Recovery",
        "building_support",
        "positive_solvent_evaporated_kg_yr",
        303,
        304,
        305,
        306,
    ),
    ProcessStepSpec(
        "scrap_recycle",
        "Rejected Cell & Scrap Recycle",
        "building_support",
        "cells_yield_adjusted_yr",
        310,
        311,
        312,
        313,
    ),
    ProcessStepSpec(
        "control_laboratory",
        "Quality Control Laboratory",
        "building_support",
        "cell_energy_kwh_yr",
        317,
        318,
        319,
        320,
    ),
    ProcessStepSpec(
        "dry_room_building_additions",
        "Dry Room HVAC & Building Additions",
        "building_systems",
        "dry_room_area_m2",
        325,
        326,
        327,
        328,
    ),
    ProcessStepSpec(
        "cooling_system_building",
        "Plant Process Cooling System",
        "building_systems",
        "process_operating_power_kw",
        333,
        334,
        335,
        336,
    ),
    ProcessStepSpec(
        "other_building_systems_cells",
        "Other Building Systems (Cells)",
        "building_systems",
        "cell_energy_kwh_yr",
        340,
        341,
        342,
        343,
    ),
)


def extract_cost_baseline(ws: Worksheet) -> dict[str, Any]:
    """Extract yields, default unit prices, financial rates, R0 rates, and process steps."""
    rows = list(ws.iter_rows(min_row=1, max_row=370, max_col=12, values_only=True))

    def cell(excel_row: int, excel_col: int) -> Any:
        return rows[excel_row - 1][excel_col - 1]

    steps: list[dict[str, Any]] = []
    for s in CELL_PROCESS_STEPS:
        entry: dict[str, Any] = {
            "code": s.code,
            "name": s.name,
            "section": s.section,
            "driver_metric": s.driver_metric,
            "in_dry_room": s.in_dry_room,
            "labor0_hrs_yr": _num(cell(s.labor_row, 6)),
            "p_labor": _num(cell(s.labor_row, 7)),
            "capex0_musd": _num(cell(s.capex_row, 6)),
            "p_capex": _num(cell(s.capex_row, 7)),
            "area0_m2": _num(cell(s.area_row, 6)),
            "p_area": _num(cell(s.area_row, 7)),
            "power0_kw": _num(cell(s.power_row, 6)),
            "p_power": _num(cell(s.power_row, 7)),
        }
        if s.extra_power_row is not None:
            entry["air_heating_power0_kw"] = _num(cell(s.extra_power_row, 6))
        steps.append(entry)

    return {
        "source": "BatPaC 6.0 (2026-04-02) - Cost Input",
        "yields_pct": {
            "final_cell_yield": _num(cell(9, 3)),
            "positive_electrode_dry": {
                "effective": _num(cell(12, 7)),
                "mixing": _num(cell(12, 8)),
                "coating": _num(cell(12, 9)),
                "slitting": _num(cell(12, 10)),
                "stacking": _num(cell(12, 11)),
            },
            "negative_electrode_dry": {
                "effective": _num(cell(13, 7)),
                "mixing": _num(cell(13, 8)),
                "coating": _num(cell(13, 9)),
                "slitting": _num(cell(13, 10)),
                "stacking": _num(cell(13, 11)),
            },
            "positive_foil": {
                "effective": _num(cell(14, 7)),
                "coating": _num(cell(14, 9)),
                "slitting": _num(cell(14, 10)),
                "stacking": _num(cell(14, 11)),
            },
            "negative_foil": {
                "effective": _num(cell(15, 7)),
                "coating": _num(cell(15, 9)),
                "slitting": _num(cell(15, 10)),
                "stacking": _num(cell(15, 11)),
            },
            "separator": {"effective": _num(cell(16, 7)), "stacking": _num(cell(16, 11))},
            "electrolyte": {"effective": _num(cell(17, 7)), "filling": _num(cell(17, 12))},
            "nmp_solvent_recovery": _num(cell(18, 7)),
        },
        "default_material_prices": {
            "pos_active_usd_per_kg": _num(cell(24, 6)),
            "pos_carbon_usd_per_kg": _num(cell(25, 6)),
            "pos_binder_usd_per_kg": _num(cell(26, 6)),
            "pos_solvent_nmp_usd_per_kg": _num(cell(27, 6)),
            "neg_active_usd_per_kg": _num(cell(30, 6)),
            "neg_carbon_usd_per_kg": _num(cell(31, 6)),
            "neg_binder_usd_per_kg": _num(cell(32, 6)),
            "neg_solvent_water_usd_per_kg": _num(cell(33, 6)),
            "pos_foil_al_usd_per_m2": _num(cell(36, 6)),
            "neg_foil_cu_usd_per_m2": _num(cell(37, 6)),
            "separator_usd_per_m2": _num(cell(38, 6)),
            "electrolyte_usd_per_l": _num(cell(39, 6)),
        },
        "cell_purchased_hardware": {
            "positive_terminal": {
                "material": _str(cell(45, 5)),
                "cost_per_mass_usd_per_kg": _num(cell(45, 6)),
                "plus_cost_per_cell_usd": _num(cell(45, 7)),
            },
            "negative_terminal": {
                "material": _str(cell(46, 5)),
                "cost_per_mass_usd_per_kg": _num(cell(46, 6)),
                "plus_cost_per_cell_usd": _num(cell(46, 7)),
            },
            "cell_container": {
                "material": _str(cell(47, 5)),
                "cost_per_mass_usd_per_kg": _num(cell(47, 6)),
                "plus_cost_per_cell_usd": _num(cell(47, 7)),
            },
            "plus_cost_scale_exponent_p": _num(cell(49, 7)),
        },
        "financial_rates": {
            "operating_days_per_year": _num(cell(90, 6)),
            "land_and_building_usd_per_m2": _num(cell(93, 6)),
            "indirect_costs_pct_of_capex_land_bldg": _num(cell(94, 6)),
            "launch_pct_materials": _num(cell(96, 6)),
            "launch_pct_labor_energy_var_oh": _num(cell(97, 6)),
            "working_capital_pct_var_cost": _num(cell(98, 6)),
            "direct_labor_usd_per_hr": _num(cell(102, 6)),
            "energy_usd_per_kwh": _num(cell(103, 6)),
            "var_overhead_pct_labor": _num(cell(105, 6)),
            "var_overhead_pct_fixed_cap": _num(cell(106, 6)),
            "ga_pct_labor_plus_var_oh": _num(cell(110, 6)),
            "ga_pct_fixed_cap": _num(cell(111, 6)),
            "rd_pct_depreciation": _num(cell(112, 6)),
            "equipment_lifetime_yr": _num(cell(114, 6)),
            "building_equipment_lifetime_yr": _num(cell(115, 6)),
            "building_land_lifetime_yr": _num(cell(117, 6)),
            "depreciation_building_pct": _num(cell(118, 6)),
            "financing_pct_total_capital": _num(cell(119, 6)),
            "cell_profit_pct_investment": _num(cell(120, 6)),
            "cell_warranty_pct_added": _num(cell(121, 6)),
        },
        "baseline_plant_r0": {
            "operating_days_per_year": _num(cell(346, 6)),
            "shifts_per_day": _num(cell(347, 6)),
            "annual_8h_shifts": _num(cell(348, 6)),
            "cell_energy_kwh_yr": _num(cell(354, 6)),
            "cells_accepted_yr": _num(cell(355, 6)),
            "cells_yield_adjusted_yr": _num(cell(356, 6)),
            "positive_electrode_area_m2_yr": _num(cell(357, 6)),
            "negative_electrode_area_m2_yr": _num(cell(358, 6)),
            "positive_slurry_l_yr": _num(cell(359, 6)),
            "negative_slurry_l_yr": _num(cell(360, 6)),
            "positive_solvent_evaporated_kg_yr": _num(cell(361, 6)),
            "negative_solvent_evaporated_kg_yr": _num(cell(362, 6)),
            "dry_room_area_m2": _num(cell(363, 6)),
            "process_operating_power_kw": _num(cell(332, 6)),
            "baseline_cell_capacity_ah": _num(cell(225, 6)),
            "stacking_capacity_exponent_p": _num(cell(225, 7)),
            "formation_capacity_exponent_p": _num(cell(269, 7)),
        },
        "cell_process_steps": steps,
    }


def extract_golden_nmc811_pouch(
    ws_summary: Worksheet, ws_design: Worksheet, ws_mfg: Worksheet
) -> dict[str, Any]:
    """Extract BatPaC 6.0 default Battery 1 (EV NMC811-G Energy pouch cell) golden master."""
    s_rows = list(ws_summary.iter_rows(min_row=1, max_row=210, max_col=8, values_only=True))
    d_rows = list(ws_design.iter_rows(min_row=1, max_row=375, max_col=8, values_only=True))
    m_rows = list(ws_mfg.iter_rows(min_row=1, max_row=140, max_col=8, values_only=True))

    def s(row: int) -> float | None:
        return _num(s_rows[row - 1][6])

    def d(row: int) -> float | None:
        return _num(d_rows[row - 1][6])

    def m(row: int) -> float | None:
        return _num(m_rows[row - 1][6])

    return {
        "source": "BatPaC 6.0 (2026-04-02) - Default Battery 1: EV NMC811-G (Energy)",
        "chemistry_system_id": "NMC811-G (Energy)",
        "form_factor": "pouch",
        "plant_scale_gwh_yr": s(135),
        "accepted_cells_per_year": s(139),
        "cell_metrics": {
            "average_ocv_v": s(98),
            "nominal_operating_voltage_v": s(99),
            "capacity_ah": s(100),
            "total_energy_kwh": s(101),
            "length_mm": s(107),
            "width_mm": s(108),
            "thickness_expanded_mm": s(109),
            "thickness_unexpanded_mm": d(368),
            "cell_expansion_fraction": d(369),
            "volume_l": s(110),
            "mass_kg": s(112),
            "volumetric_energy_density_wh_per_l": s(116),
            "gravimetric_energy_density_wh_per_kg": s(117),
            "pos_coating_thickness_um": s(123),
            "neg_coating_thickness_um": s(124),
            "pos_areal_capacity_mah_per_cm2": s(125),
            "neg_areal_capacity_mah_per_cm2": s(126),
            "pos_mass_loading_mg_per_cm2": d(288),
            "neg_mass_loading_mg_per_cm2": d(289),
            "pos_area_cm2": d(297),
            "neg_area_cm2": d(298),
            "bicell_layers_approx": s(202),
            "neg_overhang_mm": d(358),
            "sep_width_overhang_mm": d(359),
            "sep_length_overhang_mm": d(360),
        },
        "yield_adjusted_materials_per_accepted_cell": {
            "pos_active_g": m(46),
            "pos_carbon_g": m(47),
            "pos_binder_g": m(48),
            "pos_solvent_nmp_g": m(49),
            "neg_active_g": m(53),
            "neg_carbon_g": m(54),
            "neg_binder_g": m(55),
            "neg_solvent_water_g": m(56),
            "pos_foil_m2": m(65),
            "neg_foil_m2": m(66),
            "separator_m2": m(67),
            "electrolyte_l": m(68),
        },
        "cell_cost": {
            "usd_per_cell": s(171),
            "usd_per_kwh": s(174),
            "usd_per_kwh_useable": s(175),
        },
    }


def main() -> None:
    if not WORKBOOK_PATH.exists():
        raise FileNotFoundError(f"BatPaC 6.0 workbook not found at: {WORKBOOK_PATH}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(WORKBOOK_PATH, data_only=True, read_only=True)

    outputs: dict[str, dict[str, Any]] = {
        "cam_precursors.json": extract_cam_precursors(wb["Tool-CAM Cost"]),
        "chemistries.json": extract_chemistries(wb["Chem"]),
        "cost_baseline.json": extract_cost_baseline(wb["Cost Input"]),
        "golden_nmc811_pouch.json": extract_golden_nmc811_pouch(
            wb["Summary of Results"], wb["Battery Design"], wb["Manufacturing Costs"]
        ),
    }

    for filename, payload in outputs.items():
        target = OUTPUT_DIR / filename
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {target.relative_to(REPO_ROOT)}")

    print(
        f"Summary: {len(outputs['cam_precursors.json']['precursors'])} precursors, "
        f"{len(outputs['cam_precursors.json']['cathode_active_materials'])} CAMs, "
        f"{outputs['chemistries.json']['couple_count']} chemistry couples, "
        f"{len(outputs['cost_baseline.json']['cell_process_steps'])} cell process steps."
    )


if __name__ == "__main__":
    main()
