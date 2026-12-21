# PROJECT CONTEXT — THERMOSIM AI

**Project:** WCE Hackathon 2027 — Problem Statement 3 (*AI-Based Prediction of Heat Transfer and Temperature Distribution*)  
**Application Name:** THERMOSIM AI  
**Workspace:** `<repo>/`  
**Live Cloud Demo (`$0/mo`):** Frontend `https://thermosim-ai.vercel.app` · Backend `https://thermosim-cloud-api-4dkc.onrender.com` · Worker `rtx5070-laptop-01` (outbound-only Ed25519; `f6bda94` LIVE, Release Gate **`PASS WITH DOCUMENTED LIMITATIONS`**, `4` verified jobs / `915,204` B, `REQ-3.3-GH-01` = **`PARTIAL`** experimental 1D XPINN/cPINN not promoted to UI/API)  
**Source of Truth:** [WCE_Hackathon_2027_PS3.pdf](WCE_Hackathon_2027_PS3.pdf)

---

## 1. Core Mission
Build a scientifically accurate, modular Physics-Informed Neural Network (PINN) software application that predicts spatial-temporal temperature distributions and heat propagation using heat conduction equations, material properties ($k, \rho, c_p, \alpha$), thermal boundary conditions (Dirichlet, Neumann, Robin), and energy conservation principles—accelerated via parallel computing (CPU multithreading/multiprocessing + CUDA GPU) and benchmarked against sequential baselines and analytical/numerical reference solutions.

---

## 2. Hard Invariants & Engineering Standards
1. **Organizer PDF Supremacy:** `WCE_Hackathon_2027_PS3.pdf` must never be modified, renamed, overwritten, or diluted.
2. **MUST-HAVE vs GOOD-TO-HAVE Separation:** Always preserve the PDF's exact distinction between MUST-HAVE and GOOD-TO-HAVE requirements ([PS3_REQUIREMENTS_TRACEABILITY.md](docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md)).
3. **Engine Independence:** The scientific computing core (`thermosim`) must remain completely decoupled from FastAPI HTTP layers and React UI state.
4. **Evidence-Only Reporting:** Never fabricate equations, citations, accuracy numbers, or speedup results. Every claim requires reproducible test/benchmark output.
5. **No Premature Complexity:** Avoid PostgreSQL, MLflow, or distributed microservices unless concretely justified later.
6. **Python Environment Discipline:** Global `python` on PATH points to Miniconda `base` (Python 3.14, missing Torch/SciPy); CUDA PyTorch `2.14.0+cu130` lives in Python 3.11 (`<user-home>\AppData\Local\Programs\Python\Python311\python.exe`). Implementation must isolate dependencies in a project `.venv` pinned to Python 3.11.

---

## 3. Repository Map (Planned & Initialized)

- [WCE_Hackathon_2027_PS3.pdf](WCE_Hackathon_2027_PS3.pdf) — Original organizer problem statement (read-only)
- [README.md](README.md) — Project overview and documentation index
- [PROGRESS.md](PROGRESS.md) — Milestone tracker and current phase state
- [DECISIONS.md](DECISIONS.md) — Architecture & engineering decision log (ADRs)
- [TASK_PROMPT.md](TASK_PROMPT.md) — Current task charter and next-milestone handoff
- `docs/requirements/` — [PS3_REQUIREMENTS_TRACEABILITY.md](docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md)
- `docs/architecture/` — [TECHNOLOGY_ASSESSMENT.md](docs/architecture/TECHNOLOGY_ASSESSMENT.md), [SYSTEM_ARCHITECTURE.md](docs/architecture/SYSTEM_ARCHITECTURE.md), [AI_TOOL_COORDINATION.md](docs/architecture/AI_TOOL_COORDINATION.md)
- `docs/validation/` — [VALIDATION_PLAN.md](docs/validation/VALIDATION_PLAN.md)
- `research/` — [RESEARCH_PLAN.md](research/RESEARCH_PLAN.md), [MATHEMATICAL_RISK_REGISTER.md](research/MATHEMATICAL_RISK_REGISTER.md)
- `src/thermosim/` — Scientific core (`physics/`, `reference/`, `pinn/`, `parallel/`, `backend/`)
- `frontend/` — React 19 + TypeScript + Vite 6 + Tailwind CSS 4 + Plotly.js interactive web workbench
- `experiments/` — Canonical training configs/checkpoints (`pinn/`) and ADR-021 parallel benchmark outputs (`benchmarks/`)
- `tests/` — 300 Python automated tests (full suite green excl. `test_network_separated_pg_e2e.py`) + 72 frontend Vitest tests across physics, solvers, PINNs, experimental XPINN/cPINN prototype, parallel backends, FastAPI/hybrid backends, storage quota/deletion, full-stack, accessibility, and Playwright E2E
- `reports/` — Phase 1 through TASK 024 audit, benchmark, visual QA, history migration, reconciliation, and final verification deliverables
