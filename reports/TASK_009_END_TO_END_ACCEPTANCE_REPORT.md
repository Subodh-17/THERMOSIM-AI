# TASK 009 — End-to-End Product, Security & Deployment Acceptance Report

**Audit Date:** 2026-12-16  
**Audited Revision:** `97b2db5a78bf946031c79d0fd7e682f846c284e2` (`master`)

---

## 1. Workstream 4 — Full Product Workflow Verification (On `97b2db5`)

Every end-to-end user workflow was exercised freshly in TASK 009 across the full sequential `pytest` suite (**`216 passed in 1281.16s`**) and frontend checks (**`tsc --noEmit` 0 errors**, **Vitest `7/7` files / `33/33` tests in `22.66s`**, **`vite build` in `51.51s`** with `96.74 kB` gzip entry chunk):

| Workflow Capability | Verification Suites Executed Freshly on `97b2db5` | Key Observed Behavior |
|---|---|---|
| **Case Selection & Configuration** | `test_api_routes_and_validation.py`, `test_frontend_e2e.py`, `test_package2r_frontend.py`, `test_package8_api_cleanups.py` | 6 canonical cases listed (`Case-1C` marked Reference-Only); strict odd-grid, positive SI, and `DomainSchematic` parameter controls; custom smooth vs step Dirichlet $t=0$ classification (`G-30`). |
| **Prediction & On-Demand Training** | `test_backend_scientific_integration.py`, `test_fullstack_integration.py`, `test_frontend_e2e.py` | Pretrained canonical CPU/GPU runs (`heat_pinn`, `step_lifted`), reference solvers, and on-demand custom Adam training (`unvalidated` label). |
| **Progress, Cancel, Timeout & Recovery** | `test_reliability_abort.py`, `test_reliability_shutdown.py`, `test_package3_frontend_polling.py`, `test_package5_history_e2e.py` | Cooperative mid-training cancellation (`cancel_check` stops training in `< 1.5s`), deadline timeout (`simulation_timeout`), graceful Windows `CTRL_BREAK_EVENT` shutdown (`job_interrupted` state), and bounded polling backoff (`250ms..4s`) surviving `20s+` backend restarts cleanly without stale-response bleed. |
| **Persistent Run History & Lifecycle** | `test_store.py`, `test_history_api.py`, `test_reliability_persistence.py`, `test_package5_history_e2e.py` | SQLite WAL `index.db` + atomic `.npz` SHA-256 verification; paginated `GET /api/simulations` (`1<=limit<=100`); reload restoration; explicit `410 result_expired` (evicted `.npz`), `409 result_corrupt` (tampered/missing `.npz`, sticky across refresh), and `job_interrupted` states. |
| **Visualisation, Themes & Accessibility** | `test_package4_frontend_qa.py`, `components.test.tsx`, `qa_screenshots_package4_after/` | 2D Heatmap, 3D Surface, 1D Space-Time, timeline Play/Pause/speed, slice sliders, 2×2 scientific charts, `PanelErrorBoundary` WebGL recovery, Dark/Light themes synced with Plotly, mobile (`390x844`) & tablet (`768x1024`) layouts, **`0` `axe-core` WCAG violations** across tested views. |
| **Reference Comparison & Concurrency** | `test_package2s_remediation.py`, `test_package2t_remediation.py`, `test_reliability_compare_admission.py` | Analytical & Crank–Nicolson comparisons with coarse/non-authoritative CN warnings (`G-18`/`G-19`), admission semaphore cap (`max_concurrent_compares=2`, `429 too_many_compares`), `CheckpointCache` immutable byte-snapshot load (zero TOCTOU). |
| **Binary Transport & Exports** | `test_binary_transport.py`, `binaryTransport.test.ts`, `csvExport.test.ts`, `test_package6_transport_e2e.py` | `TSIM` v1 8-byte aligned `application/octet-stream` (`float32` preview `-77.8%` `/results` & `-79.2%` `/compare` measured in `TASK_006_PACKAGE_6_BENCHMARK_REPORT.md` and functionally re-verified on `97b2db5`; `0.0 K` `float64` lossless parity on `"Load Full Resolution"` and `<= 60k` grids), JSON & CSV provenance exports. |

*(Screenshot note: Existing desktop/tablet/mobile visual QA captures are retained in `reports/qa_screenshots_task005B/`, `reports/qa_screenshots_task005C/`, and `reports/qa_screenshots_package4_before|after/`; live Playwright E2E test runs in TASK 009 executed against ephemeral `test-artifacts/` runs without overwriting historical screenshot directories.)*

---

## 2. Workstream 5 — Security, Reproducibility & Deployment Audit (On `97b2db5`)

| Control Area | Fresh Verification Result on `97b2db5` | Verified Scope & Remaining Limitations |
|---|---|---|
| **Dependency Lock & Python 3.11 `.venv`** | `pip check` exit `0` (`No broken requirements found.`); `test_dependencies_lock.py` (`3 passed`) | `requirements.lock.txt` locks 49 Windows + 19 Linux CUDA 13.0/Triton packages + `-e .`; `pyproject.toml` cleanly separates core / `dev` (`pytest`, `hypothesis`) / `backend` / `e2e`. **Limitation:** Clean-venv resolution verified via `uv pip install --dry-run` (`50` Windows pkgs in `3.37s`, `67` Linux pkgs in `2.47s`), not full multi-GB download extraction on an empty host; macOS lacks `+cu130` wheels (`Option A` lockfile does not apply on macOS). |
| **CUDA Environment Integrity** | `torch 2.14.0+cu130`, `CUDA: True` (`NVIDIA GeForce RTX 5070 Laptop GPU`) | Preserved `--extra-index-url https://download.pytorch.org/whl/cu130`; `README.md` explicitly warns against default-PyPI CPU `torch` fallback. |
| **Loopback Default & Bind Safety (`G-28`)** | `test_bind_security.py` (`39 passed` incl. live Uvicorn/`thermosim.backend` subprocess tests) | Defaults to `127.0.0.1:8000` (backend + Vite `server`/`preview`); blocks `0.0.0.0`, `::`, LAN IPs across `THERMOSIM_HOST`, `UVICORN_HOST`, CLI `--host`, and programmatic `uvicorn.Server` unless `THERMOSIM_ALLOW_REMOTE=1`. **Known non-blocking edge cases (`L-P7-01..03`):** Uvicorn `--workers > 1` / `--reload` (unsupported with single-process store/`gpu_lock`) calls `bind_socket()` in supervisor before worker failure; programmatic `lifespan="off"` bypasses lifespan; env refusals exit at import time (`exit 1` instead of `main()` `exit 2`). |
| **Auth / TLS / Deployment Boundary** | Inspected `app.py`, `core.py`, `README.md` | **Critical operational limitation:** THERMOSIM AI has **no authentication, user accounts, RBAC, or TLS**. `THERMOSIM_ALLOW_REMOTE=1` is a fail-safe opt-in flag, **NOT** security; remote deployment requires TLS termination, authenticated reverse proxy, restricted `THERMOSIM_CORS_ORIGINS`, and firewall controls. |
| **Error Sanitization & Logging** | `test_reliability_logging.py`, `app.py`, `services.py` | Unhandled exceptions and simulation failures return sanitized `ErrorResponse` payloads (`type(exc).__name__`), keeping full stack traces in `thermosim.backend` logs without duplicate handlers. |
| **Persistence, Recovery & Cleanup** | `test_store.py`, `test_reliability_persistence.py`, `test_test_infrastructure.py` (`7 passed`) | Single-instance OS file lock prevents dual writers sharing `runs_dir`; startup marks interrupted running jobs cleanly; `ManagedProcess` Windows Job Objects prevent orphaned server processes (`0` leaked processes post-run, root `runs/` absent). |
