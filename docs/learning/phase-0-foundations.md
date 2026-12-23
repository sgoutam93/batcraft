# Phase 0 Learning Guide: Professional Python & SWE Foundations

Welcome to **Phase 0** of building **BatCraft**! Before writing physics or web code, senior engineers establish guardrails so the project stays clean, reproducible, and testable as it grows.

## 1. Why `src/` Layout + `pyproject.toml` + `uv`?
- **`src/batcraft/` layout**: Putting our package inside `src/` prevents a classic Python bug where `pytest` accidentally imports loose files from your current directory instead of the actual installed package.
- **`pyproject.toml`**: Single source of truth for dependencies, build system (`hatchling`), linter/formatter (`ruff`), strict static type checker (`mypy`), and test runner (`pytest`).
- **`uv` & `uv.lock`**: Resolves and pins exact dependency versions + cryptographic hashes so the code runs identically on your Mac, in GitHub Actions CI, and inside our Docker container on Cloud Run.

## 2. Clean Architecture & The Dependency Rule
Notice the four folders inside `backend/src/batcraft/`:
- `domain/` — **Pure Python math** (electrodes, geometry, BatPaC cost). Imports *nothing* from FastAPI or SQLAlchemy.
- `application/` — Use-cases that wire domain calculations to repositories.
- `infrastructure/` — PostgreSQL / SQLAlchemy / caching / seeders.
- `api/` — FastAPI HTTP routes & JSON validation.

> **The Dependency Rule**: Outer layers (`api`, `infrastructure`) may import inner layers (`domain`), **never the reverse**. If we ever switch from FastAPI to a CLI or move from Postgres to another store, `domain/` does not change by a single line.

## 3. Two SWE Principles You Just Applied Yourself!
1. **Open/Closed Principle (OCP)** — *"Open for extension, closed for modification."*
   By designing electrodes as a list of $N$ solid components (`active`, `conductive`, `binder`, `solid_electrolyte`, `additive`) instead of 3 fixed fields, future Solid-State Battery formulations plug in without altering the density equation.
2. **Separation of Concerns (SoC)** — Keeping `domain/energy/` completely independent of `domain/cost/` ensures missing price data never breaks physical cell modeling.

## 4. Architecture Decision Records (ADRs)
Code tells you *what* the software does; **ADRs** (`docs/adrs/`) record *why* we chose a design and what trade-offs we accepted. Six months from now, you'll thank yourself for writing `ADR-001`.

## 5. Git Hygiene
Large proprietary or third-party binaries (`BatPac-Shared/`) belong in `.gitignore`. Instead of committing a 1.6 MB Excel macro workbook to Git history, we commit a clean, auditable **extraction script** (`backend/scripts/extract_batpac6.py`) and small, human-readable JSON fixtures.
