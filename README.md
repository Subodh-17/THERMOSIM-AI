# THERMOSIM AI

A Physics-Informed Neural Network (PINN) workbench for transient heat-transfer simulation and temperature prediction. Its requirements are traced one by one ([traceability matrix](docs/requirements/REQUIREMENTS_TRACEABILITY.md)).

THERMOSIM AI combines governing heat-transfer physics, material properties, thermal boundary conditions, energy-conservation auditing, numerical reference solvers, CPU/GPU parallel computation, and interactive scientific visualisation.

The platform supports temperature prediction across space and time and comparison against analytical and numerical reference solutions.

> **Status:** Live at [thermosim-ai.vercel.app](https://thermosim-ai.vercel.app). The frontend runs on Vercel, the API on Render, and PostgreSQL plus private result storage on Supabase, all on free tiers ($0/month). GPU runs execute on an owner-operated RTX 5070 laptop worker that polls the API outbound-only; while it is offline, new GPU/PINN runs are refused, while small reference runs (up to `100,000` grid points and `10,201` spatial nodes) fall back to the API's CPU solver. Local mode runs the whole stack on one machine with no cloud account.
>
> **Scope:** accuracy figures cover the five audited canonical cases; custom inputs are bounded and labelled *unvalidated*. This is a personal engineering and research project, not a certified industrial simulator.

A standalone native Scilab port (no Python, browser, or server required) is available in [`Subodh-17/thermosim-AI-scilab`](https://github.com/Subodh-17/thermosim-AI-scilab).

| Prediction benchmark charts | Training benchmark charts |
|---|---|
| ![Prediction benchmark charts](experiments/benchmarks/outputs/prediction_benchmark_charts.png) | ![Training benchmark charts](experiments/benchmarks/outputs/training_benchmark_charts.png) |

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Vite 6, Tailwind CSS 4, Plotly.js, Web Crypto API (OAuth 2.0 Authorization Code + PKCE) |
| API | Python 3.11, FastAPI, Pydantic 2, Uvicorn; SQLite (WAL) in local mode, PostgreSQL in cloud mode; OIDC/JWT verification against Supabase JWKS; AWS SigV4 presigned S3 links |
| Scientific core | PyTorch (autograd PINNs: `HeatPINN`, `StepLiftedHeatPINN`, experimental XPINN/cPINN), NumPy, SciPy; analytical solutions and a Crank–Nicolson solver with Rannacher start-up; composite-Simpson energy audit |
| Parallel / GPU | CPU threads, spawn-based multiprocessing, CUDA batched inference and training, sample-parallel PyTorch DDP (Gloo) |
| Cloud | Vercel, Render (Docker), Supabase PostgreSQL and Storage (S3 endpoint), Ed25519-signed outbound-only GPU worker |
| Quality | pytest, Hypothesis, Playwright + axe-core, Vitest + Testing Library, `tsc`, GitHub Actions CI |

Details: [Technology stack](docs/TECH_STACK.md) · [Architecture](docs/PROJECT_ARCHITECTURE.md) · [Getting started](docs/GETTING_STARTED.md)

---

## Architecture Overview & Capability Matrix

| Capability | Status | Scope |
|---|---|---|
| **Scientific Core (`physics/`, `reference/`, `pinn/`)** | Implemented | Non-dimensionalized `HeatPINN` (`Case-0`, `1A`, `1B`, `2A`) & step-lifted `StepLiftedHeatPINN` (`Case-2B`), `allow_tf32=False`, closed-form analytical + `float64` sparse Crank–Nicolson/Rannacher solver, composite Simpson First-Law energy auditor. **`Case-1C` is Reference-Only**; custom runs are bounded (`<=2k` steps / `<=4,096` pts / `<=250k` grid) and strictly tagged `unvalidated`. |
| **Parallel Computing (`parallel/`)** | Implemented | Multi-threaded CPU (`thread_cpu`, P-core pinning), `spawn` multiprocessing (`mp_cpu`), CUDA batched inference (`cuda_gpu`, recorded `84.06×` against one CPU core on 1M points of `Case-2B`, or 11.4× against 16 CPU threads), sample-weighted Gloo DDP & CUDA training (`train_ddp_cpu`, `train_cuda_gpu`). *(Note: sample-parallel DDP splits training samples across processes; spatial domain decomposition exists only as an experimental 1D XPINN/cPINN prototype that is not exposed in the UI or API.)* |
| **Local Workstation Mode (`deployment_mode=local`)** | Implemented | Single-process FastAPI + SQLite WAL + `.npz` store (`127.0.0.1:8000`) with zero external auth setup; intended for loopback/single-user demo & dev. |
| **Hybrid Cloud Control Plane (`deployment_mode=hybrid_api`)** | Deployed | **Torch-free** FastAPI control plane (`hybrid_api`, `hybrid_repo`, `hybrid_service`, `auth`, `artifacts`), PostgreSQL `FOR UPDATE OF j SKIP LOCKED` job dispatch, OIDC/Supabase `RS256`/`ES256` JWKS JWT auth, S3/R2 SigV4 artifact links (`<=32 MiB` `.npz` cap), sliding-window rate limits, idempotent `/complete`, and orphan object reaper. Tested against PostgreSQL 18.6 locally and running on Render with Supabase PostgreSQL and Storage. |
| **Outbound-Only GPU Worker (`src/thermosim/worker/`)** | Implemented | Outbound HTTPS-only worker (`0` listening TCP sockets via `psutil`) signing requests via Ed25519 + monotonic/random nonces against replay, running RTX 5070 CUDA inference cleanly (`Case-0` `0.763 s`, `Case-2B` `1.160 s`). |
| **React 19 + Plotly Workbench (`frontend/`)** | Implemented | Overview Portal, Canonical/Custom Workspace, `TSIM v1` binary streaming (`-77.8%` wire payload), animated 2D heatmaps / 3D surfaces / 1D space-time views, PINN vs Reference comparison, live Benchmark Lab, and WebCrypto OAuth2 PKCE `S256` auth (`Sign in` / `Sign out`). |
| **Cloud Hosting (`$0/month`)** | Deployed | Vercel (frontend, strict CSP), Render free web service built from `infra/Dockerfile.api` (torch-free), Supabase PostgreSQL (migrations `001`–`004`, row-level security) and private Storage via its S3 endpoint; GitHub Actions CI on pull requests and pushes to `master`. |

### Recorded accuracy, and when to use the plain solver

| Case | PINN relative L2 error | PINN largest error | Crank–Nicolson relative L2 error | PINN training time |
|---|---|---|---|---|
| `Case-0` | 0.047% | 0.00048 (dimensionless) | 0.00083% | 119 s |
| `Case-1A` | 0.013% | 0.030 K | 0.00069% | 170 s |
| `Case-1B` | 0.029% | 0.095 K | 0.00034% | 69 s |
| `Case-2A` | 0.085% | 0.23 K | 0.00460% | 365 s |
| `Case-2B` | 0.273% | 0.91 K (at t = 0; 0.73 K for t ≥ 5 s) | is the reference | 252 s |

Errors are against the closed-form solution, except `Case-2B`, which has none. Sources: `experiments/pinn/outputs/Case-*/metrics.json` and [the convergence report](reports/CONVERGENCE_REPORT.md), which also lists the solver grids.

- **`Case-1A` has the exact start of the cooling built in.** Sudden cooling makes the face temperature fall with the square root of time, which a smooth network cannot follow: the previous network was 8.47 K off at the cooled face at time zero. The current one adds a learned correction to the exact short-time solution, as `Case-2B` already did, and every case now has the same time-zero limit (2 K, or 0.05 for the dimensionless `Case-0`). Its energy balance is checked at 401 and 801 time steps instead of 201 and 401, because even the exact solution does not settle between 201 and 401; the tolerances are unchanged (ADR-038 in [`DECISIONS.md`](DECISIONS.md)). The previous network is kept in `experiments/pinn/outputs/candidates_case1a/`.
- **The `Case-2B` reference is itself within 0.16 K.** That is its largest difference from a solution on a grid 8 times finer in time and 4 times finer across the wall, on the checked `y` lines; from 50 s on it is 0.01 K. Until 28 December 2026 the reference was up to 3.12 K off just after the sudden heating, and most of the 2.00 K then listed for the network was the reference's own error (ADR-039). The network did not change. Against the finer solution its largest error is 0.71 K for t ≥ 5 s and its average 0.29% ([`case2b_reference_error.json`](experiments/pinn/case2b_reference_error.json), made by the script of the same name).
- **For one of these problems on its own, use the Crank–Nicolson solver.** It is more accurate than the PINN on all four cases with a closed-form solution, and it needs no training. Each network answers one fixed problem, so a new material, size or boundary value means training again; training for `Case-2B` took 252 s on the GPU.
- **A trained network is quicker only in some cases, and always at a larger error on the same grid.** On the `Case-2B` grid (101 × 101 points, 201 times), in one run on a laptop (Core i9-14900HX, RTX 5070), the direct solver took 0.35 s and the trained network 0.15 s on the GPU or 0.74 s on the CPU. Allowed the network's average error, the direct solver can use a coarser grid and took 0.13 s, interpolation to the full grid included; its largest error is then 1.9 K. So the GPU network has no speed advantage in the two 2D cases at equal average error; in the 1D cases it does (1 to 4 ms against 4 to 22 ms). All five cases are in [`solver_comparison.json`](experiments/benchmarks/outputs/solver_comparison.json), written by `experiments/benchmarks/run_solver_comparison.py`.

### Check against published benchmarks

NAFEMS, an independent engineering body, publishes heat-transfer problems with target answers that commercial solvers are tested on. The Crank–Nicolson solver was run on two of them ([test](tests/test_nafems_benchmarks.py), part of CI):

| Benchmark | What it tests | Published target | This solver |
|---|---|---|---|
| T3 | A bar with one end heated and cooled in a sine wave | 36.60 °C | 36.595 °C |
| T4 | A plate losing heat to air on two sides, steady state | 18.3 °C | 18.257 °C |

This checks the solver, not the neural networks, and the targets are calculated values, not measurements on a real object.

### Component Directories

- **`src/thermosim/physics/`, `src/thermosim/reference/`, `src/thermosim/pinn/`, `src/thermosim/parallel/`**: Core governing equations, canonical configurations, analytical/FDM reference solvers, `HeatPINN` / `StepLiftedHeatPINN`, and DDP/CUDA backends.
- **`src/thermosim/backend/`**: FastAPI `app.py`, settings (`core.py`), `ProblemResolver`, local SQLite/JSON manager (`services.py`), plus torch-free hybrid modules (`auth.py`, `artifacts.py`, `hybrid_repo.py`, `hybrid_service.py`, `hybrid_api.py`).
- **`src/thermosim/worker/`**: Detached outbound-only CUDA worker (`runner.py`, `client.py`, `__main__.py`) using Ed25519 request signing.
- **`frontend/`**: Vite + React 19 + TypeScript + Tailwind CSS 4 + lazy-loaded Plotly UI + `src/auth/pkceAuth.ts`.
- **`infra/`**: `Dockerfile.api`, `requirements-cloud.txt` (exact pins), `render.yaml`, `migrations/001`–`004` (row-level security, Supabase `anon`/`authenticated` revoked, storage quota and deletion, audit-log index), `.env.*.example`, and `DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md`.
- **`experiments/`**: canonical PINN checkpoints and validation scripts (`pinn/`), parallel benchmark suite and recorded results (`benchmarks/`).
- **`docs/`, `research/`, `reports/`**: specifications, technology and architecture notes, and the engineering, scientific and production verification reports.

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

Start the FastAPI backend and React/Vite frontend in two terminals from the repository root (`<repo>/`):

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

### Deployment Boundary, Hybrid Auth & Security Model

- **`local` Mode (`THERMOSIM_DEPLOYMENT_MODE=local`, default):** Built for offline/single-user workstation use. Has **no built-in user authentication or TLS**, binds strictly to `127.0.0.1` (`::1`/`localhost`), and refuses non-loopback hosts unless `THERMOSIM_ALLOW_REMOTE=1` is set explicitly (which does NOT add auth — always place behind TLS + authenticated proxy if exposed beyond loopback).
- **`hybrid_api` Mode (`THERMOSIM_DEPLOYMENT_MODE=hybrid_api`):** Fail-closed multi-user control plane requiring PostgreSQL (`THERMOSIM_DATABASE_URL`), OIDC/Supabase `RS256`/`ES256` JWKS verification (`THERMOSIM_OIDC_*`), and private S3/R2 storage (`THERMOSIM_R2_*`). Unauthenticated requests see public `GET /api/simulations/cases` and health only; authenticated `GET /api/simulations`, `POST /api/simulations/run`, and `/api/simulations/{id}/{status,cancel,metadata,results,compare}` enforce owner `sub` isolation and reject HS256 test tokens. Workers enroll their public keys in the PostgreSQL `workers` table (`status='active'`) and sign outbound requests via Ed25519 + atomic nonces (`±30s` skew window).
- **Hybrid roles:** a signed-in user without `app_metadata.thermosim_role` gets `THERMOSIM_OIDC_DEFAULT_ROLE` (default `viewer`). Every role may start PINN and GPU runs and compare its own runs. A viewer has one run at a time and 20 MB of results, and viewers together fill at most half of the queue and storage. Lift those limits per user with `thermosim_role = "runner"`.
- **Runs without the GPU worker (`hybrid_api`):** the Cloud API solves reference (Crank-Nicolson / analytical) runs itself on its CPU, one at a time, up to `THERMOSIM_SERVER_SOLVER_MAX_POINTS` grid points and `THERMOSIM_SERVER_SOLVER_TIMEOUT_S` seconds. It is used only while the GPU worker is offline. PINN runs still need the worker; comparisons are computed by the API itself. Results name the solver and say that the server solved them. The first such run adds a `server-cpu` row to `workers` that cannot sign requests; setting its status to `revoked`, or the point limit to `0`, turns the feature off.
- **Supabase Data API:** apply all four migrations. `002_lock_down_data_api.sql` enables row-level security on every table and revokes the `anon`/`authenticated` roles, so the public anon key cannot read or write jobs and workers through PostgREST. The Cloud API must connect as the table owner.
- **Browser hardening:** `frontend/vercel.json` (Vercel) and `frontend/public/_headers` (portable mirror) send a strict Content-Security-Policy (no inline or eval scripts except the hashed theme script) plus HSTS, X-Frame-Options, nosniff, and SPA rewrites.
- **Out-of-Band Worker Startup (for Hybrid Integration):**

```powershell
# Generate Ed25519 keypair once:
.\.venv\Scripts\python.exe -m thermosim.worker keygen --worker-id rtx5070-laptop-01 --key-out runs\worker\worker_ed25519.pem
# Register the emitted public key in PostgreSQL (`workers` table / admin `/api/admin/workers/register` & `/active`),
# then run outbound-only RTX 5070 worker against your Cloud Control API URL:
$env:THERMOSIM_WORKER_ID="rtx5070-laptop-01"
$env:THERMOSIM_CLOUD_API_URL="http://127.0.0.1:8000"  # or https://<your-cloud-api>
$env:THERMOSIM_WORKER_PRIVATE_KEY_FILE="runs\worker\worker_ed25519.pem"
.\.venv\Scripts\python.exe -m thermosim.worker run
```

See [DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md](infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md) for PostgreSQL migrations (`infra/migrations/001` to `004`, in order), Render API deployment, Vercel and object-storage setup.

---

## Environment Variables

| Variable | Component | Default | Purpose |
|---|---|---|---|
| `THERMOSIM_HOST` | Backend (`core.py` / `__main__`) | `127.0.0.1` | Bind host (`127.0.0.1`, `::1`, `localhost` allowed; non-loopback requires `THERMOSIM_ALLOW_REMOTE=1`). |
| `THERMOSIM_PORT` | Backend (`app.py:main`) | `8000` | Default TCP port for local `python -m thermosim.backend` (`1..65535`); Render containers use injected `PORT`. |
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
| `THERMOSIM_DEPLOYMENT_MODE` | Backend (`core.py`) | `local` | Control mode: `local` (workstation), `hybrid_api` (torch-free cloud API), or `worker`. |
| `THERMOSIM_DATABASE_URL` | Cloud API (`hybrid_repo.py`) | Unset | PostgreSQL connection URI (required in `hybrid_api` mode unless explicit SQLite/store test). Production target: Supabase PostgreSQL 17.12 (`lydjkfrldbqlfccjbjck`). |
| `THERMOSIM_OIDC_ISSUER` / `_AUDIENCE` / `_JWKS_URL` | Cloud API (`auth.py`) | Unset | Supabase/OIDC RS256/ES256 token verification endpoints. |
| `THERMOSIM_OIDC_DEFAULT_ROLE` | Cloud API (`auth.py`) | `viewer` | Role for signed-in users without an explicit `thermosim_role` (`viewer`, `runner`, `admin`). |
| `THERMOSIM_R2_ENDPOINT_URL` / `_BUCKET` / `_REGION` / `_ACCESS_KEY_ID` / `_SECRET_ACCESS_KEY` | Cloud API (`artifacts.py`) | Unset (`_REGION`: `auto`) | Private S3-compatible storage credentials and SigV4 region for presigned result artifacts (Supabase Storage's S3 endpoint in production; the `R2` prefix is historical). |
| `THERMOSIM_RATE_LIMIT_PER_MIN` / `_MAX_USER_ACTIVE_JOBS` / `_MAX_REQUEST_BODY_BYTES` | Cloud API (`hybrid_service.py` / `core.py`) | `60` / `4` / `262144` | Per-user sliding-window API cap, per-user active job quota, JSON body ceiling. |
| `THERMOSIM_SERVER_SOLVER_MAX_POINTS` / `_TIMEOUT_S` | Cloud API (`server_solver.py`) | `100000` / `60` | Largest reference run (`nx * ny * nt`) the API solves without the GPU worker, and its time limit [s]. `0` points turns it off. |
| `THERMOSIM_CLOUD_API_URL` / `THERMOSIM_WORKER_ID` / `THERMOSIM_WORKER_PRIVATE_KEY_FILE` | Worker (`worker/__main__.py`) | Unset | Outbound worker control-plane URL, worker ID, and Ed25519 private key path. |
| `VITE_SUPABASE_URL` / `_ANON_KEY` / `VITE_OIDC_*` | Frontend (`pkceAuth.ts`) | Unset | Public OAuth2 PKCE `S256` configuration (see `frontend/.env.example`). |

---

## Running Tests & Verification Suites

```powershell
# Full regression suite (physics, solvers, PINNs, parallel, backend API, full-stack, Playwright E2E)
.\.venv\Scripts\python.exe -m pytest -v

# Portable suite on machines without an RTX 5070 GPU
.\.venv\Scripts\python.exe -m pytest -m "not hardware" -v

# Torch-free Cloud Control API verification
$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -c "import sys, pytest; sys.modules['torch'] = None; raise SystemExit(pytest.main(['-v', 'tests/test_hybrid/test_hybrid_cloud_control_plane.py']))"

# Frontend TypeScript check + Vitest unit tests + production bundle
cd frontend; npx tsc --noEmit; npm test -- --run; npm run build; cd ..
```

---

## Troubleshooting

1. **Local walkthrough:** start the backend (`.\.venv\Scripts\python.exe -m thermosim.backend`) and the frontend (`npm run dev -- --host 127.0.0.1 --port 5173`), then follow [Getting started](docs/GETTING_STARTED.md).
2. **Database Restart / Broken Connection Recovery (`hybrid_api`):** `hybrid_repo.py` automatically resets closed/broken `psycopg3` sockets (`conn.broken`) and preserves `prepare_threshold=None` for Supavisor transaction pooling; PostgreSQL `FOR UPDATE OF j SKIP LOCKED` lease expiry re-queues lost jobs automatically.
3. **`Case-1C` Shows Disabled Pretrained Mode:** Intentional scope boundary — `Case-1C` is `Reference-Only` (Crank–Nicolson oracle).
4. **Custom Inputs Show `UNVALIDATED`:** Intentional scientific honesty guardrail — bounded custom runs are never conflated with audited canonical benchmarks.
5. **"GPU worker offline" in the status strip (`hybrid_api`):** The RTX 5070 worker has not sent a heartbeat for 60 s. New PINN runs are refused with `503 worker_unavailable`; reference runs within the size limit are solved by the server; a run already queued starts when the worker reconnects (`python -m thermosim.worker run`). "Heartbeat delayed" means 20–60 s without one.
6. **Benchmarks page:** *Live Inference Benchmark (this session)* measures the selected small grid in your session (fixed start-up costs dominate, so speedups can be below 1×). *Recorded Benchmark Evidence* shows the controlled offline ADR-021 runs: inference parallelism, sample-parallel DDP training (not spatial decomposition) and the experimental XPINN/cPINN comparison.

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

After re-running benchmarks (or `experiments\pinn\run_xpinn_validation.py`), refresh the evidence the Benchmarks page displays; `tests/test_recorded_benchmarks_export.py` fails until you do:

```powershell
.\.venv\Scripts\python.exe experiments\benchmarks\export_recorded_benchmarks.py
```

*(Note: Training and GPU speedup benchmarks require an NVIDIA CUDA GPU for `cuda_gpu` / `train_cuda_gpu` modes and P-core pinning behavior documented in `reports/TASK_005D_PARALLEL_COMPUTING_AUDIT.md`.)*

---

## Documentation Index

| Document | Purpose |
|---|---|
| [GETTING_STARTED.md](docs/GETTING_STARTED.md) | Install, configure and run locally; tests; GPU vs CPU; troubleshooting |
| [TECH_STACK.md](docs/TECH_STACK.md) | Every technology in use, its role and version source |
| [PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md) | Local and cloud architecture, job flow, directory map |
| [MATHEMATICAL_SPECIFICATION.md](docs/validation/MATHEMATICAL_SPECIFICATION.md) | Governing equations, non-dimensionalisation, boundary conditions |
| [VALIDATION_PLAN.md](docs/validation/VALIDATION_PLAN.md) | Validation strategy, reference solvers and acceptance metrics |
| [TASK_005D_SCIENTIFIC_VALIDATION_REPORT.md](reports/TASK_005D_SCIENTIFIC_VALIDATION_REPORT.md) | Independent 6-case scientific regression verification |
| [TASK_005D_PARALLEL_COMPUTING_AUDIT.md](reports/TASK_005D_PARALLEL_COMPUTING_AUDIT.md) | Parallel prediction, DDP/CUDA training and benchmark audit |
| [DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md](infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md) | Cloud deployment, migrations and rollback |
| [ENGINEERING_HARDENING_RELEASE_REPORT.md](reports/production/ENGINEERING_HARDENING_RELEASE_REPORT.md) | Latest production hardening release and verification |
| [DECISIONS.md](DECISIONS.md) | Architecture Decision Records |
| [PROGRESS.md](PROGRESS.md) | Project milestone ledger |
