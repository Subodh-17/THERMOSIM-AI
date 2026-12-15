# TASK 006 — Package 3 Unit U5 Test Report

**Unit:** U5 (`D-05`)

## 1. TDD Red Phase (Before U5 Code Changes)

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/test_reliability_shutdown.py -k "not live_uvicorn" -v`  
- `test_u5_shutdown_aborts_real_cpu_training_and_queued_jobs_promptly`: **FAILED** (`AssertionError: Lifespan shutdown blocked for 29.89s (expected < 3.0s)`).
- `test_u5_shutdown_respects_grace_bound_on_uninterruptible_stub`: **FAILED** (`TypeError: BackendSettings.__init__() got an unexpected keyword argument 'shutdown_grace_s'`).

## 2. Green Phase & Previous-Package Regression Run

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/ tests/test_package2_scientific_integrity.py tests/test_package2r_remediation.py tests/test_package2s_remediation.py tests/test_package2t_remediation.py -v`

- **Result:** **`38 passed in 37.39s`** (`0 failed`, `0 skipped`, `0 warnings`).
- **Targeted U5 Tests (`tests/test_backend/test_reliability_shutdown.py`, 3/3 PASSED):**
  1. `test_u5_shutdown_aborts_real_cpu_training_and_queued_jobs_promptly` — `PASSED` (real CPU training + queued job both reached `failed/interrupted/job_interrupted` and lifespan exited `< 3.0 s`)
  2. `test_u5_shutdown_respects_grace_bound_on_uninterruptible_stub` — `PASSED` (stub ignoring abort bounded exit to `<= grace_s + 1.0 s`)
  3. `test_u5_live_uvicorn_subprocess_shutdown_prompt_and_clean` — `PASSED` (live uvicorn subprocess stopped cleanly within `<= 12.0 s`, `leaked_pids == []`, port freed cleanly)
- **Previous-Package Regressions:** All backend, U2, and Package 2/2R/2S/2T tests passed (`35/35` prior + `3/3` U5 = `38/38`).
