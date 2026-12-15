# TASK 006 — Package 3 (Unit U10): Final Verification Test Report

**Date:** 2026-12-15  
**Branch / Base Commit:** `master` @ `cd6a6761eace95bb5b6d8d373cbe0075b6ee3335` (`cd6a676`)  
**Scope:** End-of-package full build, complete sequential `pytest` suite after the final edit (U9), unmodified `probe_baseline.py` rerun, persistent SQLite/BLOB §7/§8 & 6-canonical-case parity check, and protected-tree integrity verification.

---

## 1. Frontend Typecheck & Production Build

- **Command:** `npm --prefix frontend run build` (`tsc --noEmit && vite build`)
- **Result:** **PASS** (exit code `0`)
- **Observed Output:**
  - `✓ 1638 modules transformed.`
  - `✓ built in 58.58s`
  - `dist/index.html 0.62 kB`
  - `dist/assets/index-CSy8eTM9.css 27.01 kB`
  - `dist/assets/index-v4CZMplo.js 5,190.60 kB`

---

## 2. Full Sequential Test Suite

- **Command:** `.venv\Scripts\python.exe -m pytest -v --durations=15`
- **Result:** **PASS — `154 passed in 857.48s (0:14:17)`** (`154 collected`, `0 failed`, `0 skipped`)

### Slowest 15 Test Durations (Verbatim)

| Duration | Node ID |
|---|---|
| `159.45s` | `tests/test_pinn/test_pinn_scientific_validation.py::test_live_pinn_training_case_0` |
| `103.64s` | `tests/test_frontend_e2e.py::test_frontend_real_backend_e2e_and_visual_qa` |
| `93.97s` | `tests/test_package2r_frontend.py::test_package2r_frontend_badges_polling_race_and_csv_provenance` |
| `83.13s` | `tests/test_package2s_frontend.py::test_package2s_cross_run_compare_race_and_l1_l5_isolation` |
| `66.71s` | `tests/test_package3_frontend_polling.py::test_u9_frontend_status_polling_tolerates_transient_503_and_stops_on_404` |
| `29.99s` | `tests/test_parallel/test_parallel_prediction.py::test_empty_grid_and_mp_capacity_error_handling` |
| `21.05s` | `tests/test_parallel/test_parallel_training_and_benchmarks.py::test_ddp_cpu_training_matches_sequential_cpu_parameters` |
| `19.73s` | `tests/test_package2r_remediation.py::test_l1_case2b_full_201_step_cache_accuracy_and_upsampling` |
| `19.64s` | `tests/test_backend/test_reliability_persistence.py::test_u7c_restart_five_canonical_cases_bit_identical_results_and_compare_parity` |
| `18.21s` | `tests/test_pinn/test_pinn_scientific_validation.py::test_pinn_determinism_tf32_and_checkpoint_roundtrip` |
| `16.23s` | `tests/test_parallel/test_parallel_prediction.py::test_parallel_prediction_modes_ordering_and_parity` |
| `15.50s` | `tests/test_pinn/test_step_lifted_integration.py::test_parallel_training_and_validation_runner_step_lifted` |
| `15.44s` | `tests/test_backend/test_reliability_shutdown.py::test_u5_live_uvicorn_subprocess_shutdown_prompt_and_clean` |
| `14.74s` | `tests/test_backend/test_reliability_persistence.py::test_u7b_hard_crash_recovery_marks_running_job_interrupted` |
| `14.40s` | `tests/test_parallel/test_parallel_training_and_benchmarks.py::test_empty_shard_weighted_loss_no_nan_and_cli_happy_path` |

---

## 3. Baseline Probe & Persistent Recovery / Eviction Probes

1. **Unmodified `reports/task006_package3_evidence/probe_baseline.py`:** Exited `0`
   - **§3 Timeout (`job_timeout_s=1.0`):** `pinn_train cpu -> failed stage=timeout err=simulation_timeout wall=1.21s` (baseline was `27.5 s`); `wait_for_completion past timeout` returned HTTP at `1.02s` (`status=running`), and job terminated cleanly as `failed / simulation_timeout: 'Simulation exceeded job_timeout_s=1.0s.'` instead of misattributed cancellation.
   - **§4 Compare admission (`max_concurrent_compares=2`):** `8 concurrent compares while queue full: statuses=[200, 429] total 2.8s` (`health active=1 queued=1`, threads `147->155`).
   - **§5 GPU lock cancel:** `cancelled at 1s -> terminal cancelled after 0.06s more` (baseline was `75 s`).
   - **§6 Shutdown:** `lifespan shutdown blocked for 0.01s` (baseline was `25.3 s`).
   - *(Note: `probe_baseline.py` instantiates `BackendSettings(outputs_dir=W)` directly where `runs_dir=None` by design per R-01/OD-3, so ephemeral restart returns `404`; persistent restart & eviction are verified directly below.)*
2. **Persistent Store Restart & Eviction Probe (`THERMOSIM_RUNS_DIR` set):** Exited `0`
   - **§7 Persistent restart:** `200 completed pass_with_limitations`
   - **§8 Persistent eviction:** `old_status= 200 old_results= 410 simulation_results_expired | latest= 200`
3. **Six Canonical Cases Assessment Check:**
   - `Case-0 pass validated= True`
   - `Case-1A pass_with_limitations validated= True`
   - `Case-1B pass validated= True`
   - `Case-1C reference_only validated= False`
   - `Case-2A pass validated= True`
   - `Case-2B pass_with_limitations validated= True`
4. **Protected Tree & Evidence Integrity:** `protected_exit=0` (`src/thermosim/{physics,pinn,reference,parallel}`, `experiments/`, `docs/`, `WCE_Hackathon_2027_PS3.pdf` untouched).
