# TASK 006 — Package 3 Unit U2 Test Report

**Unit:** U2 (`D-02`, `D-03`, `D-09`)

## 1. TDD Red Phase (Before U2 Code Changes)

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/test_reliability_abort.py -k "timeout_aborts or cancel_during" -v`  
- `test_u2_timeout_aborts_real_cpu_training_promptly`: **FAILED** (`AssertionError: Timed out waiting for job ... to finish` after full ~35.7 s run with `job_timeout_s=1.0`, reproducing D-02).
- `test_u2_cancel_during_training_still_cancels`: **PASSED**.
- Initial full 6-test collection also failed with `AttributeError: 'SimulationManager' object has no attribute '_abort_requested'` and commit-deadline discard (`AssertionError: assert 'failed' == 'completed'`).

## 2. Green Phase & Previous-Package Regression Run

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/ tests/test_package2_scientific_integrity.py tests/test_package2r_remediation.py tests/test_package2s_remediation.py tests/test_package2t_remediation.py -v`

- **Result:** **`35 passed in 31.89s`** (`0 failed`, `0 skipped`, `0 warnings`).
- **Targeted U2 Tests (`tests/test_backend/test_reliability_abort.py`, 6/6 PASSED):**
  1. `test_u2_abort_requested_truth_table_and_locked_transitions` — `PASSED`
  2. `test_u2_timeout_aborts_real_cpu_training_promptly` — `PASSED` (real CPU training with `job_timeout_s=1.0` ended `failed/timeout/simulation_timeout` in `< 3.5 s`)
  3. `test_u2_cancel_during_training_still_cancels` — `PASSED`
  4. `test_u2_cancel_unblocks_job_waiting_on_gpu_lock_and_frees_worker` — `PASSED` (CUDA job blocked behind held `gpu_lock` cancelled in `< 1.0 s`, freeing the worker for a CPU reference job while `gpu_lock` remained held)
  5. `test_u2_commit_preserves_completed_work_if_only_deadline_elapsed_during_commit` — `PASSED`
  6. `test_u2_fixed_seed_pinn_train_parity_with_deadline_check` — `PASSED` (identical parameter SHA-256 hash)
- **Previous-Package Regressions:** `test_api_routes_and_validation.py` (6/6), `test_backend_scientific_integration.py` (4/4), `test_package2_scientific_integrity.py` (5/5), `test_package2r_remediation.py` (6/6), `test_package2s_remediation.py` (6/6), `test_package2t_remediation.py` (2/2) — all `PASSED`.
