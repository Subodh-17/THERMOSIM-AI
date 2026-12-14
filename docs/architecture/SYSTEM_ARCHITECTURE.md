# Initial System Architecture Proposal — THERMOSIM AI

**Status:** Phase 1 Architecture Proposal (Pre-Implementation)  
**Core Architectural Principle:** Strict separation of concerns — the Python scientific computing engine (`thermosim_core`) has **zero** imports or dependencies on FastAPI, HTTP request objects, or frontend UI state.

---

## 1. High-Level Layered Architecture

```
+-------------------------------------------------------------------------+
|                        React + TypeScript + Vite                        |
|   Tailwind + shadcn/ui Controls | Plotly.js 2D/3D & Animated Views     |
+------------------------------------+------------------------------------+
                                     | REST (JSON) + SSE/WebSocket Progress
+------------------------------------v------------------------------------+
|                         FastAPI API Layer                               |
|   Pydantic Validation | Job Queue / Worker Dispatch | Artifact Serving  |
+------------------------------------+------------------------------------+
                                     | Python Domain DTOs (ProblemSpec)
+------------------------------------v------------------------------------+
|                      Simulation Orchestration                           |
|   Case Registry | Run Lifecycle | Parallel Mode Selector | Tracker      |
+-----------+------------------------+-------------------------+----------+
            |                        |                         |
            v                        v                         v
+-------------------+   +-------------------------+   +-------------------+
|  PINN Engine      |   |  Reference Solver Suite |   |  Parallel &       |
|  (PyTorch CUDA)   |   |  (Analytical + SciPy    |   |  Benchmark Engine |
|  - Residual Loss  |   |   Crank-Nicolson / ADI) |   |  - Seq CPU        |
|  - IC / BC Loss   |   |  - Convergence Verified |   |  - Threaded CPU   |
|  - Energy Balance |   |  - Provenance Manifests |   |  - Multiproc CPU  |
|  - XPINN Subdom.  |   |                         |   |  - CUDA GPU       |
+-------------------+   +-------------------------+   +-------------------+
            \                        |                        /
             +-----------------------v-----------------------+
                                     |
                     +---------------+---------------+
                     | Local Experiment Store        |
                     | runs/<id>/{manifest,metrics,  |
                     | fields.npz,model.pt} + SQLite |
                     +-------------------------------+
```

---

## 2. Detailed Component Design (All 13 Required Layers)

### 2.1 Scientific Computing Engine (`src/thermosim/physics/`)
- **Responsibility:** Pure domain definitions, unit handling, non-dimensionalization, governing heat-conduction equations, material library, boundary/initial condition specifications, and integral energy conservation evaluators.
- **Key Abstractions:**
  - `MaterialProperties(name, k, rho, cp, alpha, source_citation)` — validates $k > 0, \rho > 0, c_p > 0$.
  - `DomainSpec(dimension: 1 | 2, bounds, t_max)`
  - `BoundaryConditionSpec(face, kind: "dirichlet" | "neumann" | "robin", value_or_fn, h_conv, T_inf)`
  - `ProblemSpec` — immutable, serializable definition matching PDF Section 3.5 metadata rules.
  - `EnergyConservationAuditor` — computes stored thermal energy $U(t)$, boundary fluxes, internal generation, and energy imbalance $\varepsilon_E(t)$.

### 2.2 PINN Training and Inference (`src/thermosim/pinn/`)
- **Responsibility:** PyTorch network definitions, Fourier/non-dimensional input scaling, `torch.autograd.grad` PDE residuals, composite loss balancing, Adam + L-BFGS optimization, and batched spatiotemporal inference.
- **Capabilities:**
  - Single-domain PINN (1D/2D transient conduction + heat sources + Dirichlet/Neumann/Robin BCs).
  - Hard-constraint or weighted soft-constraint IC/BC modes.
  - Optional parametric conditioning $T_\theta(\mathbf{x}, t; \alpha, T_0, \text{BC})$ or fast cached/retrained runs for interactive UI.
  - Optional Domain-Decomposed PINN (`xpinn/`) splitting domain into subdomains with interface $T$ and $-k\nabla T\cdot\mathbf{n}$ continuity losses (`REQ-3.3-GH-01`).

### 2.3 Numerical Reference Solver (`src/thermosim/reference/`)
- **Responsibility:** Independent ground-truth generation for validation and comparison (`REQ-3.3-GH-05`, `REQ-3.5-01`).
- **Solvers:**
  - **Analytical:** Closed-form Fourier series / separation-of-variables evaluators for canonical 1D/2D Dirichlet, Neumann, and Robin benchmarks.
  - **Numerical FDM:** NumPy/SciPy sparse Crank-Nicolson (1D) and ADI / implicit backward-Euler/Crank-Nicolson (2D) solvers with independent grid-convergence verification.
  - **Metrics Engine:** Computes $L_2$ relative error, RMSE, MAE, $L_\infty$ max error, and pointwise signed/absolute difference fields against PINN outputs.

### 2.4 Parallel Computation (`src/thermosim/parallel/`)
- **Responsibility:** Implements and abstracts execution modes required by `REQ-3.3-MH-06`, `REQ-3.4-MH-03`, and `REQ-3.4-MH-04`:
  1. `sequential_cpu`: Single-threaded PyTorch (`torch.set_num_threads(1)`), baseline reference timing.
  2. `multithreaded_cpu`: Intra-op CPU threads (`torch.set_num_threads(N)`).
  3. `multiprocess_cpu`: `multiprocessing` (`spawn`-safe) worker pool for parallel subdomain PINN training and/or parallel spatiotemporal chunk inference & multi-case sweeps.
  4. `cuda_gpu`: PyTorch CUDA training & batched inference on RTX 5070 Laptop GPU (with TF32 disabled for second-derivative stability), plus optional multi-stream subdomain execution.
- **Telemetry:** Measures wall-clock time (training + inference separately), speedup $S = T_{\text{seq}}/T_{\text{par}}$, efficiency $S/P$, peak RAM (`psutil`/process RSS), CPU utilization, and GPU memory (`torch.cuda.max_memory_allocated`).

### 2.5 Simulation Orchestration (`src/thermosim/orchestrator/`)
- **Responsibility:** Coordinates end-to-end simulation runs cleanly outside HTTP handlers:
  - Resolves `ProblemSpec` $\to$ validates physics $\to$ executes PINN (or loads pre-verified cached/parametric run if requested) $\to$ runs/loads Reference Solver $\to$ computes error & energy conservation metrics $\to$ saves immutable run bundle.
  - Supports asynchronous background execution with progress callbacks (epoch, loss breakdown, ETA) for live UI status without blocking the FastAPI event loop.

### 2.6 API Layer (`backend/`)
- **Responsibility:** Thin FastAPI layer (`app.py`, `routes/`, `schemas.py`):
  - `GET /api/health` — environment & CUDA readiness check.
  - `GET /api/presets` — curated validated benchmark configurations & materials.
  - `POST /api/simulations` — validates `ProblemSpec`, queues simulation or evaluates parametric model, returns `run_id`.
  - `GET /api/simulations/{run_id}` — status, progress, metrics, metadata manifest.
  - `GET /api/simulations/{run_id}/fields` — downsampled or full $T_{\text{PINN}}, T_{\text{ref}}, |T_{\text{PINN}}-T_{\text{ref}}|$ grid arrays + time axis.
  - `GET /api/benchmarks` — sequential vs parallel benchmark comparison payloads.

### 2.7 Frontend (`frontend/`)
- **Responsibility:** React + TypeScript + Vite single-page scientific workbench using Tailwind CSS and shadcn/ui:
  - **Simulation Workspace:** Config selector (1D rod, 2D plate, multi-BC), interactive parameter controls ($k, \rho, c_p, T_0$, BC type/values, $t_{\max}$), and Run/Mode selector.
  - **Comparison & Validation Panel:** Live KPI cards ($L_2$ relative error, RMSE, energy balance drift, compute time) and side-by-side PINN vs Reference views.
  - **Parallel Benchmark Dashboard:** Speedup, execution time breakdown, CPU/GPU resource utilization, and accuracy-parity charts.
  - Responsive layout, keyboard-accessible controls, clear loading/error states, and strict SI unit labeling.

### 2.8 Visualization (`frontend/src/components/charts/` + offline `matplotlib` module)
- **Responsibility:**
  - **Interactive Web (Plotly.js):**
    - 1D $T(x)$ spatial curves (PINN vs Reference overlay) with time slider.
    - 2D $T(x, y)$ thermal heatmap/contour with locked global temperature colorbar across time steps.
    - 2D 3D-surface plot $T(x, y)$ at selected $t$.
    - Spatial error heatmap $|T_{\text{PINN}} - T_{\text{ref}}|$.
    - Point-probe temperature history $T(x_0, y_0, t)$ and training loss / energy conservation curves.
    - Play/Pause/FPS animation controls.
  - **Offline Publication Plots (`matplotlib`):** Deterministic export of benchmark & validation figures for hackathon reports.

### 2.9 Experiment Management (`src/thermosim/tracking/`)
- **Responsibility:** Lightweight, self-contained local run registry (`runs/<run_id>/`):
  - `manifest.json` (full `ProblemSpec`, SI units, random seed, hardware/CUDA device, git commit hash, package versions).
  - `history.json` (per-epoch loss components: PDE, IC, BC, conservation, elapsed time).
  - `metrics.json` ($L_2$, RMSE, MAE, $L_\infty$, energy imbalance, speedup).
  - `fields.npz` (compressed prediction & reference arrays).
  - `checkpoint.pt` (model weights).
  - Lightweight SQLite index (`runs/index.db`) for fast listing/filtering without PostgreSQL or MLflow overhead.

### 2.10 Configuration and Reproducibility
- YAML/JSON configuration schemas for all benchmark suites and training hyperparameters.
- Explicit deterministic seeding helper (`set_deterministic_seed(seed)`) setting Python `random`, `numpy`, and `torch` CPU/CUDA seeds, plus recording non-deterministic CUDA kernel caveats if any.
- Environment snapshot (`python`, `torch`, `cuda`, GPU name, driver) saved into every run manifest.

### 2.11 Error Handling
- **Domain/Physics validation errors:** Explicit typed exceptions (`InvalidPhysicalParameterError`, `UnsupportedBoundaryConditionError`) mapped cleanly to FastAPI `422 Unprocessable Entity` with human-readable units/bounds explanations.
- **Numerical divergence detection:** NaN/Inf loss guard aborts training early, logs diagnostic state, and surfaces clear failure status rather than returning garbage fields.
- **CUDA fallback/OOM handling:** Catch `torch.cuda.OutOfMemoryError`, clear cache, and surface actionable diagnostics without crashing the API process.

### 2.12 Testing Strategy
- **Scientific Unit Tests (`pytest`):** Autograd derivative accuracy, Method of Manufactured Solutions (MMS) zero-residual checks, boundary flux sign conventions, energy balance conservation, FDM analytical convergence order.
- **Parallel Parity & Benchmark Tests (`pytest`):** Sequential vs multithreaded vs multiprocess vs CUDA output accuracy parity assertions.
- **API Integration Tests (`pytest` + `TestClient`):** Schema validation, negative/unphysical input rejection, simulation lifecycle, field payload shape verification.
- **Frontend & E2E Tests (Playwright + Vitest):** Control state updates, Plotly chart rendering, time-slider/animation DOM updates, error banner display.

### 2.13 Deployment
- **Local Development / Evaluation:** Single-repo layout with `uv` / Python 3.11 `.venv` for backend/scientific engine + `npm run dev` / built static Vite bundle served by FastAPI for zero-CORS single-port demo (`http://127.0.0.1:8000`).
- **Optional Container Packaging (Phase 4+):** Multi-stage `Dockerfile` + `docker-compose.yml` for judge reproducibility once core scientific & UI verification is complete.
