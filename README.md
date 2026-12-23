# BatCraft

**BatCraft** is an open, engineering-grade Lithium-Ion Battery Cell Design & Cost Modeling web platform built from first principles, anchored to **Argonne National Laboratory's BatPaC 6.0** and peer-reviewed cell modeling literature (Betz et al. 2019; Wentker et al. 2019; Duffner et al. 2021).

## Core Architectural Principles

1. **Extensible $N$-Component Electrode Formulation (Open/Closed Principle)**: Electrodes are modeled as an arbitrary list of solid components (active materials, conductive carbons, binders, solid electrolytes, additives) rather than fixed 3-component fields — making the engine naturally extensible to multi-active blends (Si/Graphite) and future Solid-State Batteries.
2. **Strict Energy-vs-Cost Decoupling (Separation of Concerns)**: `batcraft.domain.energy` has zero dependency on pricing or plant economics. Even experimental chemistries without market price data return full gravimetric (Wh/kg), volumetric (Wh/L), and mass/volume breakdown results.
3. **Versioned Catalog & Reproducible Snapshots (DDIA)**: Material catalogs, plant process tables, and historical commodity prices are immutable and versioned in PostgreSQL so every shared cell design URL remains reproducible over time.

## Repository Layout

```text
├── docs/
│   ├── adrs/           # Architecture Decision Records
│   ├── equations/      # Verified physics & BatPaC 6.0 mathematical specs
│   └── learning/       # Learn-by-building curriculum notes & exercises
├── backend/            # Python 3.12+ domain engine, FastAPI, SQLAlchemy, Alembic
│   ├── scripts/        # Offline reference extraction tools (e.g., BatPaC 6.0)
│   ├── src/batcraft/   # Clean Architecture package (domain / application / infra / api)
│   └── tests/          # unit / property / golden / integration
└── frontend/           # Next.js + TypeScript UI (Phase 5)
```

## Quick Commands (Backend)

```bash
cd backend
uv sync --all-groups
uv run ruff check .
uv run mypy src
uv run pytest
```
