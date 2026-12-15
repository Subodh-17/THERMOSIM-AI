# TASK 006 — Package 3: Backend Reliability & Durability Implementation Report

**Date:** 2026-12-15  
**Branch / Base Commit:** `master` @ `cd6a6761eace95bb5b6d8d373cbe0075b6ee3335` (`cd6a676`)  
**Status:** Implemented & locally verified (`154 passed in 857.48s`; `npm --prefix frontend run build` passed in `58.58s`). **Awaiting independent review / commit authorization (not committed, pushed, or deployed).**

---

## 1. Execution Order & Approved Owner Decisions

Package 3 executed sequentially across all authorized units:
**`U2 -> U5 -> U4 -> U3 -> U1 -> U6 -> U7a -> U7b -> U7c -> U9 -> U10`** (`U8` `GET /api/simulations` was optional and deferred outside this authorization scope).

Approved decisions honored throughout:
1. **Persistence Engine (`OD-1`, ADR-004):** Stdlib SQLite WAL (`index.db`, `PRAGMA user_version = 1`) + atomic SHA-256 verified local `.npz` files in `src/thermosim/backend/store.py`; zero PostgreSQL or external queue dependencies.
2. **Crash / Restart Recovery (`OD-2`):** Any `queued` or `running` job found at startup is marked `failed` (`stage="interrupted"`, `error="job_interrupted"`); never auto-re-executed.
3. **Persistence Defaults (`OD-3`, `R-01`):** Enabled by default for module-level `app` via `BackendSettings.from_env()` (`THERMOSIM_RUNS_DIR` unset -> `<repo>/runs/backend`, `THERMOSIM_RUNS_DIR=""` -> `None`), while direct `BackendSettings()` keeps `runs_dir=None` so ephemeral tests stay isolated.
4. **Retention Caps (`OD-4`):** Retain `64` completed result `.npz` blobs (`max_stored_jobs`) and `1,000` SQLite job history rows (`max_job_history`), returning `HTTP 410 simulation_results_expired` when `.npz` files are evicted vs `404` for unknown job IDs.
5. **Compare Admission (`OD-5`):** `max_concurrent_compares=2` enforced via non-blocking `BoundedSemaphore` (`HTTP 429 too_many_compares`).
6. **Frontend Polling (`OD-8`):** Included `U9` retry/backoff + decoupled connectivity/banner state in `frontend/src/`.
7. **Git Policy (`OD-9`):** Remained on `master`; did not commit, push, or start Package 4. Zero scientific or solver modules touched (`protected_exit=0`).

---

## 2. Unit-by-Unit Summary

| Unit | Defects / Scope | Key Changes | Verification | Reports |
|---|---|---|---|---|
| **U2** | `D-02`, `D-03`, `D-09` | Added `abort_reason`, `deadline`, lock-guarded `_transition_locked`/`_transition`, `_abort_requested` wired into `train_pinn(cancel_check=...)`, abortable `_gpu()` lock via `_worker_local.job`, and `InterruptedError` mapping. | `test_reliability_abort.py` (`6/6 PASS`); `probe_baseline.py` §3 (`1.21s`), §5 (`0.06s`) | [U2 Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U2_IMPLEMENTATION_REPORT.md), [U2 Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U2_TEST_REPORT.md), [U2 Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U2_EVIDENCE.md) |
| **U5** | `D-05` | Added `shutdown_grace_s=10.0`, `BackendRuntime.shutdown(...)`, `SimulationManager.shutdown(...)` signalling active jobs with `abort_reason="shutdown"` and cancelling queued jobs as `failed/interrupted/job_interrupted`. | `test_reliability_shutdown.py` (`3/3 PASS`); `probe_baseline.py` §6 (`0.01s`) | [U5 Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U5_IMPLEMENTATION_REPORT.md), [U5 Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U5_TEST_REPORT.md), [U5 Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U5_EVIDENCE.md) |
| **U4** | `D-04`, part `D-13` | Added `max_concurrent_compares=2`, `BoundedSemaphore`, `try_acquire_compare()` / `release_compare()` / `compares_in_flight`, `429 too_many_compares` on `/compare`, and `HealthResponse.compares_in_flight`. | `test_reliability_compare_admission.py` (`3/3 PASS`); `probe_baseline.py` §4 | [U4 Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U4_IMPLEMENTATION_REPORT.md), [U4 Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U4_TEST_REPORT.md), [U4 Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U4_EVIDENCE.md) |
| **U3** | `D-06` | Replaced `asyncio.to_thread(job.done_event.wait)` + cancel-on-timeout in `api.py` with non-cancelling `asyncio.sleep` poll loop; removed unused `wait_s` blocking wait inside `submit_simulation`. | `test_reliability_wait.py` (`2/2 PASS`); `probe_baseline.py` §3 `wait_for_completion` | [U3 Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U3_IMPLEMENTATION_REPORT.md), [U3 Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U3_TEST_REPORT.md), [U3 Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U3_EVIDENCE.md) |
| **U1** | `D-07`, `G-22`, `G-29` | Added stdlib `thermosim.backend` structured `key=value` logging across startup, admission rejection, job lifecycle, compare, shutdown, and unhandled exceptions; sanitized client `execution_failed` string. | `test_reliability_logging.py` (`4/4 PASS`) | [U1 Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U1_IMPLEMENTATION_REPORT.md), [U1 Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U1_TEST_REPORT.md), [U1 Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U1_EVIDENCE.md) |
| **U6** | `D-12`, `R-01` | Added `BackendSettings` env configuration (`THERMOSIM_*`, `from_env()`, `__post_init__`, checkpoint validation, `torch_threads` opt-in knob); updated live test launches to isolate `THERMOSIM_RUNS_DIR`; documented in `README.md`. | `test_reliability_settings.py` (`17/17 PASS`) | [U6 Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U6_IMPLEMENTATION_REPORT.md), [U6 Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U6_TEST_REPORT.md), [U6 Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U6_EVIDENCE.md) |
| **U7a** | `JobStore` (ADR-004) | Created `src/thermosim/backend/store.py` (`index.db` WAL, `PRAGMA user_version = 1`, `backend.lock`, `insert_job`, conditional terminal-immutable `transition`, atomic `put_result`, SHA-256 `load_result`, `recover()`, two-tier `evict()`). | `test_store.py` (`6/6 PASS`) | [U7a Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U7A_IMPLEMENTATION_REPORT.md), [U7a Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U7A_TEST_REPORT.md), [U7a Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U7A_EVIDENCE.md) |
| **U7b** | `D-01`, `D-08`, `D-13` | Wired `JobStore` into `app.py` lifespan & `SimulationManager`; added `HealthResponse.store` & `recovered_interrupted_jobs`; implemented crash/restart recovery (`job_interrupted`), `410 simulation_results_expired`, and `409 simulation_results_corrupt`. | `test_reliability_persistence.py` (crash, eviction, corrupt/tampered `.npz`) | [U7b Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U7B_IMPLEMENTATION_REPORT.md), [U7b Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U7B_TEST_REPORT.md), [U7b Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U7B_EVIDENCE.md) |
| **U7c** | Reload & compare parity | Verified shared `_load_completed_snapshot` & `store.update_validation` across all 5 trainable canonical cases (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`), `/results` & `/compare` bit-identical parity after restart, and Case-2B `.npz` write/read overhead. | `test_reliability_persistence.py` (`5/5 PASS`) | [U7c Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U7C_IMPLEMENTATION_REPORT.md), [U7c Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U7C_TEST_REPORT.md), [U7c Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U7C_EVIDENCE.md) |
| **U9** | `D-14` | Added 5-attempt transient polling backoff (`[250, 500, 1000, 1500, 2000] ms`) on `network_unreachable`/`5xx`, immediate stop on `4xx`, `failed/polling_interrupted` state cleanup, and decoupled `connectionError` vs `bannerError` in `App.tsx`. | `test_package3_frontend_polling.py` (`1/1 PASS`) | [U9 Impl](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U9_IMPLEMENTATION_REPORT.md), [U9 Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U9_TEST_REPORT.md), [U9 Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U9_EVIDENCE.md) |
| **U10** | Final gate | Rebuilt frontend, executed full sequential `pytest`, reran `probe_baseline.py`, verified persistent §7/§8 restart/eviction and canonical hashes/protected tree. | **`154 passed in 857.48s`**, build `58.58s`, probes PASS | [U10 Test](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U10_TEST_REPORT.md), [U10 Evidence](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_U10_EVIDENCE.md) |

---

## 3. Code & Test File Inventory

### Modified Tracked Files (`git diff --stat -- src frontend tests README.md`: `13 files changed, 1049 insertions(+), 214 deletions(-)`)
- `src/thermosim/backend/services.py` (`+` / `-` total diff `914` lines)
- `src/thermosim/backend/core.py` (`162` lines)
- `src/thermosim/backend/app.py` (`62` lines)
- `src/thermosim/backend/api.py` (`22` lines)
- `src/thermosim/backend/schemas.py` (`3` lines)
- `frontend/src/App.tsx` (`71` lines)
- `frontend/src/api/client.ts` (`6` lines)
- `frontend/src/types/api.ts` (`3` lines)
- `README.md` (`11` lines)
- `tests/test_backend/test_api_routes_and_validation.py` (`6` lines)
- `tests/test_frontend_e2e.py` (`1` line)
- `tests/test_package2r_frontend.py` (`1` line)
- `tests/test_package2s_frontend.py` (`1` line)

### New Package 3 Code & Test Files (`10` files; `47` new tests)
- `src/thermosim/backend/store.py` (`446` lines)
- `tests/test_backend/test_store.py` (`277` lines)
- `tests/test_backend/test_reliability_abort.py` (`324` lines)
- `tests/test_backend/test_reliability_compare_admission.py` (`158` lines)
- `tests/test_backend/test_reliability_logging.py` (`111` lines)
- `tests/test_backend/test_reliability_persistence.py` (`309` lines)
- `tests/test_backend/test_reliability_settings.py` (`164` lines)
- `tests/test_backend/test_reliability_shutdown.py` (`189` lines)
- `tests/test_backend/test_reliability_wait.py` (`172` lines)
- `tests/test_package3_frontend_polling.py` (`255` lines)

---

## 4. Final Verification Snapshot

- `npm --prefix frontend run build`: **PASS** (`58.58s`)
- `.venv\Scripts\python.exe -m pytest -v --durations=15`: **PASS** (`154 passed in 857.48s (0:14:17)`, `0 failed`, `0 skipped`)
- `probe_baseline.py` + persistent §7/§8 + 6 canonical case check + `protected_exit=0`: **PASS**
- Updated governance artifacts: [TASK_006_PACKAGE_3_RISK_REGISTER.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_RISK_REGISTER.md), [TASK_006_GAP_AND_RISK_REGISTER.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_GAP_AND_RISK_REGISTER.md), [PROGRESS.md](file:///F:/wce%202027%20thermosim%20AI/PROGRESS.md).
