# TASK 006 — Package 2T Test Report

**Baseline:** `17f40a498bea2a4e776cf219288caa1631394e9d` (`master`)  
**Scope:** All checks below executed cleanly **after the final Package 2T code and test edits**. No skipped tests, no relaxed assertions, and no code modifications occurred after the full build and `pytest` run.

---

## 1. Frontend Build Verification

Command: `npm --prefix frontend run build` (`tsc --noEmit && vite build`)

- **Exit code:** `0`
- **Build time:** `✓ built in 23.49s` (`vite v6.4.6`)
- **Modules:** `✓ 1638 modules transformed.`
- **Artifacts emitted:**
  - `dist/index.html` (`0.62 kB │ gzip: 0.41 kB`)
  - `dist/assets/index-CSy8eTM9.css` (`27.01 kB │ gzip: 5.47 kB`)
  - `dist/assets/index-CULYS2Uo.js` (`5,189.68 kB │ gzip: 1,569.06 kB`)

---

## 2. Targeted Package 2T Remediation Tests

Command: `.venv\Scripts\python.exe -m pytest tests/test_package2t_remediation.py -v`

- **Result:** **`2 passed in 4.53s`** (`0 failed`, `0 skipped`)
- **Cases executed:**
  1. `tests/test_package2t_remediation.py::test_nm1_checkpoint_cache_single_snapshot_and_toctou` — `PASSED`
  2. `tests/test_package2t_remediation.py::test_nm2_numerical_201_vs_401_refinement_and_regression` — `PASSED`

---

## 3. Full Repository Test Suite

Command: `.venv\Scripts\python.exe -m pytest -v --durations=15`

- **Result:** **`107 passed in 259.02s (0:04:19)`** (`0 failed`, `0 skipped`, `107 collected`)
- **Includes:** All Package 1, 2, 2R, 2S, 2T, physics/MMS/conservation, PINN autograd/scientific/step-lifted, parallel CPU/DDP/CUDA, backend API/Uvicorn, and real Playwright browser E2E suites.
- **Selected Package 2T test entries observed verbatim:**
  - `tests/test_package2t_remediation.py::test_nm1_checkpoint_cache_single_snapshot_and_toctou PASSED [ 55%]`
  - `tests/test_package2t_remediation.py::test_nm2_numerical_201_vs_401_refinement_and_regression PASSED [ 56%]`
  - `tests/test_backend/test_api_routes_and_validation.py::test_checkpoint_cache_reuses_loaded_models PASSED [ 11%]`
  - `tests/test_package2s_remediation.py::test_fm3_401_step_refinement_enforcement PASSED [ 51%]`

### Slowest 15 Test Durations (Verbatim)

| Duration | Test |
|---|---|
| `44.39s` | `tests/test_frontend_e2e.py::test_frontend_real_backend_e2e_and_visual_qa` |
| `39.15s` | `tests/test_package2r_frontend.py::test_package2r_frontend_badges_polling_race_and_csv_provenance` |
| `35.35s` | `tests/test_package2s_frontend.py::test_package2s_cross_run_compare_race_and_l1_l5_isolation` |
| `32.07s` | `tests/test_pinn/test_pinn_scientific_validation.py::test_live_pinn_training_case_0` |
| `15.37s` | `tests/test_pinn/test_step_lifted_integration.py::test_parallel_training_and_validation_runner_step_lifted` |
| `8.90s` | `tests/test_pinn/test_step_lifted_integration.py::test_parallel_prediction_modes_on_step_lifted_model` |
| `8.82s` | `tests/test_parallel/test_parallel_prediction.py::test_empty_grid_and_mp_capacity_error_handling` |
| `7.87s` | `tests/test_package2r_remediation.py::test_l1_case2b_full_201_step_cache_accuracy_and_upsampling` |
| `7.74s` | `tests/test_parallel/test_parallel_training_and_benchmarks.py::test_ddp_cpu_training_matches_sequential_cpu_parameters` |
| `5.16s` | `tests/test_parallel/test_parallel_prediction.py::test_parallel_prediction_modes_ordering_and_parity` |
| `4.91s` | `tests/test_backend/test_api_routes_and_validation.py::test_uvicorn_live_server_startup_and_health` |
| `4.64s` | `tests/test_parallel/test_parallel_training_and_benchmarks.py::test_empty_shard_weighted_loss_no_nan_and_cli_happy_path` |
| `4.04s` | `tests/test_pinn/test_pinn_scientific_validation.py::test_pinn_determinism_tf32_and_checkpoint_roundtrip` |
| `3.87s` | `tests/test_parallel/test_parallel_training_and_benchmarks.py::test_subprocess_worker_failure_raises_cleanly` |
| `3.84s` | `tests/test_pinn/test_pinn_scientific_validation.py::test_canonical_checkpoints_scientific_and_conservation_gates[Case-2B-0.03-0.015]` |
