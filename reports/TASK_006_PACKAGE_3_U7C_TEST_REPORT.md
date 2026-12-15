# TASK 006 — Package 3 Unit U7c Test Report

**Unit:** U7c (`D-01` data part, `R-03`, `R-05`, `R-13`)

## 1. TDD Red Phase (Before U7c Result Wiring)

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/test_reliability_persistence.py -k "u7c" -v`  
- `test_u7c_restart_five_canonical_cases_bit_identical_results_and_compare_parity`: **FAILED** (`assert 410 == 200` on post-restart `/results`).
- `test_u7c_corrupt_npz_fails_closed_409_and_put_result_oserror_leaves_no_orphan`: **FAILED** (`put_result` not wired yet).

## 2. Green Phase & Full Backend + Package 2–2T Regression Run

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/ tests/test_package2_scientific_integrity.py tests/test_package2r_remediation.py tests/test_package2s_remediation.py tests/test_package2t_remediation.py -v`

- **Result:** **`75 passed in 57.22s`** (`0 failed`, `0 skipped`).
- **Targeted U7c Tests (`tests/test_backend/test_reliability_persistence.py`, 5/5 PASSED):**
  - `test_u7c_restart_five_canonical_cases_bit_identical_results_and_compare_parity` — `PASSED` (bit-identical `np.array_equal` fields, exact `energy_metrics` & `metadata`, exact `/compare` `metrics`, `energy_comparison`, and `validation_assessment` across restart for all 5 canonical cases `Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`).
  - `test_u7c_corrupt_npz_fails_closed_409_and_put_result_oserror_leaves_no_orphan` — `PASSED` (flipped byte triggers `409 simulation_results_corrupt` on `/results` and `/compare`; injected `OSError` marks job `failed/execution_failed` with zero stray `.npz`/`.tmp` files).
- **2D `Case-2B` (`101×101×101`) Persistence Overhead Probe:**
  - `bytes = 8,245,802`, `write_ms = 21.20 ms` (`< 100 ms`), `load_sha_ms = 38.73 ms`, `np.array_equal == True`.
