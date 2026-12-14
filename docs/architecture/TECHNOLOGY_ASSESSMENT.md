# Technology Assessment — THERMOSIM AI

**Status:** Phase 1 Engineering Evaluation (No packages installed yet)  
**Guiding Principle:** Keep scientific computing clean, fast, reproducible, and local-first; avoid unnecessary microservices and distributed infrastructure.

---

## Summary Decision Matrix

| Technology | Recommendation | Primary Role | Key Alternative |
|---|---|---|---|
| **React + TypeScript + Vite** | **ADOPT** | Type-safe interactive web frontend | Next.js / SvelteKit |
| **Tailwind CSS + shadcn/ui** | **ADOPT** | Responsive, accessible UI components | MUI / Chakra UI |
| **Plotly.js (`react-plotly.js`)** | **ADOPT** | 2D heatmaps, 3D surfaces, time profiles, animation | ECharts / D3 / WebGL custom canvas |
| **Python + FastAPI** | **ADOPT** | Typed HTTP/WebSocket API & job orchestration | Flask / Litestar |
| **PyTorch** | **ADOPT (Primary Engine)** | Custom PINN training, autograd PDE residuals, CUDA | JAX / TensorFlow |
| **NumPy + SciPy** | **ADOPT** | Analytical & FDM reference solvers, quadrature, error metrics | Julia / Numba-only |
| **DeepXDE** | **BENCHMARK ONLY / DEFER AS CORE** | Reference demo parity (PDF Section 3.6); not core engine | Custom PyTorch PINN engine |
| **CUDA (PyTorch CUDA 13.0)** | **ADOPT** | GPU-accelerated PINN training & batched inference | CPU-only / OpenCL |
| **Multiprocessing & Multithreading** | **ADOPT** | CPU parallel workers, subdomain training, benchmark parity | Ray / Dask |
| **PostgreSQL** | **REJECT (Overkill); use SQLite + JSON/NPZ** | — (unless multi-user persistence later needed) | SQLite + filesystem manifests |
| **MLflow** | **DEFER / LIGHTWEIGHT LOCAL ALTERNATIVE** | — (local JSON/SQLite run registry preferred first) | Structured `runs/<id>/` manifests |
| **Docker** | **OPTIONAL (Packaging only, Phase 4+)** | Reproducible submission/demo container | `uv` + `venv` + `npm` scripts |
| **Pytest + Playwright** | **ADOPT** | Physics/API automated tests + browser E2E verification | Unittest / Cypress |

---

## Detailed Technology Evaluations

### 1. React + TypeScript + Vite
- **Recommendation:** **ADOPT**
- **Technical Justification:** Node `v22.18.0` and npm `10.9.3` are verified installed. TypeScript provides strict compile-time contracts matching FastAPI Pydantic schemas (preventing unit/field mismatches on $k, \rho, c_p, T_0$, BC parameters, and grid arrays). Vite gives fast HMR and clean static bundling that can be served standalone or via FastAPI.
- **Disadvantages:** Requires Node build step and schema synchronization (OpenAPI $\to$ TS types).
- **Alternatives:** Next.js (unnecessary SSR complexity for a local scientific dashboard), Streamlit/Gradio (faster prototype, weaker interactive animation/layout control and poorer type safety).

### 2. Tailwind CSS and shadcn/ui
- **Recommendation:** **ADOPT**
- **Technical Justification:** Rapid assembly of accessible, keyboard-navigable Radix UI primitives (sliders, tabs, selects, form validation messages, tooltips) with clean scientific dashboard styling and zero heavy runtime CSS-in-JS overhead.
- **Disadvantages:** Initial Tailwind + component scaffolding overhead; requires disciplined responsive layout testing for side-by-side comparison views.
- **Alternatives:** MUI (heavier bundle and harder custom scientific theme), plain CSS modules (slower UI development).

### 3. Plotly.js
- **Recommendation:** **ADOPT**
- **Technical Justification:** Native support for scientific 2D heatmaps, contour plots, 3D surface plots ($T(x,y)$), synchronized time-series profiles, hover readouts in physical coordinates/units, and zoom/pan export—directly addressing PDF Sections 3.3 and 3.4 (`Heat propagation visualisation`, `2D/3D temperature plots`, `Comparison plots`).
- **Disadvantages:** Large bundle size (~3+ MB unoptimized) and slower DOM re-renders if pushing very dense grids ($>200\times 200$) at high FPS without `Plotly.react` / typed-array downsampling.
- **Alternatives:** Apache ECharts (lighter, weaker 3D surface support), custom WebGL/Canvas2D shader (high FPS, high engineering effort for axes/colorbars/hover).

### 4. Python + FastAPI
- **Recommendation:** **ADOPT**
- **Technical Justification:** `fastapi 0.141.1`, `uvicorn 0.52.4`, and `pydantic 2.13.5` are already verified usable in Python 3.11. FastAPI integrates natively with the Python PINN/SciPy core, enforces strict input bounds via Pydantic (`k > 0`, `rho > 0`, etc.), auto-generates OpenAPI docs, and supports background simulation tasks / WebSocket or SSE progress streaming.
- **Disadvantages:** Long-running CPU/GPU training must run outside the async event loop (in worker threads/processes) so HTTP health/status endpoints remain responsive.
- **Alternatives:** Flask (lacks native async/OpenAPI/Pydantic validation), Django (heavyweight ORM/admin unneeded here).

### 5. PyTorch
- **Recommendation:** **ADOPT (Primary PINN Engine)**
- **Technical Justification:** `torch 2.14.0+cu130` is verified usable on this machine with working CUDA (`RTX 5070 Laptop GPU`) and `torch.autograd.grad` on GPU. Direct PyTorch gives full transparent control over custom PDE residuals, energy-conservation integrals, hard IC/BC ansatzes, causal weighting, custom domain decomposition (XPINN), and fine-grained sequential vs CPU-parallel vs CUDA benchmarking without framework black-box opacity.
- **Disadvantages:** Requires writing our own collocation sampler, L-BFGS/Adam loop, and BC abstractions (~300–500 lines of clean Python), unlike DeepXDE's high-level wrappers.
- **Alternatives:** JAX (excellent `vmap`/`jit`, but not installed and Windows CUDA wheel support is historically fragile), TensorFlow (heavier, not installed).

### 6. NumPy and SciPy
- **Recommendation:** **ADOPT**
- **Technical Justification:** `numpy 2.4.6` and `scipy 1.17.1` are verified usable in Python 3.11. Essential for independent closed-form analytical solutions, sparse implicit FDM reference solvers (`scipy.sparse`, `scipy.sparse.linalg`), numerical quadrature for energy conservation audits, Latin Hypercube Sampling (`scipy.stats.qmc`), and scientific error calculations.
- **Disadvantages:** CPU-only; large 2D reference solves require sparse matrices rather than dense loops (easily handled by `scipy.sparse` and Crank-Nicolson/ADI).
- **Alternatives:** `numba` (installed only in `osb-desktop`, unnecessary if SciPy sparse vectorized solvers are fast enough), PyTorch CPU/GPU FDM.

### 7. DeepXDE
- **Recommendation:** **BENCHMARK / REFERENCE ONLY (Not Core Engine)**
- **Technical Justification:** Explicitly cited in PDF Section 3.6 (`heat.html` and docs). However, `deepxde` is **not installed** in any local Python environment, wraps multiple backends with extra abstraction, and makes custom energy-conservation integrals, custom multi-process/CUDA-stream benchmarking, and interactive parametric serving harder to instrument transparently. Installing `deepxde` later in an isolated benchmark check is valuable solely to reproduce/verify the organizer's DeepXDE heat-equation baseline.
- **Disadvantages if used as core:** Coupling our application engine to DeepXDE's internal `Model`/`Callback` lifecycle limits fine-grained parallel benchmarking and custom conservation loss research.
- **Alternatives:** Clean, modular custom PyTorch PINN engine (recommended) + standalone DeepXDE comparison script if helpful.

### 8. CUDA
- **Recommendation:** **ADOPT**
- **Technical Justification:** Hardware audit verified an **NVIDIA GeForce RTX 5070 Laptop GPU** (`8151 MiB` VRAM, compute capability `12.0`, Driver `592.27`) with `torch 2.14.0+cu130` CUDA tensor & autograd operations passing. CUDA delivers major acceleration for collocation training and high-resolution spatiotemporal grid evaluation, directly fulfilling MUST-HAVE `Parallel Programming and Computation` and `Performance Benchmarking`.
- **Disadvantages:** Windows WDDM driver overhead on tiny batches; requires careful TF32 disabling and explicit sequential/CPU vs CUDA parity tests.
- **Alternatives:** CPU-only PyTorch (much slower for 2D/high-collocation PINNs, though still used as the sequential/CPU-parallel benchmark baseline).

### 9. Multiprocessing and Multithreading
- **Recommendation:** **ADOPT (Structured & Benchmarked)**
- **Technical Justification:** Host CPU has `24` cores / `32` logical processors (`i9-14900HX`). Combining:
  - PyTorch intra-op multithreading (`torch.set_num_threads`) for shared-memory CPU parallelism,
  - Python `multiprocessing` / `torch.multiprocessing` (`spawn` on Windows) for parallel subdomain training (domain decomposition) and parallel multi-case / grid-chunk evaluation,
  gives a complete parallel computing story across both CPU and GPU, directly supporting MUST-HAVE `REQ-3.3-MH-06`, `REQ-3.4-MH-03`, and GOOD-TO-HAVE `REQ-3.3-GH-01`.
- **Disadvantages:** Windows `spawn` startup overhead (~1–2s per worker) and CUDA context memory bloat if multiple processes touch GPU simultaneously. Must isolate GPU work vs CPU worker pools cleanly.
- **Alternatives:** Ray / Dask (unnecessary distributed orchestration overhead for a single 24-core workstation).

### 10. PostgreSQL
- **Recommendation:** **REJECT for MVP / Phase 2–3 (Use SQLite + Artifact Files instead)**
- **Technical Justification:** THERMOSIM AI is a single-node scientific simulation & hackathon engineering workstation app, not a multi-tenant OLTP SaaS. Running PostgreSQL adds database administration, connection-pool config, and migration overhead without helping PINN accuracy or parallel speedup. A lightweight local **SQLite** index + immutable run directories (`runs/<run_id>/manifest.json`, `metrics.json`, `fields.npz`, `checkpoint.pt`) satisfies full reproducibility with zero external daemon. (PostgreSQL can be reconsidered only if multi-user hosted deployment is requested later.)
- **Disadvantages of SQLite/files:** Limited concurrent multi-writer scale across separate hosts (irrelevant for single-machine architecture).
- **Alternatives:** PostgreSQL (`psycopg 3.3.6` is present in Py3.11 if ever needed later), Supabase (installed plugin, unnecessary for local simulation).

### 11. MLflow
- **Recommendation:** **DEFER / AVOID AS HEAVY DEPENDENCY (Use Lightweight Run Manifests)**
- **Technical Justification:** `mlflow` is not installed in any local environment, pulls a large dependency tree (Flask/SQLAlchemy/Alembic/protobuf/etc.), and introduces server/UI friction. For reproducible PINN experiments, a deterministic local `ExperimentTracker` writing structured `manifest.json` (git commit, seed, config, hardware info), `history.csv`, `metrics.json`, and `.pt`/`.npz` artifacts is simpler, faster, version-controllable, and directly readable by our FastAPI backend and `pytest`.
- **Disadvantages:** Lacks MLflow's prebuilt experiment comparison UI (our own React comparison view + markdown benchmark reports cover this directly).
- **Alternatives:** MLflow local tracking URI (easy to add as an optional sink later if desired), Weights & Biases (external cloud dependency — avoid).

### 12. Docker
- **Recommendation:** **OPTIONAL / DEFER TO PACKAGING PHASE**
- **Technical Justification:** Docker `29.8.2` (Linux containers) is running on the host. However, developing and benchmarking CUDA PINNs inside Windows Docker adds WSL2 GPU passthrough complexity during rapid iteration. Native isolated `uv`/venv Python + Vite frontend is faster for development and hardware-accurate GPU benchmarking; Docker Compose (`backend` + `frontend` static build) can be added cleanly in the final packaging phase for judge reproducibility.
- **Disadvantages:** GPU container support requires NVIDIA Container Toolkit configuration inside WSL2.
- **Alternatives:** Reproducible `pyproject.toml` + `uv.lock` + `package-lock.json` + one-command dev launcher.

### 13. Pytest and Playwright
- **Recommendation:** **ADOPT**
- **Technical Justification:** `pytest 9.0.2` and `playwright 1.63.0` are installed in Python 3.11 (note: Playwright browser binaries in `E:\DevCaches\ms-playwright` are not yet provisioned and will need installation in the implementation setup phase). `pytest` validates autograd derivatives, PDE/BC residuals, energy conservation, FDM analytical convergence, parallel parity, and FastAPI endpoints (`TestClient`). Playwright verifies interactive controls, Plotly chart rendering, time animation, and error handling in a real browser.
- **Disadvantages:** Playwright requires downloading Chromium (~150 MB+) once during setup and running headless frontend+backend fixtures.
- **Alternatives:** Vitest + React Testing Library (good unit/component complement to Playwright E2E).
