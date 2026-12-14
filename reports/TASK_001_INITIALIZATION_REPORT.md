# TASK 001 — Master Project Initialization & Engineering Intelligence Report

**Project:** THERMOSIM AI (WCE Hackathon 2027 — Problem Statement 3)  
**Workspace:** `F:\wce 2027 thermosim AI\`  
**Date:** 2026-12-14  
**Status:** Initialization & Engineering Investigation Complete (Stopped prior to implementation, package installation, or system changes)

---

## 1. Original PDF Verification Report

- **File Inspected:** [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) (`69,179` bytes, unmodified)
- **Verification Method:** Full visual page-image and OCR inspection of both pages (Page 1 and Page 2).
- **Verified Metadata & Structure:**
  - **Organizer Header:** `WCE acm Chapter` / `WCE HACKATHON — CODE | CREATE | CONQUER`
  - **Footer (Pages 1–2):** `WCE HACKATHON 2027 | HEAT TRANSFER & TEMPERATURE PREDICTION`
  - **Title:** *AI-Based Prediction of Heat Transfer and Temperature Distribution*
  - **Subtitle:** *Physics-Informed Neural Network for predicting temperature distribution and visualising heat propagation*
  - **Classification Tags:** Domain: `Artificial Intelligence & Machine Learning` | Application Area: `Heat Transfer` | Level: `3rd & 4th Year Engineering Students`
  - **Sections Verified Present:** `3.1) Problem Statement`, `3.2) Problem Focus`, `3.3) Key Features Required` (`MUST-HAVE` & `GOOD-TO-HAVE (Optional)`), `3.4) Deliverables / Expected Output` (`MUST-HAVE` & `GOOD-TO-HAVE (Optional)`), `3.5) Dataset / Data Sources`, `3.6) References & Resources`.

---

## 2. Complete PS3 Requirement Extraction

### 3.1 Problem Statement (Mandatory)
- Develop a Physics-Informed Neural Network (PINN) to predict temperature distribution and heat transfer in physical systems.
- Incorporate heat conduction equations, material properties, thermal boundary conditions, and energy conservation principles to estimate temperature variations over time and space.

### 3.2 Problem Focus (Mandatory)
- Build a PINN-based software application that uses heat-transfer physics to predict temperature distribution across a physical system and over time, and visualises the predicted heat propagation.

### 3.3 Key Features Required
- **MUST-HAVE:**
  1. **Physics-Informed Neural Network:** Develop a neural network model incorporating governing heat-transfer physics.
  2. **Heat conduction equations:** Include heat conduction equations in the model.
  3. **Material properties and boundary conditions:** Incorporate relevant material properties and thermal boundary conditions.
  4. **Energy conservation:** Incorporate energy conservation principles.
  5. **Temperature prediction:** Estimate temperature variations over space and time.
  6. **Parallel Programming and Computation:** Implement parallel programming techniques to accelerate temperature prediction across spatial and temporal points using multiprocessing, multithreading, GPU computing, or other suitable parallel computing approaches.
- **GOOD-TO-HAVE (Optional):**
  1. **Distributed PINN Architecture:** Explore domain decomposition by dividing the physical system into smaller subdomains and training multiple PINN models in parallel.
  2. **Interactive simulation inputs:** Allow users to change selected material properties, initial temperatures, or thermal boundary conditions and view resulting predictions.
  3. **Animated heat propagation:** Show how the temperature distribution evolves over time.
  4. **Multiple physical configurations:** Demonstrate predictions for more than one simple geometry or set of thermal conditions.
  5. **Prediction comparison:** Compare PINN predictions with an available reference or numerical solution for a selected test case.
  6. **Additional visualisation:** Provide 2D/3D temperature plots or temperature profiles at selected locations.

### 3.4 Deliverables / Expected Output
- **MUST-HAVE:**
  1. **Temperature distribution prediction:** Predicted temperature distributions for the selected physical system.
  2. **Heat propagation visualisation:** Visualisation of the predicted heat propagation.
  3. **Parallel Programming Implementation:** Demonstrate a working parallel processing implementation for temperature prediction model training.
  4. **Performance Benchmarking:** Compare sequential and parallel implementations using execution time, speedup, and computational resource utilization while maintaining prediction accuracy.
- **GOOD-TO-HAVE (Optional):**
  1. **PINN-based application:** A software application implementing the heat-transfer prediction model.
  2. **Interactive controls** for changing simulation conditions.
  3. **Animated or time-dependent visualisation** of heat propagation.
  4. **Comparison plots** against a reference or numerical solution.
  5. **Demonstration** across additional material or boundary-condition configurations.

### 3.5 Dataset / Data Sources
- No fixed dataset prescribed; external training dataset is not essential for a PINN (training can use governing equation + IC + BC, with reference solution used for validation).
- **Possible data approaches:**
  1. *Generated reference data:* Analytical solution or numerical heat-equation solver (notes DeepXDE's heat-equation exact-solution approach).
  2. *Public PDE benchmark data:* PDEBench 1D/2D diffusion-reaction datasets **only** where the selected equation and variables fit (explicitly noted as not a dedicated heat-transfer dataset).
  3. *Team-defined simulation:* Small synthetic dataset solving the chosen heat-conduction problem under specified material properties and thermal conditions.
- **Provenance constraint:** Data used must identify the governing equation, material properties or thermal diffusivity, geometry, initial temperature, boundary conditions, units, and source or generation method, and be used consistently for validation/comparison.

### 3.6 References & Resources (Exact Links from PDF)
1. Research paper (ASME): `https://asmedigitalcollection.asme.org/heattransfer/article/143/6/060801/1104439/Physics-Informed-Neural-Networks-for-Heat-Transfer`
2. DeepXDE Heat Equation Example: `https://deepxde.readthedocs.io/en/stable/demos/pinn_forward/heat.html`
3. DeepXDE Documentation: `https://deepxde.readthedocs.io/en/latest/`
4. PDEBench GitHub Repository: `https://github.com/pdebench/PDEBench`
5. PDEBench Dataset: `https://darus.uni-stuttgart.de/dataset.xhtml?persistentId=doi:10.18419/DARUS-2986`

---

## 3. Requirements Traceability Matrix

Full requirement-by-requirement mapping (24 tracked items preserving MUST-HAVE vs GOOD-TO-HAVE distinctions, planned technical implementation, validation method, acceptance criteria, and required evidence) is maintained in:
- [PS3_REQUIREMENTS_TRACEABILITY.md](file:///F:/wce%202027%20thermosim%20AI/docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md)

---

## 4. Environment Audit Summary

Full read-only verification details are in [ENVIRONMENT_AUDIT.md](file:///F:/wce%202027%20thermosim%20AI/reports/ENVIRONMENT_AUDIT.md). Key verified findings:

- **Host OS & Hardware:** Windows 11 (`10.0.26300`, 64-bit), `Intel Core i9-14900HX` (`24` cores / `32` threads), `~31.64 GiB` RAM (`~7.52 GiB` free at audit), `NVIDIA GeForce RTX 5070 Laptop GPU` (`8151 MiB` VRAM, Driver `592.27`, CUDA Driver `13.1`, Compute Capability `12.0`).
- **Dev Tools:** Git `2.55.0` (workspace not yet initialized as `.git`), Docker `29.8.2` (Linux engine running), Node `v22.18.0`, npm `10.9.3`, `uv`, `conda`, `agy 1.4.2`.
- **Critical Python Environment Finding:**
  - Default `python` on PATH (`F:\Miniconda3\python.exe`, Python `3.14.10`) has **none** of NumPy, SciPy, PyTorch, FastAPI, or pytest.
  - **Global Python 3.11** (`C:\Users\Subodh\AppData\Local\Programs\Python\Python311\python.exe`, `3.11.0`) has a functionally verified stack:
    - `torch 2.14.0+cu130` (`cuda_available=True`, `torch.version.cuda=13.0`, CUDA tensor op + `torch.autograd.grad` on RTX 5070 **verified passing**)
    - `numpy 2.4.6`, `scipy 1.17.1`, `fastapi 0.141.1` (`TestClient` verified), `uvicorn 0.52.4`, `pydantic 2.13.5`, `pytest 9.0.2`, `matplotlib 3.11.1`, `h5py 3.14.0`, `pandas 3.0.5`, `psycopg 3.3.6`
    - `playwright 1.63.0` is importable, **but** `E:\DevCaches\ms-playwright` is empty (no browser binaries present yet).
    - `deepxde`, `plotly` (Python), `mlflow`, and `numba` are **not installed** in Python 3.11.

---

## 5. Technology Assessment Summary

Full analysis with technical justifications, disadvantages, and alternatives is in [TECHNOLOGY_ASSESSMENT.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/TECHNOLOGY_ASSESSMENT.md):

- **Adopt:** `PyTorch` (primary CUDA PINN engine), `NumPy + SciPy` (analytical & sparse FDM reference solvers), `CUDA` + `multiprocessing / multithreading` (parallel training/inference & benchmarking), `Python + FastAPI`, `React + TypeScript + Vite`, `Tailwind CSS + shadcn/ui`, `Plotly.js`, `Pytest + Playwright`.
- **Benchmark Only / Not Core:** `DeepXDE` (use only as an optional reference baseline against PDF Section 3.6 once installed in isolated venv).
- **Reject / Defer:** `PostgreSQL` (overkill; use SQLite + immutable `runs/<id>/` manifests), `MLflow` (overkill; use lightweight JSON/SQLite run tracking), `Docker` (defer packaging until Phase 4+ so native RTX 5070 benchmarking stays frictionless).

---

## 6. Initial Architecture Proposal Summary

Full 13-layer specification is in [SYSTEM_ARCHITECTURE.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/SYSTEM_ARCHITECTURE.md):

- **Strict Decoupling:** `src/thermosim/` (physics, PINN, reference solvers, parallel runner, tracking) contains **zero** FastAPI or frontend dependencies.
- **Backend (`backend/`):** Thin FastAPI REST/progress layer enforcing Pydantic physical bounds (`k > 0, rho > 0, cp > 0, h >= 0`) and running jobs outside the async loop.
- **Frontend (`frontend/`):** React + TypeScript + Vite scientific workbench with interactive controls, Plotly.js 2D heatmaps, 3D surfaces, centerline profiles, animation playback, error comparison plots, and parallel benchmark charts.

---

## 7. Research Plan Summary

Full 15-topic mathematical investigation plan is in [RESEARCH_PLAN.md](file:///F:/wce%202027%20thermosim%20AI/research/RESEARCH_PLAN.md), distinguishing organizer mandates from engineering choices across:
1–4. Heat conduction PDEs, $k$, $\rho$, $c_p$, and $\alpha = k/(\rho c_p)$ with SI & non-dimensional ($\text{Fo}$) formulation.  
5–8. Initial conditions and Dirichlet, Neumann (flux sign conventions), and Robin (convective $\text{Bi}$) BCs.  
9. Local + global integral energy conservation residual & audit (`REQ-3.3-MH-04`).  
10–13. PINN architectures (MLP, RFF, parametric conditioning, XPINN domain decomposition), autograd residuals (TF32 disabled), composite loss weighting, Adam + L-BFGS & causal stability.  
14. Independent closed-form analytical + convergence-verified SciPy Crank-Nicolson / ADI reference solvers (plus cautious PDEBench suitability check).  
15. Four-mode parallel computation & benchmark design (`sequential_cpu`, `multithreaded_cpu`, `multiprocess_cpu`, `cuda_gpu`).

---

## 8. Mathematical Risk Register Summary

Twelve quantified mathematical/numerical risks are documented in [MATHEMATICAL_RISK_REGISTER.md](file:///F:/wce%202027%20thermosim%20AI/research/MATHEMATICAL_RISK_REGISTER.md), led by:
- `MR-01` Stiff $\alpha$ scaling across materials $\to$ Non-dimensional Fourier scaling.
- `MR-03` PDE/IC/BC loss imbalance $\to$ Normalized losses, hard constraints, gradient balancing.
- `MR-05` TF32 / float32 second-derivative noise on RTX 5070 $\to$ Disable TF32 & run float32 vs float64 precision checks.
- `MR-06` Energy conservation drift $\to$ Integral balance audit + conservation penalty.
- `MR-07` Unverified reference solver $\to$ Analytical parity & $O(\Delta x^2 + \Delta t^2)$ convergence gate before PINN testing.
- `MR-09 / MR-10` Parallel accuracy divergence & Windows `spawn` overhead $\to$ Accuracy-parity assertions and CPU vs single-process CUDA isolation.

---

## 9. AI Tool Allocation Strategy Summary

Full audited status and concurrency governance are in [AI_TOOL_COORDINATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/AI_TOOL_COORDINATION.md):

- **Primary Implementation:** Antigravity Hydrogen (Gemini 4 Hydrogen High) under `ponytail` anti-bloat discipline, strictly single-writer per file/directory.
- **Independent Specification Review:** **EGM Plugin** (`egm-review` Goldfish subagents in read-only fresh contexts) before code implementation.
- **Mathematical Validation:** Antigravity Hydrogen + deterministic `pytest` numerical suite + `egm-codebase-details` / `research` read-only audits.
- **Code Review:** `ponytail-review` + `egm-drift-report`.
- **Testing & Docs:** `pytest` + Playwright (`tests/` scope) and milestone-gated doc updates.
- **Explicit Gaps:** `claude` CLI is broken locally (`claude.exe` missing in npm package); Claude Pro UI model availability is unverified; `graphify` (`0.9.129`) CLI is present but not wired to `.gemini` skills yet.

---

## 10. Project Documentation Created

All files created cleanly inside `F:\wce 2027 thermosim AI\`:
- [README.md](file:///F:/wce%202027%20thermosim%20AI/README.md)
- [PROJECT_CONTEXT.md](file:///F:/wce%202027%20thermosim%20AI/PROJECT_CONTEXT.md)
- [TASK_PROMPT.md](file:///F:/wce%202027%20thermosim%20AI/TASK_PROMPT.md)
- [PROGRESS.md](file:///F:/wce%202027%20thermosim%20AI/PROGRESS.md)
- [DECISIONS.md](file:///F:/wce%202027%20thermosim%20AI/DECISIONS.md)
- [docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md](file:///F:/wce%202027%20thermosim%20AI/docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md)
- [docs/architecture/TECHNOLOGY_ASSESSMENT.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/TECHNOLOGY_ASSESSMENT.md)
- [docs/architecture/SYSTEM_ARCHITECTURE.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/SYSTEM_ARCHITECTURE.md)
- [docs/architecture/AI_TOOL_COORDINATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/AI_TOOL_COORDINATION.md)
- [docs/validation/VALIDATION_PLAN.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/VALIDATION_PLAN.md)
- [research/RESEARCH_PLAN.md](file:///F:/wce%202027%20thermosim%20AI/research/RESEARCH_PLAN.md)
- [research/MATHEMATICAL_RISK_REGISTER.md](file:///F:/wce%202027%20thermosim%20AI/research/MATHEMATICAL_RISK_REGISTER.md)
- [reports/ENVIRONMENT_AUDIT.md](file:///F:/wce%202027%20thermosim%20AI/reports/ENVIRONMENT_AUDIT.md)
- [reports/TASK_001_INITIALIZATION_REPORT.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_001_INITIALIZATION_REPORT.md)

---

## 11. Next-Phase Implementation Recommendations (Gated Sequence)

1. **Gate 1 — Mathematical Specification & Reference Review (`TASK 002`, Next):**
   - Inspect the ASME paper, DeepXDE heat equation demo, and PDEBench documentation from PDF Section 3.6.
   - Author `docs/validation/MATHEMATICAL_SPECIFICATION.md` locking exact equations, dimensionless scaling, flux sign conventions, conservation integrals, and canonical 1D/2D benchmark cases.
   - Run **EGM Goldfish Review** (`/egm-review`) independently on the spec and architecture before writing application code.
2. **Gate 2 — Isolated Environment & Verified Reference Solvers (`TASK 003`):**
   - Initialize `.git` with proper `.gitignore` and create a project-local Python 3.11 `.venv` (`uv venv --python 3.11`) rather than using global `base` Python 3.14.
   - Implement analytical solutions + NumPy/SciPy FDM solvers and pass `pytest` analytical parity & grid-convergence gates first.
3. **Gate 3 — Core PyTorch PINN & Parallel Benchmark Engine (`TASK 004`):**
   - Implement decoupled `thermosim` PINN core, energy-conservation monitor, and 4-mode parallel runner (`sequential_cpu`, `multithreaded_cpu`, `multiprocess_cpu`, `cuda_gpu`).
   - Run reproducible sequential-vs-parallel speedup and accuracy-parity benchmarks on RTX 5070 + i9-14900HX.
4. **Gate 4 — FastAPI + React/Plotly Web Application & E2E Verification (`TASK 005`):**
   - Build FastAPI API and React+TS+Vite+Tailwind+shadcn/ui+Plotly.js frontend, provision Playwright browsers if running E2E, and verify full workflows.
5. **Gate 5 — GOOD-TO-HAVE Extensions & Packaging (`TASK 006`):**
   - Implement XPINN domain decomposition, additional configurations, 3D plots, and optional Docker reproducibility packaging.
