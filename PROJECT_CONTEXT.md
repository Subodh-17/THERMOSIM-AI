# PROJECT CONTEXT — THERMOSIM AI

**Project:** Independently developed Physics-Informed Neural Network (PINN) workbench for transient heat-transfer simulation and temperature prediction  
**Application Name:** THERMOSIM AI  
**Workspace:** `<repo>/`  
**Live (`$0/month`):** Frontend `https://thermosim-ai.vercel.app` · API `https://thermosim-cloud-api-4dkc.onrender.com` · GPU worker `rtx5070-laptop-01` (outbound-only, Ed25519-signed). The experimental 1D XPINN/cPINN prototype is not exposed in the UI or API.  
**Requirements baseline:** [requirements traceability matrix](docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md) (original requirement set, kept for traceability)

---

## 1. Core Mission
Build a scientifically accurate, modular Physics-Informed Neural Network (PINN) software application that predicts spatial-temporal temperature distributions and heat propagation using heat conduction equations, material properties ($k, \rho, c_p, \alpha$), thermal boundary conditions (Dirichlet, Neumann, Robin), and energy conservation principles—accelerated via parallel computing (CPU multithreading/multiprocessing + CUDA GPU) and benchmarked against sequential baselines and analytical/numerical reference solutions.

---

## 2. Hard Invariants & Engineering Standards
1. **Original requirements document:** kept locally, unmodified, and not published in the repository.
2. **MUST-HAVE vs GOOD-TO-HAVE Separation:** Preserve the distinction recorded in the [requirements traceability matrix](docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md).
3. **Engine Independence:** The scientific computing core (`thermosim`) must remain completely decoupled from FastAPI HTTP layers and React UI state.
4. **Evidence-Only Reporting:** Never fabricate equations, citations, accuracy numbers, or speedup results. Every claim requires reproducible test/benchmark output.
5. **No Premature Complexity:** Avoid PostgreSQL, MLflow, or distributed microservices unless concretely justified later.
6. **Python Environment Discipline:** Global `python` on PATH points to Miniconda `base` (Python 3.14, missing Torch/SciPy); CUDA PyTorch `2.14.0+cu130` lives in Python 3.11 (`<user-home>\AppData\Local\Programs\Python\Python311\python.exe`). Implementation must isolate dependencies in a project `.venv` pinned to Python 3.11.

---

## 3. Repository Map (Planned & Initialized)

- [README.md](README.md) — Project overview and documentation index
- [PROGRESS.md](PROGRESS.md) — Milestone tracker and current phase state
- [DECISIONS.md](DECISIONS.md) — Architecture & engineering decision log (ADRs)
- `docs/` — [GETTING_STARTED.md](docs/GETTING_STARTED.md), [TECH_STACK.md](docs/TECH_STACK.md), [PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md)
- `docs/requirements/` — [requirements traceability matrix](docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md)
- `docs/architecture/` — [TECHNOLOGY_ASSESSMENT.md](docs/architecture/TECHNOLOGY_ASSESSMENT.md), [SYSTEM_ARCHITECTURE.md](docs/architecture/SYSTEM_ARCHITECTURE.md)
- `docs/validation/` — [VALIDATION_PLAN.md](docs/validation/VALIDATION_PLAN.md)
- `research/` — [RESEARCH_PLAN.md](research/RESEARCH_PLAN.md), [MATHEMATICAL_RISK_REGISTER.md](research/MATHEMATICAL_RISK_REGISTER.md)
- `src/thermosim/` — Scientific core (`physics/`, `reference/`, `pinn/`, `parallel/`, `backend/`)
- `frontend/` — React 19 + TypeScript + Vite 6 + Tailwind CSS 4 + Plotly.js interactive web workbench
- `experiments/` — Canonical training configs/checkpoints (`pinn/`) and ADR-021 parallel benchmark outputs (`benchmarks/`)
- `tests/` — 300 Python automated tests (full suite green excl. `test_network_separated_pg_e2e.py`) + 72 frontend Vitest tests across physics, solvers, PINNs, experimental XPINN/cPINN prototype, parallel backends, FastAPI/hybrid backends, storage quota/deletion, full-stack, accessibility, and Playwright E2E
- `reports/` — Phase 1 through TASK 024 audit, benchmark, visual QA, history migration, reconciliation, and final verification deliverables
