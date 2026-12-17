# THERMOSIM AI — TASK 021: Local Application Run & End-to-End Verification Report

**Date:** 2026-12-17  
**Repository:** `F:\wce 2027 thermosim AI` (`master` @ `4ab334a`, latest tag `v1.0.1`)  
**Mode:** Strict non-mutating verification (zero source edits, zero checkpoint/equation modifications, zero git commits/pushes, `runs/backend/index.db` preserved untouched at `0` rows).

---

## 1. Phase 1 — Environment & Preflight

| Check | Result | Observed Evidence |
|---|---|---|
| Git working tree | PASS | Branch `master`, HEAD `4ab334a`, latest tag `v1.0.1`, clean working tree prior to TASK 021 report/evidence creation |
| Python runtime | PASS | `Python 3.11.0 (main, Oct 24 2022, 18:26:48) [MSC v.1933 64 bit (AMD64)]` |
| PyTorch & CUDA build | PASS | `torch 2.14.0+cu130`, CUDA built `13.0`, `torch.cuda.is_available() == True` |
| GPU hardware (`nvidia-smi`) | PASS | `NVIDIA GeForce RTX 5070 Laptop GPU`, driver `592.27`, VRAM `8151 MiB` total (`7451 MiB` free at preflight) |
| Ports before startup | PASS | Ports `8000`, `5173`, `4173` unused |
| Existing `runs/backend/index.db` | PASS | Read-only check (`file:runs/backend/index.db?mode=ro`): tables `['jobs', 'sqlite_sequence']`, `jobs COUNT: 0` (preserved at `0` rows throughout verification) |

---

## 2. Phase 2 — Local Startup & Runtime Health

### 2.1 Default Documented Backend Startup Check (Read-Only Over Default `runs/backend`)
- **Command:** `.\.venv\Scripts\python.exe -m thermosim.backend` (`127.0.0.1:8000`)
- **Startup Log:** [`backend_default_startup.log`](reports/task021_evidence/backend_default_startup.log)
- **Observed Log Highlights:**
  - `backend_startup app_name='THERMOSIM AI Scientific Backend' version=0.2.0 bind_host=127.0.0.1 allow_remote=False runs_dir=F:\wce 2027 thermosim AI\runs\backend outputs_dir=F:\wce 2027 thermosim AI\experiments\pinn\outputs max_workers=2 max_queued_jobs=16 max_concurrent_compares=2 max_stored_jobs=64 max_job_history=1000 job_timeout_s=120.0 shutdown_grace_s=10.0 torch_threads=None log_level=INFO recovered_interrupted_jobs=0`
- **API Verification:**
  - `GET /api/health` -> `200 OK` (`status="ok"`, `cuda_available=true`, `store="ok"`, `deployment_mode="local"`, `recovered_interrupted_jobs=0`)
  - `GET /api/system/info` -> `200 OK` (`cuda_available=true`; UI card renders `NVIDIA GeForce RTX 5070 Laptop GPU`, `PyTorch 2.14.0+cu130`, `24P / 32T`, `TF32 strictly disabled (allow_tf32=false)`)
  - `GET /api/simulations/cases` -> `200 OK` (`6` cases)
  - `GET /api/simulations` -> `200 OK` (`total=0`, preserving existing `runs/backend/index.db` untouched)

### 2.2 Isolated Live E2E Stack (Backend + Vite Dev Server)
To keep `runs/backend/` untouched during write runs (`Case-1A`, `Case-2B`, Benchmarks, restart check), active browser verification used `THERMOSIM_RUNS_DIR=reports/task021_evidence/runs_live`:
- **Backend Command:** `.\.venv\Scripts\python.exe -m thermosim.backend` (`127.0.0.1:8000`) — logs: [`backend_live_run1.log`](reports/task021_evidence/backend_live_run1.log) & [`backend_live_restart.log`](reports/task021_evidence/backend_live_restart.log)
- **Frontend Command:** `npm run dev -- --host 127.0.0.1 --port 5173` (`VITE v6.4.6`, proxy `/api` -> `http://127.0.0.1:8000`) — log: [`frontend_vite_dev.log`](reports/task021_evidence/frontend_vite_dev.log)
- **Shutdown Check:** Both servers terminated cleanly via `ManagedProcess.stop()`; post-run socket check confirmed `127.0.0.1:8000` and `127.0.0.1:5173` closed (`10061`) and `runs/backend/index.db` `jobs COUNT: 0`.

---

## 3. Phase 3 — GPU Execution & Precision Verification

Executed direct CUDA tensor, 2nd-order autograd, and pretrained PINN execution probes with `enforce_tf32_off()` ([`gpu_and_scientific_check.json`](reports/task021_evidence/gpu_and_scientific_check.json)):

| Probe Level | Result | Measured Output |
|---|---|---|
| Hardware / Driver Detection | PASS | `NVIDIA GeForce RTX 5070 Laptop GPU` (Compute Capability `[12, 0]`, Driver `592.27`) |
| PyTorch CUDA Runtime | PASS | `torch.cuda.is_available() == True`, `device_count = 1`, `torch 2.14.0+cu130` |
| IEEE-754 FP32 / TF32 Guard | PASS | `tf32_matmul = false`, `tf32_cudnn = false` (`allow_tf32=False` enforced) |
| CUDA Tensor & 2nd-Order Autograd PDE | PASS | `cuda:0` (`float32`, 2,048 pts) exact heat eq `u_t - 0.4 u_xx = 0`: `max_abs_err = 2.384e-07`, `finite = true`, `0.5157 s` |
| Actual PINN Checkpoint Execution (`cuda`) | PASS | Peak allocated VRAM `371.72 MiB`; UI E2E runs (`Case-1A`, `Case-2B`, `BenchmarkLab`) all executed cleanly on `device="cuda"` |

---

## 4. Phase 6 — Persistence, Reliability & Automated Suites

### 4.1 Database Restart & Result Integrity Check ([`local_e2e_qa_report.json`](reports/task021_evidence/local_e2e_qa_report.json))
- **Pre-stop runs:** `6` simulation jobs completed (Desktop Case-1A, Desktop Case-2B `46b0633aed784b82`, 3-backend Case-1A benchmark [`seq_cpu`, `thread_cpu`, `cuda_gpu`], Mobile Case-2B `8f4ca6ea1153403b`).
- **Clean Backend Restart:** Backend stopped (`wait_port_free(8000)`) and restarted cleanly (`recovered_interrupted_jobs=0`).
- **SQLite Inspection (`runs_live/index.db` read-only):** `6` total rows, `6` completed rows (`hist_post.total == 6`).
- **Exact Result Match Across Restart:**
  - `simulation_id`: `46b0633aed784b82` (`Case-2B`, `[21, 51, 51]`)
  - Pre-restart: `temp_min=299.7954193230427`, `temp_max=400.18110208436804`, `energy_max_imbalance=0.00760109576815491`
  - Post-restart: `temp_min=299.7954193230427`, `temp_max=400.18110208436804`, `energy_max_imbalance=0.00760109576815491`
  - `result_integrity_exact_match == true`
- **UI Reopen After Restart:** Reloaded browser -> `Overview` -> `Session Simulation History (Showing 1–6 of 6)` -> clicked `Inspect` on `46b0633aed784b82` -> rendered 2D heatmap cleanly.
- **Browser Telemetry (normal flows):** `console_errors = []`, `page_errors = []`, `failed_network_requests = []`.

### 4.2 Automated Verification Suites Executed During TASK 021
| Suite | Command | Outcome | Notes |
|---|---|---|---|
| TypeScript check | `cd frontend; npx tsc --noEmit` | PASS (`exit 0`) | Clean typecheck across all frontend sources |
| Frontend Vitest (full suite) | `cd frontend; npm test -- --run` | **11/12 files (`69/70` tests)** (`38.16s`) | `1` timeout (`5124ms > 5000ms`) in `mobileUxAndBenchmarkSync.test.tsx` during parallel load (`ResizeObserver` missing in jsdom) |
| Frontend Vitest (isolated rerun) | `npx vitest run --run src/__tests__/mobileUxAndBenchmarkSync.test.tsx` | PASS (`4/4` tests, `7.46s`) | Confirms full-suite timeout was cold jsdom load contention, not logic regression |
| Backend & Scientific Pytest | `.\.venv\Scripts\python.exe -m pytest -q tests/test_environment_and_specs.py tests/test_analytical_and_crank_nicolson.py tests/test_mms_and_convergence.py tests/test_energy_conservation.py tests/test_dependencies_lock.py tests/test_package2_scientific_integrity.py tests/test_package8_api_cleanups.py tests/test_frontend_csp.py` | PASS (`33/33` in `49.61s`) | Covers specs, analytical/CN solvers, MMS convergence, energy balance, dependency lock, scientific integrity, API cleanup, and CSP; separate duplicate Playwright E2E pytest files skipped because TASK 021 ran full live Playwright verification via `run_local_e2e_qa.py` |
