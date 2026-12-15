# TASK 006 — Package 3 Unit U6 Test Report

**Unit:** U6 (`D-12`, `R-01`)

## 1. TDD Red Phase (Before U6 Code Changes)

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/test_reliability_settings.py -v`  
- All **`16`** cases failed prior to implementing `BackendSettings.runs_dir`, `from_env()`, validation, startup settings log, and live-uvicorn `THERMOSIM_RUNS_DIR` isolation.

## 2. Green Phase & Regression Verification

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/ tests/test_package2_scientific_integrity.py tests/test_package2r_remediation.py tests/test_package2s_remediation.py tests/test_package2t_remediation.py -v`

- **Result:** **`64 passed in 41.92s`** (`0 failed`, `0 skipped`).
- **Targeted U6 Tests (`tests/test_backend/test_reliability_settings.py`, 17/17 PASSED):**
  - Default & `from_env()` field-by-field parity (`runs_dir=None` vs `<repo>/runs/backend`).
  - Overrides across all 12 `THERMOSIM_*` variables + empty `THERMOSIM_RUNS_DIR` disabling persistence (`runs_dir=None`).
  - 11 parametrized bad-value rejections raising `ValueError` with variable names (`0`, `abc`, negative, `nan`, bogus `THERMOSIM_LOG_LEVEL`), plus `THERMOSIM_OUTPUTS_DIR` lacking canonical checkpoints.
  - `backend_startup` effective-settings log verification and conditional `torch.set_num_threads` guard (`[]` when unset, `[4]` when configured).
  - Repository-wide test-harness guard asserting every `"thermosim.backend.app:app"` launch in `tests/` explicitly isolates `THERMOSIM_RUNS_DIR`.
- **Previous-Package & Phase A Regressions:** All `47/47` existing backend, U1–U5, and Package 2/2R/2S/2T tests passed cleanly alongside the 17 new U6 tests (`64/64`).
