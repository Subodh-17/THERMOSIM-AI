# Getting Started with THERMOSIM AI

This guide runs THERMOSIM AI entirely on your own computer (**local mode**). You do not need any cloud account, API key or access to the author's Supabase, Render, Vercel or GitHub.

## 1. What THERMOSIM AI is

A Physics-Informed Neural Network (PINN) workbench for transient heat conduction. It predicts temperature fields T(x, t) and T(x, y, t) from pretrained PINN models, compares them with analytical and Crank–Nicolson reference solutions, audits energy conservation, and shows the results as interactive plots. Five canonical cases (Case-0, 1A, 1B, 2A, 2B) ship with trained checkpoints. See [PROJECT_ARCHITECTURE.md](PROJECT_ARCHITECTURE.md) and [TECH_STACK.md](TECH_STACK.md) for the design and technologies.

## 2. Prerequisites

| Requirement | Notes |
|---|---|
| **Python 3.11** exactly | `pyproject.toml` requires `>=3.11,<3.12`. Check with `py -3.11 --version` (Windows) or `python3.11 --version`. |
| **Node.js 20 or newer** and npm | CI uses Node 22. Check with `node --version`. |
| OS | Windows 10/11 or Linux x86_64. macOS works only with the CPU install in step 3, option B. |
| Disk / RAM | Several GB for the Python environment (CUDA PyTorch wheels are large) plus a few hundred MB for `node_modules`. |
| NVIDIA GPU (optional) | Speeds up runs and enables the GPU benchmarks. Without one everything runs on the CPU. |

## 3. Installation

Run these from the project folder (the folder that contains `pyproject.toml`).

**Windows (PowerShell):**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
# Option A (recommended): exact versions, PyTorch 2.14.0 with CUDA 13.0 wheels
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt   # also installs this project in editable mode
```

**Linux (bash):**

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.lock.txt
```

**Option B (CPU-only machines, macOS, or if the CUDA wheel download fails):** replace the lock-file line with
`python -m pip install -e ".[all]"`. This takes the newest compatible versions from PyPI, so they can differ from the tested pins.

**Frontend:**

```bash
cd frontend
npm ci
cd ..
```

## 4. Environment configuration

Local mode needs **no configuration**: the defaults bind to `127.0.0.1:8000`, store runs under `runs/backend/` and read checkpoints from `experiments/pinn/outputs/`. Optional variables are listed in the main README under *Environment Variables*.

Do not create a `.env` with real credentials for local mode. The `*.env.example` files (`frontend/.env.example`, `infra/.env.cloud.example`, `infra/.env.worker.example`) only matter if you deploy your own cloud copy; see `infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md`.

## 5. Start the backend

```powershell
.\.venv\Scripts\python.exe -m thermosim.backend
```

(Linux: `.venv/bin/python -m thermosim.backend`.) Check that it is up:

- Health: <http://127.0.0.1:8000/api/health>
- System info (device, limits): <http://127.0.0.1:8000/api/system/info>
- Interactive API docs: <http://127.0.0.1:8000/docs>

## 6. Start the frontend

In a second terminal:

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open <http://127.0.0.1:5173>. The dev server forwards `/api` to the backend on port 8000. The header should show the backend as online.

## 7. Run a simulation

1. Open **Simulation Workspace**.
2. Pick a canonical case (for example **Case-0**) and keep the pretrained PINN model.
3. Press **Run**. The run appears in *Session Simulation History*.
4. Open **Results & Visualisation** to see the temperature field, the PINN vs reference comparison and the energy audit.

Custom inputs are allowed within limits (for a run: at most 401 time steps and 250,000 grid values; for training a small network: at most 2,000 training steps and 4,096 training points) and are always labelled **unvalidated**: only the five canonical cases have audited accuracy. Case-1C is reference-only (Crank–Nicolson), with no pretrained PINN.

You can also call the API directly from <http://127.0.0.1:8000/docs> (`POST /api/simulations/run`, then `GET /api/simulations/{id}/status` and `/results`).

## 8. Run the tests

```powershell
# Python: portable suite (skips tests that need the author's RTX 5070)
.\.venv\Scripts\python.exe -m pytest -m "not hardware" --ignore=tests/test_hybrid/test_network_separated_pg_e2e.py

# Frontend: type check, unit tests, production build
cd frontend; npx tsc --noEmit; npm test -- --run; npm run build; cd ..
```

Notes:

- The Playwright browser tests use Microsoft Edge on Windows. Elsewhere run `python -m playwright install chromium` and set `THERMOSIM_E2E_BROWSER_CHANNEL=chromium`.
- PostgreSQL tests skip unless PostgreSQL server binaries (`initdb`) are installed or `THERMOSIM_POSTGRES_BIN` points to them.
- The release-archive test skips because the original requirements PDF is not distributed.
- The full suite takes 15–25 minutes; the GPU parallel tests are the slowest.

Scientific checks of the five canonical checkpoints against the reference solvers (read-only):

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_pinn/test_pinn_scientific_validation.py tests/test_analytical_and_crank_nicolson.py tests/test_energy_conservation.py
```

`experiments/pinn/run_validation_suite.py --reeval-only` re-evaluates the checkpoints and **overwrites** their `metrics.json`, fields and plots in place; use it only on a copy if you want to compare.

## 9. GPU versus CPU

- Device selection is automatic: CUDA when PyTorch reports `torch.cuda.is_available()`, otherwise CPU. `GET /api/system/info` shows which one is used.
- Check your PyTorch build: `python -c "import torch; print(torch.__version__, torch.cuda.is_available())"`.
- The lock file installs CUDA 13.0 wheels, which need a recent NVIDIA driver; on a machine without a GPU the same build runs on the CPU.
- Canonical predictions are small and finish in seconds on either device. GPU benefits show in the benchmark suite (`experiments/benchmarks/`) and in training.
- Tests marked `hardware` assert the author's specific GPU and are skipped by `-m "not hardware"`.

## 10. Known limitations and troubleshooting

Limitations:

- Accuracy is audited only for the five canonical cases; custom runs are bounded and unvalidated.
- Local mode has no user accounts and binds to loopback; do not expose it to a network.
- Cloud mode (multi-user, GPU worker) needs your own PostgreSQL, object storage and OIDC provider; it is optional.
- The XPINN/cPINN domain-decomposition code is an experimental 1D prototype and is not in the UI.

| Problem | Fix |
|---|---|
| `requires-python` / version errors | Create the venv with Python **3.11** (not 3.12+). |
| CUDA wheel download fails or is very slow | Use option B in step 3 (CPU or PyPI build). |
| `torch.cuda.is_available()` is `False` on an NVIDIA machine | Update the NVIDIA driver, or keep using the CPU. |
| Frontend shows **Backend Offline** | Start the backend first; check <http://127.0.0.1:8000/api/health>. |
| Port 8000 or 5173 already in use | Stop the other program, or set `THERMOSIM_PORT` and `VITE_API_PROXY_TARGET` (backend), or pass another `--port` to Vite. |
| `npm ci` fails | Use Node 20+; delete `frontend/node_modules` and retry. |
| Playwright tests fail to launch a browser | See the browser notes in step 8. |
| A run is rejected with `429` | Too many queued runs; wait for the current ones to finish. |
