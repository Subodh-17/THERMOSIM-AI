# TASK 006 — Package 3 Unit U1 Test Report

**Unit:** U1 (`D-07`, `G-22`, `G-29`)

## 1. TDD Red Phase (Before U1 Code Changes)

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/test_reliability_logging.py -v`  
- `test_u1_completed_job_logs_submitted_started_completed`: **FAILED** (`AssertionError: []`).
- `test_u1_failing_job_sanitizes_client_error_and_logs_traceback`: **FAILED** (leaked `C:\secret\internal\model_weights.pt` in client message).
- `test_u1_unhandled_route_exception_logs_traceback`: **FAILED** (no exception log record captured).
- `test_u1_services_execute_job_never_embeds_raw_exc_in_client_error`: **FAILED**.

## 2. Green Phase & Full Phase A + Package 2–2T Regression Run

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/ tests/test_package2_scientific_integrity.py tests/test_package2r_remediation.py tests/test_package2s_remediation.py tests/test_package2t_remediation.py -v`

- **Result:** **`47 passed in 43.01s`** (`0 failed`, `0 skipped`).
- **Targeted U1 Tests (`tests/test_backend/test_reliability_logging.py`, 4/4 PASSED):**
  1. `test_u1_completed_job_logs_submitted_started_completed` — `PASSED` (`caplog` captures `job_submitted`, `job_started`, `job_completed` with `job_id=` and `duration_s=`)
  2. `test_u1_failing_job_sanitizes_client_error_and_logs_traceback` — `PASSED` (client receives `Simulation failed: RuntimeError. See server log for job <id>.` without `C:\secret\...`; traceback & secret path captured in server logs)
  3. `test_u1_unhandled_route_exception_logs_traceback` — `PASSED`
  4. `test_u1_services_execute_job_never_embeds_raw_exc_in_client_error` — `PASSED`
- **Phase A + Scientific Regressions:** All `47/47` tests across `test_backend/` (`U1..U5` + existing API/scientific integration) and Package 2/2R/2S/2T passed cleanly.
