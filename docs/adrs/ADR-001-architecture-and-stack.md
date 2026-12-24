# ADR-001: BatCraft Core Architecture, Domain Boundaries & Technology Stack

- **Status**: Accepted
- **Date**: 2026-12-23
- **Authors**: Project Owner + Senior Engineer Pair

## Context

BatCraft is a web application for Lithium-Ion battery cell design (gravimetric/volumetric energy density across cylindrical, pouch, and prismatic formats) and BatPaC 6.0-style bottom-up manufacturing cost modeling, paired with a versioned material catalog and historical commodity price tracker.

The system must satisfy four competing engineering goals:
1. **Scientific rigor & auditability**: Equations must be transparent, unit-safe, and verified within `< 1%` against Argonne's BatPaC 6.0 workbook.
2. **Future chemistry extensibility**: Later versions will support Solid-State Batteries (adding solid electrolytes/catholytes and additional solid phases) and multi-active blends (e.g., Si + Graphite) without rewriting core formulas.
3. **Graceful operation without complete market pricing**: Researchers often evaluate novel or proprietary materials whose prices are unknown. Energy density must never fail due to missing price data.
4. **Zero-cost launch with clear scaling path**: Must deploy to a custom domain on a \$0/month free tier while remaining cleanly architected for future authentication, saved workspaces, and monetization.

## Decision

1. **Clean Architecture (Hexagonal / Onion Layering)** in Python 3.12+ — organizing code into concentric layers where business/physics rules sit at the center and web/database details sit on the outside (so inner layers never depend on outer ones):
   - `batcraft.domain` contains 100% pure Python scientific and economic math with **zero imports** from FastAPI, SQLAlchemy, Pydantic, or external I/O.
   - `batcraft.application` orchestrates domain solvers and persistence ports.
   - `batcraft.infrastructure` implements PostgreSQL repositories (`SQLAlchemy 2.0` async + `Alembic`) and caching.
   - `batcraft.api` exposes versioned REST JSON endpoints (`/api/v1/...`) via `FastAPI`.
2. **Modular Domain Engines (`energy`, `cost`, `optimization`)**:
   - `domain/energy` accepts purely physical/geometric inputs (and a pluggable `VoltageProfile` strategy, ready to evolve from BatPaC's tabulated full-cell curve to future **time-series `(t, I, V)` cycler data & cathode/anode half-cell OCV reconstruction**) and produces an immutable `CellDesignResult`.
   - `domain/cost` is an optional downstream pipeline stage consuming `CellDesignResult` + pricing/plant context. If any material price is absent, it returns a structured `CostAssessment` explaining missing inputs rather than raising a fatal error.
   - `domain/optimization` (planned later phase) sits cleanly on top of `domain/energy` and optionally `domain/cost` to run **1–2 parameter target optimization** (e.g., tune electrode thickness/porosity to hit a target Wh/kg or \$/kWh) and **up to 3-parameter parametric sweeps**.
3. **Generalized $N$-Component Solid Electrode Formulation**:
   - Electrodes hold `tuple[ElectrodeComponent, ...]` instead of 3 hardcoded fields `(active, carbon, binder)`. Solid density uses $\rho_{\text{solid}} = (\sum_i w_i / \rho_i)^{-1}$, effortlessly accommodating 2–3+ extra components (e.g., solid electrolyte in SSB cathodes).
4. **Decoupled Web Stack & \$0/month Free-Tier Deployment**:
   - Backend: `FastAPI` + `PostgreSQL` (Google Cloud Run free tier + Neon/Supabase free tier).
   - Frontend: `Next.js` + TypeScript (Vercel free tier with custom domain HTTPS).
   - Local development parity via Docker Compose.
5. **Reference Data Hygiene**:
   - `BatPac-Shared/` is gitignored; `backend/scripts/extract_batpac6.py` parses `BatPaC 6.0 2026-04-02.xlsm` into versioned JSON seed catalogs and automated golden-master test fixtures.

## Consequences

- **Positive**:
  - Domain tests run in milliseconds without spinning up Docker or Postgres.
  - Adding Solid-State Batteries, half-cell OCV reconstruction, a new form factor, or the optimization/sweep engine follows the **Open/Closed Principle** (extend by adding data/strategy classes, not modifying existing formulas).
  - Energy density works for any hypothetical chemistry immediately, even before cost data exists.
- **Trade-offs**:
  - Slightly more upfront structure (separate domain `dataclass` objects vs. FastAPI Pydantic DTOs vs. SQLAlchemy ORM models — explained with examples in `docs/learning/phase-0-foundations.md`) compared to a monolithic script — deliberately chosen to teach real-world production software engineering.
