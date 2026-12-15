# TASK 006 — Package 3 Unit U7b Test Report

**Unit:** U7b (`D-01` status/metadata, `D-08`)

## 1. TDD Red Phase (Before U7b Wiring)

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/test_reliability_persistence.py -k "not hard_crash" -v`  
- `test_u7b_restart_preserves_completed_status_and_identical_metadata`: **FAILED** (`KeyError: 'store'`).
- `test_u7b_eviction_keeps_status_metadata_and_returns_410_for_results`: **FAILED** (`assert 404 == 200`).

## 2. Green Phase & Regression Verification

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/ tests/test_package2_scientific_integrity.py tests/test_package2r_remediation.py tests/test_package2s_remediation.py tests/test_package2t_remediation.py -v`

- **Result:** **`73 passed in 51.29s`** (`0 failed`, `0 skipped`).
- **Targeted U7b Tests (`tests/test_backend/test_reliability_persistence.py`, 3/3 PASSED):**
  1. `test_u7b_restart_preserves_completed_status_and_identical_metadata` — `PASSED` (fresh app on same `runs_dir` returns identical `/status`, JSON-identical `/metadata`, `/health.store == "ok"`, `404` on unknown IDs)
  2. `test_u7b_hard_crash_recovery_marks_running_job_interrupted` — `PASSED` (live `uvicorn` subprocess running 2000-step CPU training killed via process-tree `kill()`; restart recovers `failed/interrupted/job_interrupted`, `scientifically_validated == False`, `/health.recovered_interrupted_jobs == 1`)
  3. `test_u7b_eviction_keeps_status_metadata_and_returns_410_for_results` — `PASSED` (`max_stored_jobs=2` with 3 runs keeps `/status` 200 and `/metadata` 200 on oldest run, returns `410 simulation_results_expired` on `/results`, and keeps `404` for nonexistent IDs)
- **Disabled Store & Scientific Regressions:** All `70/70` remaining backend and Package 2/2R/2S/2T tests passed unchanged with `BackendSettings()` (`runs_dir=None`).
