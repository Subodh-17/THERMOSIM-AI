# THERMOSIM AI

**WCE Hackathon 2027 — Problem Statement 3:** *AI-Based Prediction of Heat Transfer and Temperature Distribution*

THERMOSIM AI is a full-stack Physics-Informed Neural Network (PINN) engineering workbench designed to predict transient 1D/2D heat conduction and temperature distribution across space and time, enforce material physics and First-Law energy conservation, accelerate training and prediction via CPU/GPU parallelism, and visualize heat propagation against verified analytical and Crank–Nicolson reference solutions.

> **Project Status:** Final Hackathon Release Readiness Audited (`TASK 005D` complete — `HeatPINN` + production `StepLiftedHeatPINN`, FastAPI scientific backend, React 19 + Plotly interactive workbench, verified end-to-end across `79 passed` pytest tests and Playwright browser QA).

---

## Architecture Overview

- **Scientific Core (`src/thermosim/physics/`, `src/thermosim/reference/`, `src/thermosim/pinn/`)**: Non-dimensionalized `HeatPINN` (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`) and analytical step-lifted `StepLiftedHeatPINN` (`Case-2B`), strict TF32-off policy (`allow_tf32=False`), closed-form analytical solutions (`Case-0..2A`), `float64` sparse Crank–Nicolson solver (`splu`, optional Rannacher startup smoothing), and composite Simpson First-Law energy conservation auditing.
- **Parallel Computing Engine (`src/thermosim/parallel/`)**: Multi-threaded CPU (`thread_cpu` with P-core pinning & `torch.set_num_threads(1)`), shared-memory Windows `spawn` multiprocessing (`mp_cpu`), CUDA batched inference (`cuda_gpu`), and sample-weighted CPU Gloo DDP / CUDA training (`train_seq_cpu`, `train_ddp_cpu`, `train_cuda_gpu`) with out-of-process `psutil` + Win32 `nvml.dll` telemetry.
- **FastAPI Scientific Backend (`src/thermosim/backend/`)**: Threaded async job execution (`SimulationManager`), lazy `CheckpointCache` across `(case_id, device)`, CUDA mutex serialization (`gpu_lock`), strict physical validation, resource guardrails (`<= 250,000` grid points, HTTP `429` queue cap, cooperative mid-training cancellation), and canonical vs custom validation provenance.
- **React + TypeScript + Plotly Frontend (`frontend/`)**: Portal Overview across all 6 canonical configurations, locked-Canonical vs Custom Simulation Workspace, 2D Heatmaps, 3D Surfaces, 1D Space-Time Heatmaps, interactive timeline animation, spatial slice sliders, First-Law energy charts, PINN vs Reference comparison, and JSON/CSV export.

---

## Prerequisites & Environment Setup

### 1. Python 3.11 Virtual Environment & Dependencies

Requires **Python 3.11** (CUDA `torch 2.14.0+cu130` tested on Windows 11 with NVIDIA GeForce RTX 5070 Laptop GPU; falls back cleanly to CPU when CUDA is unavailable).

```powershell
# Create a clean isolated Python 3.11 environment
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip

# Option A (Recommended — exact reproducible lockfile, preserves CUDA 13.0 torch==2.14.0+cu130):
# requirements.lock.txt includes --extra-index-url https://download.pytorch.org/whl/cu130
# and pins runtime, FastAPI/Uvicorn backend, dev/test (pytest/hypothesis), and Playwright E2E packages.
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
# Or via uv:
uv pip install --python .\.venv\Scripts\python.exe --index-strategy unsafe-best-match -r requirements.lock.txt

# Option B (Range-based editable install when not using the pinned CUDA 13.0 lockfile):
# Pass --extra-index-url https://download.pytorch.org/whl/cu130 for CUDA Linux/Windows, or omit it
# on CPU-only/macOS environments (macOS does not have +cu130 wheels, so Option A does not apply there).
# Note: Option B may resolve newer PyPI versions (e.g., torch 2.15.0) rather than exact .venv pins;
# use Option A (requirements.lock.txt) to guarantee exact CUDA 13.0 + verified package parity.
.\.venv\Scripts\python.exe -m pip install --extra-index-url https://download.pytorch.org/whl/cu130 -e ".[all]"
```

*(CUDA compatibility: Never install `torch` from default PyPI alone on a CUDA 13.0 machine, as PyPI does not host PEP 440 `+cu130` builds and would fall back to an incompatible CPU wheel or fail locked `+cu130` resolution. Always use `requirements.lock.txt` or pass `--extra-index-url https://download.pytorch.org/whl/cu130` with `unsafe-best-match` resolution when using `uv`. Playwright tests launch headless Microsoft Edge via `channel="msedge"` on Windows; on Linux/macOS or non-Edge machines install Chromium via `.\.venv\Scripts\python.exe -m playwright install chromium`.)*

### 2. Frontend Dependencies (Node.js 20+ / npm)

```powershell
cd frontend
npm install
cd ..
```

---

## Running the Full-Stack Application

Start the FastAPI backend and React/Vite frontend in two terminals from the repository root (`F:\wce 2027 thermosim AI\`):

### Terminal 1 — FastAPI Scientific Backend (Port `8000`, Loopback-Only Default)

```powershell
# Managed launcher (defaults to 127.0.0.1:8000 and enforces loopback bind safety)
.\.venv\Scripts\python.exe -m thermosim.backend

# Equivalent explicit Uvicorn invocation (loopback-only)
.\.venv\Scripts\python.exe -m uvicorn thermosim.backend.app:app --host 127.0.0.1 --port 8000
```

Verify health & API docs:
- Health: `http://127.0.0.1:8000/api/health`
- System capability & resource bounds: `http://127.0.0.1:8000/api/system/info`
- Swagger / OpenAPI docs: `http://127.0.0.1:8000/docs`

### Terminal 2 — React + Vite Web Workbench (Port `5173`)

```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open **`http://127.0.0.1:5173`** in a browser. The Vite server binds loopback-only by default and automatically proxies `/api/*` requests to `http://127.0.0.1:8000`.

### Production Preview Build

```powershell
cd frontend
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

### Deployment Boundary & Network Exposure Risks

- **No Built-In Auth or TLS:** The FastAPI compute API executes CPU/GPU simulations and PINN training jobs and intentionally has **no built-in user authentication, authorization, or TLS termination**.
- **Loopback-Only by Default:** Backend startup (`python -m thermosim.backend`, `uvicorn thermosim.backend.app:app`, `THERMOSIM_HOST`, and `UVICORN_HOST`) defaults to `127.0.0.1` and **refuses non-loopback hosts** (such as `0.0.0.0`, `::`, or LAN/WAN IPs) unless `THERMOSIM_ALLOW_REMOTE=1` is explicitly set.
- **Remote Deployment Requirements:** Setting `THERMOSIM_ALLOW_REMOTE=1` only acknowledges remote binding; it is **not** a substitute for security controls. If you expose this service beyond loopback, place it behind TLS termination, authenticated reverse proxy access control, tight `THERMOSIM_CORS_ORIGINS`, and host/network firewall rules restricting ingress.

---

## Environment Variables

| Variable | Component | Default | Purpose |
|---|---|---|---|
| `THERMOSIM_HOST` | Backend (`core.py` / `__main__`) | `127.0.0.1` | Bind host (`127.0.0.1`, `::1`, `localhost` allowed; non-loopback requires `THERMOSIM_ALLOW_REMOTE=1`). |
| `THERMOSIM_PORT` | Backend (`app.py:main`) | `8000` | Default TCP port for `python -m thermosim.backend` (`1..65535`). |
| `THERMOSIM_ALLOW_REMOTE` | Backend (`core.py` / `app.py`) | Unset (`0`) | Must be set explicitly to `1` (`0` disables) before non-loopback bind hosts are permitted. |
| `THERMOSIM_CORS_ORIGINS` | Backend (`core.py`) | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed CORS origins for browser requests. |
| `THERMOSIM_RUNS_DIR` | Backend (`core.py`) | `<repo>/runs/backend` (`""` disables persistence) | Local persistence root directory for SQLite WAL `index.db`, instance lock, and `.npz` results. |
| `THERMOSIM_OUTPUTS_DIR` | Backend (`core.py`) | `<repo>/experiments/pinn/outputs` | Directory holding canonical PINN checkpoints (`model.pt`, `manifest.json`, `metrics.json`). |
| `THERMOSIM_MAX_WORKERS` | Backend (`core.py`) | `2` | Maximum worker threads for simulation execution. |
| `THERMOSIM_MAX_QUEUED_JOBS` | Backend (`core.py`) | `16` | Maximum active + queued simulation jobs before `429 too_many_jobs`. |
| `THERMOSIM_MAX_CONCURRENT_COMPARES` | Backend (`core.py`) | `2` | Maximum concurrent `/compare` executions before `429 too_many_compares`. |
| `THERMOSIM_MAX_STORED_JOBS` | Backend (`core.py`) | `64` | Maximum retained result payloads (memory and on-disk `.npz`). |
| `THERMOSIM_MAX_JOB_HISTORY` | Backend (`core.py`) | `1000` | Maximum retained job metadata rows in SQLite `index.db`. |
| `THERMOSIM_JOB_TIMEOUT_S` | Backend (`core.py`) | `120.0` | Per-job execution deadline and `wait_for_completion` wait bound [s]. |
| `THERMOSIM_SHUTDOWN_GRACE_S` | Backend (`core.py`) | `10.0` | Graceful shutdown join bound [s] before interrupting remaining workers. |
| `THERMOSIM_TORCH_THREADS` | Backend (`core.py`) | Unset (PyTorch default) | Optional `torch.set_num_threads` override (applied only when set). |
| `THERMOSIM_LOG_LEVEL` | Backend (`core.py`) | `INFO` | Logging level for `thermosim.backend` (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`). |
| `VITE_API_PROXY_TARGET` | Frontend Vite (`vite.config.ts`) | `http://127.0.0.1:8000` | Proxy target for `/api` routes in `vite` dev and preview modes. |
| `VITE_API_BASE_URL` | Frontend client (`client.ts`) | `""` (relative `/api`) | Optional explicit backend origin when serving static assets without Vite proxy. |

---

## Running Tests & Verification Suites

```powershell
# Full regression suite (physics, solvers, PINNs, parallel, backend API, full-stack, Playwright E2E)
.\.venv\Scripts\python.exe -m pytest -v

# Portable suite on machines without an RTX 5070 GPU
.\.venv\Scripts\python.exe -m pytest -m "not hardware" -v

# Frontend TypeScript check + production bundle
cd frontend; npm run build; cd ..
```

---

## Reproducing Scientific Validation & Parallel Benchmarks

Canonical pretrained checkpoints and reference artifacts live under `experiments/pinn/outputs/Case-{0,1A,1B,2A,2B}/` (`Case-1C` is explicitly Reference-Only).

```powershell
# Re-verify canonical PINN checkpoints against reference solvers (evaluation only; preserves checkpoints)
.\.venv\Scripts\python.exe experiments\pinn\run_validation_suite.py --reeval-only

# Independent fine-grid Case-2B StepLiftedHeatPINN (67861bf81e55) verification against Nt=801 Crank-Nicolson
.\.venv\Scripts\python.exe experiments\pinn\verify_case2b_c3_physics.py

# Controlled subprocess-isolated parallel prediction & ADR-021 training benchmark suite
.\.venv\Scripts\python.exe experiments\benchmarks\run_parallel_benchmarks.py --config experiments\benchmarks\benchmark_configs.json --output-dir experiments\benchmarks\outputs
```

*(Note: Training and GPU speedup benchmarks require an NVIDIA CUDA GPU for `cuda_gpu` / `train_cuda_gpu` modes and P-core pinning behavior documented in `reports/TASK_005D_PARALLEL_COMPUTING_AUDIT.md`.)*

---

## Documentation Index

| Document | Purpose |
|---|---|
| [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) | Original organizer problem statement (source of truth, unmodified) |
| [PS3_REQUIREMENTS_TRACEABILITY.md](file:///F:/wce%202027%20thermosim%20AI/docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md) | Complete PS3 requirement traceability matrix |
| [TASK_005D_PS3_REQUIREMENTS_AUDIT.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_005D_PS3_REQUIREMENTS_AUDIT.md) | Final line-by-line PS3 compliance audit (§§3.1–3.6) |
| [TASK_005D_SCIENTIFIC_VALIDATION_REPORT.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_005D_SCIENTIFIC_VALIDATION_REPORT.md) | Independent 6-case scientific regression verification |
| [TASK_005D_PARALLEL_COMPUTING_AUDIT.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_005D_PARALLEL_COMPUTING_AUDIT.md) | Parallel prediction, DDP/CUDA training & benchmark audit |
| [TASK_005D_DEMO_RUNBOOK.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_005D_DEMO_RUNBOOK.md) | Step-by-step live hackathon demonstration runbook |
| [TASK_005D_DEMO_SCRIPT.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_005D_DEMO_SCRIPT.md) | Judge-facing presentation walkthrough script |
| [TASK_005D_FINAL_VERIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_005D_FINAL_VERIFICATION.md) | Master release-readiness verdict & integrity ledger |
| [DECISIONS.md](file:///F:/wce%202027%20thermosim%20AI/DECISIONS.md) | Architecture Decision Records (ADR-001 through ADR-026) |
| [PROGRESS.md](file:///F:/wce%202027%20thermosim%20AI/PROGRESS.md) | Complete project milestone ledger |
