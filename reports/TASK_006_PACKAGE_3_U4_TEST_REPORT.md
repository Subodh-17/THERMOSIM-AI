# TASK 006 — Package 3 Unit U4 Test Report

**Unit:** U4 (`D-04`, partial `D-13`)

## 1. TDD Red Phase (Before U4 Code Changes)

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/test_reliability_compare_admission.py -v`  
- `test_u4_compare_admission_cap_and_health_count`: **FAILED** (`TypeError: BackendSettings.__init__() got an unexpected keyword argument 'max_concurrent_compares'`).
- `test_u4_compare_exception_releases_slot_cleanly`: **FAILED** (`TypeError: BackendSettings.__init__() got an unexpected keyword argument 'max_concurrent_compares'`).

## 2. Green Phase & Regression Run (Including Playwright `test_package2s_frontend`)

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/ tests/test_package2_scientific_integrity.py tests/test_package2r_remediation.py tests/test_package2s_remediation.py tests/test_package2t_remediation.py tests/test_package2s_frontend.py -v`

- **Result:** **`42 passed in 75.65s (0:01:15)`** (`0 failed`, `0 skipped`).
- **Targeted U4 Tests (`tests/test_backend/test_reliability_compare_admission.py`, 3/3 PASSED):**
  1. `test_u4_compare_admission_cap_and_health_count` — `PASSED` (2 concurrent compares held `compares_in_flight == 2`, 3rd compare rejected HTTP `429 too_many_compares`, dropped back to `0` upon release)
  2. `test_u4_compare_exception_releases_slot_cleanly` — `PASSED` (injected `RuntimeError` released semaphore slot cleanly; subsequent compare returned `200`)
  3. `test_u4_canonical_five_cases_compare_parity` — `PASSED` (all 5 canonical PINN cases passed comparison thresholds and cleared `compares_in_flight == 0`)
- **Playwright Frontend & Backend Regressions:** `test_package2s_cross_run_compare_race_and_l1_l5_isolation` (`PASSED`) + all backend, U2, U5, and Package 2/2R/2S/2T tests (`42/42 PASSED`).
