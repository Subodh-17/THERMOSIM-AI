# PROJECT CONTEXT — THERMOSIM AI

**Project:** WCE Hackathon 2027 — Problem Statement 3 (*AI-Based Prediction of Heat Transfer and Temperature Distribution*)  
**Application Name:** THERMOSIM AI  
**Workspace:** `F:\wce 2027 thermosim AI\`  
**Source of Truth:** [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf)

---

## 1. Core Mission
Build a scientifically accurate, modular Physics-Informed Neural Network (PINN) software application that predicts spatial-temporal temperature distributions and heat propagation using heat conduction equations, material properties ($k, \rho, c_p, \alpha$), thermal boundary conditions (Dirichlet, Neumann, Robin), and energy conservation principles—accelerated via parallel computing (CPU multithreading/multiprocessing + CUDA GPU) and benchmarked against sequential baselines and analytical/numerical reference solutions.

---

## 2. Hard Invariants & Engineering Standards
1. **Organizer PDF Supremacy:** `WCE_Hackathon_2027_PS3.pdf` must never be modified, renamed, overwritten, or diluted.
2. **MUST-HAVE vs GOOD-TO-HAVE Separation:** Always preserve the PDF's exact distinction between MUST-HAVE and GOOD-TO-HAVE requirements ([PS3_REQUIREMENTS_TRACEABILITY.md](file:///F:/wce%202027%20thermosim%20AI/docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md)).
3. **Engine Independence:** The scientific computing core (`thermosim`) must remain completely decoupled from FastAPI HTTP layers and React UI state.
4. **Evidence-Only Reporting:** Never fabricate equations, citations, accuracy numbers, or speedup results. Every claim requires reproducible test/benchmark output.
5. **No Premature Complexity:** Avoid PostgreSQL, MLflow, or distributed microservices unless concretely justified later.
6. **Python Environment Discipline:** Global `python` on PATH points to Miniconda `base` (Python 3.14, missing Torch/SciPy); CUDA PyTorch `2.14.0+cu130` lives in Python 3.11 (`C:\Users\Subodh\AppData\Local\Programs\Python\Python311\python.exe`). Implementation must isolate dependencies in a project `.venv` pinned to Python 3.11.

---

## 3. Repository Map (Planned & Initialized)

- [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) — Original organizer problem statement (read-only)
- [README.md](file:///F:/wce%202027%20thermosim%20AI/README.md) — Project overview and documentation index
- [PROGRESS.md](file:///F:/wce%202027%20thermosim%20AI/PROGRESS.md) — Milestone tracker and current phase state
- [DECISIONS.md](file:///F:/wce%202027%20thermosim%20AI/DECISIONS.md) — Architecture & engineering decision log (ADRs)
- [TASK_PROMPT.md](file:///F:/wce%202027%20thermosim%20AI/TASK_PROMPT.md) — Current task charter and next-milestone handoff
- `docs/requirements/` — [PS3_REQUIREMENTS_TRACEABILITY.md](file:///F:/wce%202027%20thermosim%20AI/docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md)
- `docs/architecture/` — [TECHNOLOGY_ASSESSMENT.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/TECHNOLOGY_ASSESSMENT.md), [SYSTEM_ARCHITECTURE.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/SYSTEM_ARCHITECTURE.md), [AI_TOOL_COORDINATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/AI_TOOL_COORDINATION.md)
- `docs/validation/` — [VALIDATION_PLAN.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/VALIDATION_PLAN.md)
- `research/` — [RESEARCH_PLAN.md](file:///F:/wce%202027%20thermosim%20AI/research/RESEARCH_PLAN.md), [MATHEMATICAL_RISK_REGISTER.md](file:///F:/wce%202027%20thermosim%20AI/research/MATHEMATICAL_RISK_REGISTER.md)
- `src/thermosim/` — Scientific core (`physics/`, `reference/`, `pinn/`, `parallel/`, `backend/`)
- `frontend/` — React 19 + TypeScript + Vite 6 + Tailwind CSS 4 + Plotly.js interactive web workbench
- `experiments/` — Canonical training configs/checkpoints (`pinn/`) and ADR-021 parallel benchmark outputs (`benchmarks/`)
- `tests/` — 79 automated tests across physics, solvers, PINNs, parallel backends, FastAPI backend, full-stack, and Playwright E2E
- `reports/` — Phase 1 through TASK 005D audit, benchmark, visual QA, demo runbook, and final verification deliverables
