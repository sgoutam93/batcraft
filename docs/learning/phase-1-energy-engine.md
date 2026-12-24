# Phase 1 Learning Guide: Pure Python Energy Engine (`batcraft.domain.energy`)

Congratulations — **Phase 1 is green!** All unit, Hypothesis property-based, and BatPaC 6.0 golden-master tests pass in `1.63s` with **zero** web or database dependencies.

## SWE & Python Concepts We Applied

### 1. Immutable Value Objects (`@dataclass(frozen=True, slots=True)`)
- `frozen=True` prevents accidental mutation mid-calculation (once created and validated in `__post_init__`, a `CellChemistry` or `ElectrodeComponent` cannot be silently corrupted).
- `slots=True` uses less memory and catches typo bugs (e.g., `cell.capcity_ah = 5` raises an error instead of creating a phantom attribute).

### 2. Fail-Fast Validation with Domain Exceptions
Instead of letting bad inputs crash deep inside math with `ZeroDivisionError`, `__post_init__` checks physical constraints immediately and raises `DomainValidationError` or `InfeasibleGeometryError`.

### 3. Strategy Pattern with Python `Protocol`
We used `typing.Protocol` in two places:
- **`VoltageProfile`** (`voltage.py`): `ConstantVoltageProfile`, `TabulatedOCVProfile`, and `TimeSeriesVoltageProfile` (`(t, I, V)` coulomb counting & energy integration) all satisfy the same interface. Adding **half-cell OCV reconstruction** later is simply adding one new class!
- **`CellGeometrySolver`** (`geometry/`): `PouchCellSolver`, `PrismaticCellSolver`, and `CylindricalCellSolver` share one `.solve(chemistry, pos_input, target_capacity_ah=...)` contract.

### 4. Property-Based Testing with `Hypothesis`
Normal unit tests check *one* hand-picked example. **Hypothesis** (`tests/property/test_energy_invariants.py`) generates **hundreds of random valid cell designs** and verifies physical laws that must *always* hold:
- Conservation of mass (`sum(components) == total_mass`)
- Non-negativity of every component mass
- `Wh/L (BOL) >= Wh/L (expanded)`
- Increasing separator porosity monotonically increases liquid electrolyte mass

## Your Phase 1 Hands-On Challenge (Optional)
Try adding a **2-line test** in `backend/tests/unit/test_energy_geometry.py` for an **`18650`** cell (`cylindrical_preset_18650()`) using `lfp_graphite_energy()` — run `uv run pytest -v` and see how fast the pure domain test suite runs!
