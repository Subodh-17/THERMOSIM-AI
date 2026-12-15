# TASK 006 — Package 3R: Remediation Verification & Test Report

**Date:** 2026-12-15  
**Branch / Base Commit:** `master` @ `cd6a6761eace95bb5b6d8d373cbe0075b6ee3335` (`cd6a676`)  
**Scope:** Verification executed after the final code/test edit across TypeScript compilation, Vite production bundling, targeted `M-1`–`M-4` tests, Package 2–2T tests, Package 3 tests, complete sequential `pytest` suite (`157 passed`), original `probe_baseline.py`, and persistent store probes.

---

## 1. Frontend TypeScript Check & Production Build

- **Command:** `npm --prefix frontend run build` (`tsc --noEmit && vite build`)
- **Result:** **PASS** (exit code `0`)
- **Output:** `✓ 1638 modules transformed.`, `✓ built in 23.61s` (`dist/index.html 0.62 kB`, `dist/assets/index-DT3Em_du.css 27.56 kB`, `dist/assets/index-2y1ThDxW.js 5,195.80 kB`).

---

## 2. Complete Sequential Pytest Suite (Covers Targeted M-1..M-4, Package 2–2T, Package 3, and Scientific Core)

- **Command:** `.venv\Scripts\python.exe -m pytest -v --durations=15`
- **Result:** **PASS — `157 passed in 397.43s (0:06:37)`** (`157 collected`, `0 failed`, `0 skipped`)

### Coverage Breakdown Observed Within `task-4250`

1. **Targeted `M-1` (`tests/test_backend/test_reliability_persistence.py`):** `7/7 PASSED`
   - Includes `test_m1_reloaded_and_memory_evicted_job_writes_back_monotonic_fail_and_is_sticky` (restart reload + memory-only eviction without restart + `/status`/`/metadata`/`/results`/post-restart sticky fail) and `test_m1_concurrent_competing_compares_against_reloaded_job_never_clobber_fail` (barrier-gated passing vs failing concurrent compares).
2. **Targeted `M-2` (`tests/test_backend/test_reliability_logging.py`):** `5/5 PASSED`
   - Includes `test_m2_live_uvicorn_subprocess_logs_startup_jobs_compare_and_shutdown_without_duplicates` (real uvicorn subprocess stdout/stderr confirming non-duplicate `backend_startup`, `job_submitted`/`started`/`completed`/`cancelled`/`timeout`/`failed`, `compare_admitted`/`started`/`completed`, `shutdown_*`, `backend_shutdown_*` lines and sanitized HTTP `execution_failed` response).
3. **Targeted `M-3` (`tests/test_package3_frontend_polling.py`):** `1/1 PASSED` (`99.09s`)
   - `test_m3_frontend_truthful_polling_restart_20s_failure_reconnect_and_run_switch`: covers (1) transient network abort -> neutral `reconnecting` -> recovery; (2) real `uvicorn` graceful stop + **20.5 s** downtime + restart -> stays `reconnecting` (no red `failed`), recovers `job_interrupted`; (3) genuine `execution_failed` server response -> red chip & banner; (4) `404` non-retryable neutral `status unavailable` (`Run Simulation` re-enabled) + retry-exhausted `status unavailable` -> automatic `/api/health` recovery; (5) AbortController socket cancellation (`5a`) + delayed-settled HTTP 200 payload dropped cleanly after run switch (`5b`).
4. **Targeted `M-4` (`tests/test_backend/test_reliability_shutdown.py`):** `3/3 PASSED`
   - Includes genuine Windows `CREATE_NEW_PROCESS_GROUP` + `CTRL_BREAK_EVENT` live `uvicorn` subprocess graceful shutdown (`test_u5_live_uvicorn_subprocess_shutdown_prompt_and_clean`, `6.68s`) verifying pre-restart `index.db` `failed/interrupted/job_interrupted` and post-restart `recovered_interrupted_jobs == 0`, while keeping hard-kill crash recovery isolated in `test_u7b_hard_crash_recovery_marks_running_job_interrupted`.
5. **Package 2–2T Regression (`test_package2_scientific_integrity.py`, `test_package2r_remediation.py`, `test_package2r_frontend.py`, `test_package2s_remediation.py`, `test_package2s_frontend.py`, `test_package2t_remediation.py`):** `All PASSED` (`0` skipped).
6. **Package 3 Regression (`test_store.py`, `test_reliability_*.py`, `test_frontend_e2e.py`):** `All PASSED` (`0` skipped).

---

## 3. Baseline Probes & Persistent Recovery / Canonical Checks

1. **Original `reports/task006_package3_evidence/probe_baseline.py`:** `probe_baseline_exit=0`
   - `§2` Cancel: `pinn_train cpu` cancelled `0.05 s`; `Case-2B reference` cancelled `0.16 s`.
   - `§3` Timeout (`1.0 s`): `pinn_train cpu -> failed stage=timeout err=simulation_timeout wall=1.07s`; `wait_for_completion past timeout` returned `running` after `1.00 s` and job ended `simulation_timeout`.
   - `§4` Compare admission: `8 concurrent compares while queue full: statuses=[200, 429] total 0.9s` (`health active=1 queued=1`, threads `148->160`).
   - `§5` GPU lock cancel: `cancelled at 1s -> terminal cancelled after 0.05s more`.
   - `§6` Lifespan shutdown: `blocked for 0.01s`.
2. **Persistent `JobStore` Restart & Eviction Probes (`P7`/`P8`):**
   - `P7 persistent restart: 200 completed pass_with_limitations`
   - `P8 persistent eviction: old_status= 200 old_results= 410 simulation_results_expired | latest= 200`
3. **Protected Scientific Modules, Canonical Cases, PDF Checksum, Git Status:**
   - All 6 canonical cases unchanged (`Case-0 pass validated=True`, `Case-1A pass_with_limitations validated=True`, `Case-1B pass validated=True`, `Case-1C reference_only validated=False`, `Case-2A pass validated=True`, `Case-2B pass_with_limitations validated=True`).
   - Canonical checkpoint/metrics hashes unchanged; PDF SHA-256 unchanged (`7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`); `protected_exit=0`; `runs/` absent; `master` @ `cd6a676`.
