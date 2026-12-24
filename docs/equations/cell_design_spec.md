# BatCraft Mathematical & Engineering Specification (v0.1)

**Purpose**: This specification is the single source of truth for the `batcraft.domain` Python engine. It is intentionally split into **two strictly decoupled parts**:
- **Part A (`batcraft.domain.energy`)**: 100% price-independent cell physics, geometry, and gravimetric/volumetric energy density. Always produces full results even when material prices are unavailable.
- **Part B (`batcraft.domain.cost`)**: Downstream dynamic CAM precursor pricing and full BatPaC 6.0 process-step manufacturing cost model.

Primary references:
1. **ANL BatPaC 6.0** (`BatPaC 6.0 2026-04-02.xlsm`, `BatPaC 6.0 Updates.pdf`, `Manual for BatPaC 5 - 2022-08-01.pdf`)
2. **Betz et al. (2019)**, *Adv. Energy Mater.* 9, 1803170 (*Theoretical vs. Practical Energy*)
3. **Wentker, Greenwood & Leker (2019)**, *Energies* 12(3), 504 (*Bottom-Up Cost Modeling / CellEst*)
4. **Duffner et al. (2021)**, *IJPE* 232, 107982 (*Large-Scale Automotive Battery Cell Manufacturing*)

---

## Unit Conventions (Strict SI / Battery Engineering Consistency)
All domain models encode units directly in field names (e.g., `_um`, `_mm`, `_cm2`, `_g_cm3`, `_mah_g`, `_mg_cm2`, `_kg`, `_l`, `_wh`, `_usd_kg`):
- Length: coating & foil thicknesses in **$\mu\text{m}$**, cell outer dimensions in **$\text{mm}$**, active areas in **$\text{cm}^2$** (or $\text{m}^2$ for BoM/plant throughput).
- Density: **$\text{g/cm}^3$** ($= \text{kg/L}$).
- Specific capacity: **$\text{mAh/g}$**; areal loading: **$\text{mg/cm}^2$**; areal capacity: **$\text{mAh/cm}^2$**.
- Energy density: **$\text{Wh/kg}$** (gravimetric) and **$\text{Wh/L}$** (volumetric).

---

## PART A: Price-Independent Cell Physics & Energy Density (`domain/energy`)

### A.1 Generalized $N$-Component Solid Electrode Formulation
To support multi-active blends (e.g., $\text{SiO}_x$ + Graphite, NMC + LFP) and future **Solid-State Batteries** (adding solid electrolytes / catholytes or extra binders/additives), each electrode $e \in \{\text{pos}, \text{neg}\}$ is defined by an ordered tuple of $N \ge 1$ solid components:
$$\{(r_i, w_i, \rho_i, q_i, \alpha_i)\}_{i=1}^{N}$$
where $r_i \in \{\text{active}, \text{conductive}, \text{binder}, \text{solid\_electrolyte}, \text{additive}\}$, mass fractions satisfy $\sum_{i=1}^{N} w_i = 1$ (within $10^{-6}$ tolerance), $\rho_i > 0$ is true density ($\text{g/cm}^3$), $q_i \ge 0$ is practical specific capacity ($\text{mAh/g}$, nonzero only for `active` roles), and $\alpha_i$ is optional crystal volume expansion fraction at 100% SOC (e.g., `-0.05` for NMC811, `+0.10` for Graphite in BatPaC 6.0).

1. **Generalized Solid Composite True Density** ($\text{g/cm}^3$):
   $$\rho_{\text{solid},e} = \left( \sum_{i=1}^{N} \frac{w_{i,e}}{\rho_{i,e}} \right)^{-1}$$
2. **Total Active Mass Fraction & Composite Active Specific Capacity**:
   $$w_{\text{act},e} = \sum_{i \in \text{active}} w_{i,e}, \qquad q_{\text{act},e} = \frac{\sum_{i \in \text{active}} w_{i,e}\, q_{i,e}}{w_{\text{act},e}}$$
3. **Calendered Coating Bulk Density** ($\text{g/cm}^3$, given coating porosity $\varepsilon_e \in [0, 0.8)$):
   $$\rho_{\text{coat},e} = \rho_{\text{solid},e} (1 - \varepsilon_e)$$
4. **Single-Side Coating Thickness & Areal Loading Equivalence** (user may specify **either** positive single-side thickness $t_{\text{coat,pos}}$ [$\mu\text{m}$] **or** positive active areal loading $m''_{\text{act,pos}}$ [$\text{mg/cm}^2$] or areal capacity $Q''_{\text{pos}}$ [$\text{mAh/cm}^2$]):
   $$m''_{\text{tot},e}\;[\text{mg/cm}^2] = \rho_{\text{coat},e} \cdot t_{\text{coat},e}\;[\mu\text{m}] \cdot 0.1$$
   $$m''_{\text{act},e} = w_{\text{act},e} \cdot m''_{\text{tot},e}, \qquad Q''_{e}\;[\text{mAh/cm}^2] = \frac{m''_{\text{act},e} \cdot q_{\text{act},e}}{1000}$$

### A.2 Negative-to-Positive (N/P) Balancing
Given positive areal capacity $Q''_{\text{pos}}$ and target N/P ratio (BatPaC 6.0 default: $\text{N/P} = 1.05$ for graphite energy couples):
$$Q''_{\text{neg}} = \text{N/P} \cdot Q''_{\text{pos}}$$
$$m''_{\text{act,neg}} = \frac{1000 \cdot Q''_{\text{neg}}}{q_{\text{act,neg}}}, \qquad m''_{\text{tot,neg}} = \frac{m''_{\text{act,neg}}}{w_{\text{act,neg}}}, \qquad t_{\text{coat,neg}}\;[\mu\text{m}] = \frac{m''_{\text{tot,neg}}}{0.1 \cdot \rho_{\text{coat,neg}}}$$

> **BatPaC 6.0 Spot-Check (`NMC811-G Energy`)**:
> Positive: $96\%$ NMC811 ($4.65\;\text{g/cm}^3$, $213.6\;\text{mAh/g}$), $2\%$ carbon ($1.825$), $2\%$ binder ($1.77$), $\varepsilon = 27\%$.
> $\rho_{\text{solid,pos}} = (0.96/4.65 + 0.02/1.825 + 0.02/1.77)^{-1} = 4.37235\;\text{g/cm}^3$ — **matches BatPaC 6.0 `Battery Design` R328 (`4.372350`) to 6 significant digits!**
> At $t_{\text{coat,pos}} = 92.496\;\mu\text{m}$: $m''_{\text{tot,pos}} = 29.523\;\text{mg/cm}^2$, $Q''_{\text{pos}} = 6.0539\;\text{mAh/cm}^2$ — **exact match to `golden_nmc811_pouch.json`!**

### A.3 Repeating Bicell Stack Unit & Active-Material Swelling
One repeating double-sided unit (1 double-sided cathode + 1 double-sided anode + 2 separator sheets):
$$t_{\text{cat,ds}} = 2 t_{\text{coat,pos}} + t_{\text{Al}}, \qquad t_{\text{an,ds}} = 2 t_{\text{coat,neg}} + t_{\text{Cu}}$$
$$t_{\text{unit}} = t_{\text{cat,ds}} + t_{\text{an,ds}} + 2 t_{\text{sep}}$$
(BatPaC 6.0 defaults: $t_{\text{Al}} = 10\;\mu\text{m}$, $t_{\text{Cu}} = 6\;\mu\text{m}$, $t_{\text{sep}} = 15\;\mu\text{m}$.)

**Reversible Cell Swelling (BatPaC 6.0 constant-void-volume swelling rule)**:
Each electrode coating's solid equivalent thickness expands by its weighted active-material expansion $\Delta V_{\text{act},e}$ at 100% SOC (up to a critical minimum porosity floor $\varepsilon_{\text{crit}} = 20\%$, beyond which expansion occurs at constant void fraction), yielding both **unexpanded (BOL / 0% SOC)** and **expanded (100% SOC)** cell thickness and volume!

### A.4 Form-Factor Geometry Solvers (Dual Mode: Geometry-Constrained & Target-Capacity)

All three form factors implement a unified Python `Protocol` (`CellGeometrySolver`):

#### 1. Pouch Cell (Stacked Double-Sided Sheets)
- **Overhangs** (BatPaC 6.0 defaults): Anode width & length overhang $\Delta_{\text{neg}} = 2.0\;\text{mm}$ over cathode; Separator width overhang $\Delta W_{\text{sep}} = 2.0\;\text{mm}$ and length overhang $\Delta L_{\text{sep}} = 4.0\;\text{mm}$ over cathode.
- **Outer Envelope vs. Internal Stack**:
  - Pouch laminate foil thickness $t_{\text{pouch}}$ (default $150\;\mu\text{m}$ PET-Al-PP per side, density $\approx 1.8\text{--}2.0\;\text{g/cm}^3$), side/top seal flange margins, tab extensions, and stack packing factor $\eta_{\text{pack}}$ (BatPaC 6.0 default: `0.97` = 97% stack packing efficiency).
  - **Geometry-Constrained Mode**: Given outer $(L_{\text{out}}, W_{\text{out}}, T_{\text{out}})$, subtract housing/flange allowances to get positive sheet $(L_{\text{pos}}, W_{\text{pos}})$ and internal stack thickness $T_{\text{stack}}$, then solve integer double-sided cathode sheet count:
    $$N_{\text{cat}} = \left\lfloor \frac{\eta_{\text{pack}} \cdot T_{\text{stack}} - (t_{\text{an,outer}} + t_{\text{sep}})}{t_{\text{unit}}} \right\rfloor, \qquad N_{\text{an}} = N_{\text{cat}} + 1$$
    By default, the $N_{\text{an}}$ anode sheets are **all double-sided coated** (`outer_anodes_double_sided = True`): the 2 outermost anode faces do **not** face a cathode (zero contribution to cell capacity/energy), **but they ARE included in anode mass, volume, pore electrolyte, and BoM/cost** as inactive/excess material. (An optional toggle sets outer anodes to single-side coated if needed.)
  - **Target-Capacity Mode**: Given $Q_{\text{target}}$ (Ah) and $(L_{\text{pos}}, W_{\text{pos}})$, solve $N_{\text{cat}} = \lceil Q_{\text{target}} \cdot 1000 / (2 \cdot L_{\text{pos}} W_{\text{pos}} \cdot Q''_{\text{pos}}) \rceil$ and compute resulting $T_{\text{out}}$.
- **Total Active vs. Coated Areas**:
  $$A_{\text{pos,active}} = A_{\text{pos,coated}} = 2 N_{\text{cat}} (L_{\text{pos}} W_{\text{pos}})$$
  $$A_{\text{neg,active}} = 2 N_{\text{cat}} (L_{\text{neg}} W_{\text{neg}}), \qquad A_{\text{neg,coated}} = \begin{cases} 2 (N_{\text{cat}} + 1)(L_{\text{neg}} W_{\text{neg}}) & \text{if outer double-sided (default)} \\ 2 N_{\text{cat}} (L_{\text{neg}} W_{\text{neg}}) & \text{if outer single-sided} \end{cases}$$
  (Cell capacity/energy uses $A_{\text{pos,active}}$; mass, volume, electrolyte wetting, and BoM/cost use $A_{\text{neg,coated}}$ so the 2 inactive outer anode coatings are accurately penalized!)

#### 2. Prismatic Hard-Can Cell (Stacked or Flat-Wound)
- Rigid aluminum can wall thickness $t_{\text{wall}}$ (default $0.5\text{--}0.8\;\text{mm}$), base $t_{\text{base}}$, top lid + terminal/vent headspace $H_{\text{head}}$ (default $6\text{--}10\;\text{mm}$), internal insulating wrap/clearance $\delta_{\text{ins}}$.
- Internal cavity $(L_{\text{in}}, W_{\text{in}}, H_{\text{in}})$ holds $N_{\text{stacks}}$ electrode stacks (or flat-wound jellyrolls).
- **Can & Lid Mass**: Exact geometric aluminum shell volume $\times \rho_{\text{Al}}$ ($2.70\;\text{g/cm}^3$) + terminal/vent/insulator mass allowance.
- **Target-Capacity Mode**: Solves required cell thickness $T_{\text{out}}$ (or $N_{\text{cat}}$) for a given can footprint $(L_{\text{out}}, H_{\text{out}})$ and $Q_{\text{target}}$.

#### 3. Cylindrical Cell (18650, 21700, 4680, Custom — Archimedean Spiral)
- Outer diameter $D_{\text{out}}$, outer height $H_{\text{out}}$, can wall thickness $t_{\text{wall}}$ (e.g., $0.20\;\text{mm}$ for 18650/21700 steel, $0.50\;\text{mm}$ for 4680 steel), mandrel core radius $r_{\text{in}}$ (e.g., $1.5\text{--}3.0\;\text{mm}$), inner radial clearance $\delta_r$, top crimp/CID + bottom headspace $H_{\text{head}}$ (reduced for **tabless 4680** vs. conventional tabbed!).
- Inner available winding radius: $r_{\text{out}} = D_{\text{out}}/2 - t_{\text{wall}} - \delta_r$.
- **Archimedean Spiral Jellyroll Length**:
  $$L_{\text{jr}} = \frac{\pi}{t_{\text{unit}}} \left( r_{\text{out}}^2 - r_{\text{in}}^2 \right)$$
  (with positive strip width $W_{\text{pos}} = H_{\text{out}} - H_{\text{head}} - \Delta_{\text{neg}} - \Delta_{\text{sep}}$; anode and separator strips wider by their overhangs!).
- **Target-Capacity Mode**: Given $D_{\text{out}}$ and $Q_{\text{target}}$, solves required $H_{\text{out}}$ (or given $H_{\text{out}}$, solves required $D_{\text{out}}$).
- **Casing Mass**: Cylindrical shell + bottom + top cap/CID/insulator mass from exact can alloy density (nickel-plated steel $7.85\;\text{g/cm}^3$ or Al $2.70\;\text{g/cm}^3$).

### A.5 Electrolyte Wetting, Mass/Volume Roll-Up & Energy Density
- **Total Internal Pore Volume**:
  $$V_{\text{pore}} = V_{\text{coat,pos}}\varepsilon_{\text{pos}} + V_{\text{coat,neg}}\varepsilon_{\text{neg}} + V_{\text{sep}}\varepsilon_{\text{sep}}$$
- **Electrolyte Volume & Mass** (excess wetting factor $f_{\text{exc}}$, default `1.20`–`1.40`; liquid electrolyte density $\rho_{\text{el}} = 1.20\;\text{g/cm}^3$ in BatPaC 6.0):
  $$V_{\text{el}} = f_{\text{exc}} \cdot V_{\text{pore}}, \qquad m_{\text{el}} = V_{\text{el}} \cdot \rho_{\text{el}}$$
  *(Future SSB note: if $\varepsilon_e = 0$ and separator is a dense solid electrolyte with $\varepsilon_{\text{sep}} = 0$, $V_{\text{pore}} = 0 \implies m_{\text{el}} = 0$ automatically!)*
- **Cell Capacity, Energy & Practical Densities**:
  $$Q_{\text{cell}}\;[\text{Ah}] = \frac{A_{\text{pos,coated}} \cdot Q''_{\text{pos}}}{1000}, \qquad E_{\text{cell}}\;[\text{Wh}] = Q_{\text{cell}} \cdot U_{\text{avg}}$$
  where $U_{\text{avg}}$ comes from a pluggable **`VoltageProfile` strategy**:
  - **v1 (Default)**: BatPaC 6.0's **integral average OCV (10%–90% SOC)** (`3.7634 V` for NMC811-G) or user-supplied nominal voltage / full-cell OCV curve.
  - **Future Extension (`TimeSeriesVoltageProfile` & Half-Cell Pairing)**: Accept lab cycler **time-series `(t, I, V)`** data (single-rate or quasi-OCV GITT/C/20) for either full cells or separate cathode/anode half-cells:
    - Coulomb counting: $q(t) = \int_0^t |I(\tau)|\,d\tau$ (mapping time $\rightarrow$ specific capacity $\text{mAh/g}$ or SOC $x$).
    - Direct discharge energy integration: $E = \int_0^T V(t)\,|I(t)|\,dt$, yielding effective average voltage $U_{\text{avg}} = E / Q$.
    - Half-cell reconstruction: align cathode and anode curves by capacity/N/P balancing to compute $U_{\text{cell}}(x) = U_{\text{pos}}(x_{\text{pos}}(x)) - U_{\text{neg}}(x_{\text{neg}}(x))$ and integrate for $E_{\text{cell}}$.
  $$E_m = \frac{E_{\text{cell}}}{m_{\text{cell,total}}}\;\left[\frac{\text{Wh}}{\text{kg}}\right], \qquad E_V = \frac{E_{\text{cell}}}{V_{\text{cell,out}}}\;\left[\frac{\text{Wh}}{\text{L}}\right]$$

---

## PART B: Downstream Dynamic CAM Pricing & BatPaC 6.0 Cost Model (`domain/cost`)

> **Decoupling Guarantee**: `domain/cost` consumes an immutable `CellDesignResult` from Part A + a `CostContext` (prices + plant parameters). If any required material price is `None`, it returns a structured `CostAssessment(status="missing_prices", missing_items=[...])` while Part A's energy density results remain 100% intact.

### B.1 Precursor-to-CAM Pricing (BatPaC 6.0 `Tool-CAM Cost` — Verified Exact)
Given precursor prices $P_k(t)$ (\$/kg) at historical date $t$, precursor molar mass $M_k$ (g/mol), target element atoms per precursor molecule $n_k$, and CAM elemental molar ratio $\nu_k$ per mole of CAM (molar mass $M_{\text{CAM}}$):
1. **Cost per mole of target element contained**:
   $$c_{\text{mol},k}(t) = \frac{P_k(t) \cdot M_k}{1000 \cdot n_k}$$
2. **Total battery material cost per kg of CAM**:
   $$C_{\text{CAM,mat}}(t) = \frac{1000}{M_{\text{CAM}}} \sum_k \nu_k \cdot c_{\text{mol},k}(t)$$
3. **Final CAM Price (\$/kg)** (verified exact against BatPaC 6.0 `Tool-CAM Cost` rows 24, 28, 30, 31, 34):
   $$P_{\text{CAM}}(t) = C_{\text{CAM,mat}}(t) \cdot (1 + m_{\text{margin/loss}}) + C_{\text{CAM,mfg}}$$
   *(Defaults from BatPaC 6.0: $C_{\text{CAM,mfg}} = \$7.20/\text{kg}$ NMC-like, $\$5.00/\text{kg}$ LFP, $\$6.00/\text{kg}$ LMFP; $m_{\text{margin/loss}} = 5\%$.)*

### B.2 Yield-Adjusted Bill of Materials (BatPaC 6.0 `Cost Input`)
For each accepted cell shipped from the plant, material purchased accounts for both **process material yield** $Y_m$ (dry electrode `94.1%`, Al/Cu foils `88.3%`, separator `99.0%`, electrolyte `99.0%`) and **final cell formation yield** $Y_{\text{cell}}$ (`95.0%`):
$$m_{\text{purchased},m} = \frac{m_{\text{in\_cell},m}}{Y_m \cdot Y_{\text{cell}}}$$
- **Binder Solvent (NMP / Water)**: Slurry solvent mass calculated from BatPaC 6.0 solvent-to-binder mass ratios (`16:1` for NMP on positive PVDF, `40:1` for Water on negative CMC/SBR); net NMP purchased reflects **99.5% NMP recovery**, while 100% of evaporated solvent drives dryer heat & NMP recovery equipment sizing!
- **Purchased Cell Hardware** (tabs/terminals + container):
  $$C_{\text{hw}} = m_{\text{hw}} \cdot P_{\text{hw,kg}} + C_{\text{plus,0}} \left( \frac{N_{\text{cells,yr}}}{N_{\text{cells,0}}} \right)^{p_{\text{hw}} - 1}$$
  *(where $p_{\text{hw}} = 0.85$ in BatPaC 6.0).*

### B.3 Step-by-Step Factory Scaling Model (25 Cell-Level Steps, 50 GWh/yr Baseline)
For target annual plant production (e.g., $2\text{--}100\;\text{GWh/yr}$), compute annual throughput drivers $R_{1,s}$ (slurry L/yr, electrode $\text{m}^2$/yr, yield-adjusted cells/yr, NMP evaporated kg/yr, dry room $\text{m}^2$, cell energy kWh/yr, total operating power kW) relative to BatPaC 6.0's official **50 GWh/yr baseline plant** $R_{0,s}$ (`Cost Input` R346–R363).

For every cell manufacturing step $s \in \{1 \dots 25\}$ (Mixing, Coating/Drying, Calendering, Notching, Vacuum Drying, Dry-Room Slitting, Cell Stacking/Winding, Welding, X-Ray, Enclosure Insertion, Filling & Sealing, Dry Room Airlock, Formation Cycling & Aging, Warehouse, NMP Recovery, Scrap Recycle, QC Lab, Dry Room HVAC, Process Cooling, Other Building Systems):
$$X_s = X_{0,s} \left( \frac{R_{1,s}}{R_{0,s}} \right)^{p_{X,s}} \cdot f_{\text{cap},s}$$
where $X \in \{\text{Labor (hr/yr)}, \text{Equipment CapEx (M\$)}, \text{Plant Area (m}^2\text{)}, \text{Operating Power (kW)}\}$, and $f_{\text{cap},s} = (Q_{\text{cell}} / 68\;\text{Ah})^{p_{Q,s}}$ applies the BatPaC cell-capacity adjustment on stacking ($p_Q = 0.95$) and formation ($p_Q = 0.30$).

### B.4 Financial & Overhead Roll-Up to Cell Factory Gate Price (\$/cell & \$/kWh)
Using BatPaC 6.0's exact financial rates (`Cost Input` R90–R121):
1. **Direct Variable Costs**: Materials + Cell Hardware + Direct Labor ($\text{hrs} \times \$35/\text{hr}$) + Step Energy ($\text{kW} \times 320\;\text{days} \times 24\;\text{hr} \times \$0.04/\text{kWh}$) + Variable Overhead ($40\%\;\text{Labor} + 2\%\;\text{Fixed CapEx}$).
2. **Capital Investment**: Equipment CapEx + Building & Land ($\text{Area} \times \$1000/\text{m}^2$) + Indirect Costs ($15\%$) + Launch Costs ($5\%\;\text{Mat} + 10\%\;\text{Labor/Energy/VarOH}$) + Working Capital ($15\%\;\text{Variable Cost}$).
3. **Fixed & Financial Expenses**: Straight-line Depreciation (10 yr mfg equip, 15 yr bldg equip, 20 yr land/bldg) + G&A ($25\%\;(\text{Labor}+\text{VarOH}) + 0.75\%\;\text{Fixed Cap}$) + R&D ($35\%\;\text{Depreciation}$) + Financing ($0.75\%\;\text{Total Capital}$).
4. **Cell Factory Gate Price**:
   $$C_{\text{cell,gate}} = \left(\text{Total Mfg Cost} + \underbrace{5\% \cdot \text{Investment}}_{\text{Cell Profit}}\right) \cdot \underbrace{(1 + 0.056)}_{\text{Cell Warranty}}$$

---

## Phase 0 Domain Audit — Signed Off Decisions

All 4 checklist items are now locked in:
1. **Electrode Balancing & First-Cycle Loss (ICE)**: **Approved** — keep BatPaC 6.0's post-formation N/P ratio (`1.05` default) as the baseline, and expose an optional `ice` (first-cycle coulombic efficiency) parameter for Si-heavy anodes.
2. **Pouch Outer Anodes**: **Corrected & Locked In** — the 2 outermost anode faces are **inactive** (do not contribute to capacity/energy), **but their coating mass, volume, pore electrolyte, and cost ARE counted** as inactive/excess material (`outer_anodes_double_sided = True` default).
3. **Volumetric Energy Density Basis**: **Approved** — report **both** BOL unexpanded Wh/L and expanded (100% SOC) Wh/L, using expanded Wh/L as the primary BatPaC-comparable metric.
4. **Form-Factor Cost Adjustments**: **Approved** — keep the BatPaC 6.0 process-step structure with format-appropriate can/lid hardware costs and editable winding vs. stacking process multipliers.
5. **Future Extensions Planned**:
   - **Half-cell OCV/SOC reconstruction** via a pluggable `VoltageProfile` strategy.
   - **Optimization & Parametric Sweep Engine** (`batcraft.domain.optimization`) for 1–2 parameter target optimization (energy density or cost) and up to 3-parameter sweeps.
