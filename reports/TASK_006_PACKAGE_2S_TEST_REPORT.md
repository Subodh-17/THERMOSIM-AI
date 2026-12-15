# TASK 006 — Package 2S: Cross-Run & Scientific Evidence Integrity Test Report

**Baseline Commit:** `17f40a4` (`17f40a498bea2a4e776cf219288caa1631394e9d`)  
**Verification Discipline:** Executed sequentially with zero concurrent load, strictly after the final code and test edits.  
**Summary Result:**
- Frontend TypeScript check (`tsc --noEmit`) & Vite production build: exited **`0`** (`✓ built in 57.64s`, `1638` modules).
- Complete regression suite (`pytest -v --durations=15`): **`105 passed in 604.00s (0:10:04)`** (`0` failed, `0` skipped).

---

## 1. Frontend Build & Typecheck Verification

**Command:**
```powershell
npm --prefix frontend run build
```

**Observed Output (`tsc --noEmit && vite build`):**
- `tsc --noEmit`: `0` TypeScript errors.
- `vite v6.4.6`: `✓ 1638 modules transformed.`, `✓ built in 57.64s`
  - `dist/index.html` (`0.62 kB` │ gzip `0.41 kB`)
  - `dist/assets/index-CSy8eTM9.css` (`27.01 kB` │ gzip `5.47 kB`)
  - `dist/assets/index-CULYS2Uo.js` (`5,189.68 kB` │ gzip `1,569.06 kB`)

---

## 2. Full `pytest` Suite (`105 passed in 604.00s`)

**Command:**
```powershell
.venv\Scripts\python.exe -m pytest -v --durations=15
```

### Suite Breakdown

| Suite File / Directory | Passed / Total | Coverage Focus |
|---|---|---|
| [`tests/test_analytical_and_crank_nicolson.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_analytical_and_crank_nicolson.py) | `7 / 7` | Analytical vs. CN parity (`Case-0..2B`) & Rannacher startup |
| [`tests/test_backend/`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/) | `10 / 10` | API routes, schemas, resource bounds, cache, scientific integration |
| [`tests/test_energy_conservation.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_energy_conservation.py) | `3 / 3` | Simpson quadrature & FDM First-Law energy balance |
| [`tests/test_environment_and_specs.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_environment_and_specs.py) | `5 / 5` | Python 3.11, TF32 off policy, CUDA RTX 5070, manifests |
| [`tests/test_frontend_e2e.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_frontend_e2e.py) | `1 / 1` | Real backend + Edge Chromium full-stack QA & exports |
| [`tests/test_fullstack_integration.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_fullstack_integration.py) | `8 / 8` | Workflows A–C across `Case-0..2B`, `Case-1C`, concurrency |
| [`tests/test_mms_and_convergence.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_mms_and_convergence.py) | `5 / 5` | Method of Manufactured Solutions & order-2 convergence |
| [`tests/test_package2_scientific_integrity.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py) | `5 / 5` | Package 2 validated vs. coarse comparison & negative gates |
| [`tests/test_package2r_frontend.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2r_frontend.py) | `1 / 1` | Package 2R Chromium badges, stale-poll race & CSV headers |
| [`tests/test_package2r_remediation.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2r_remediation.py) | `6 / 6` | Package 2R `H-1`, `B3`, `H-2`, `M-1..M-3`, `L-1` regressions |
| [`tests/test_package2s_frontend.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2s_frontend.py) | `1 / 1` | Package 2S deterministic delayed compare & `/results` race + `F-L1`/`F-L5` |
| [`tests/test_package2s_remediation.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2s_remediation.py) | `6 / 6` | Package 2S `F-M1..F-M5`, `F-L2..F-L4`, identity `409`, concurrency barrier |
| [`tests/test_parallel/`](file:///F:/wce%202027%20thermosim%20AI/tests/test_parallel/) | `14 / 14` | Parallel prediction & DDP/worker training parity |
| [`tests/test_pinn/`](file:///F:/wce%202027%20thermosim%20AI/tests/test_pinn/) | `26 / 26` | Autograd, canonical checkpoint gates (`Case-0..2B`), step-lifted parity |
| [`tests/test_test_infrastructure.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_test_infrastructure.py) | `7 / 7` | Process-tree cleanup, run isolation, historical screenshot hashes |
| **Total** | **`105 / 105 PASSED`** | |

### Slowest 15 Durations (Verbatim Observed Output)

```text
108.77s call     tests/test_frontend_e2e.py::test_frontend_real_backend_e2e_and_visual_qa
88.79s call     tests/test_package2r_frontend.py::test_package2r_frontend_badges_polling_race_and_csv_provenance
84.17s call     tests/test_package2s_frontend.py::test_package2s_cross_run_compare_race_and_l1_l5_isolation
34.91s call     tests/test_pinn/test_pinn_scientific_validation.py::test_live_pinn_training_case_0
31.33s call     tests/test_package2r_remediation.py::test_l1_case2b_full_201_step_cache_accuracy_and_upsampling
30.69s call     tests/test_parallel/test_parallel_prediction.py::test_empty_grid_and_mp_capacity_error_handling
20.88s call     tests/test_parallel/test_parallel_training_and_benchmarks.py::test_ddp_cpu_training_matches_sequential_cpu_parameters
16.85s call     tests/test_parallel/test_parallel_prediction.py::test_parallel_prediction_modes_ordering_and_parity
16.24s call     tests/test_pinn/test_step_lifted_integration.py::test_parallel_training_and_validation_runner_step_lifted
15.29s call     tests/test_parallel/test_parallel_training_and_benchmarks.py::test_empty_shard_weighted_loss_no_nan_and_cli_happy_path
15.01s call     tests/test_backend/test_api_routes_and_validation.py::test_uvicorn_live_server_startup_and_health
13.48s call     tests/test_package2s_remediation.py::test_fm4_case2b_high_nt_wall_step_discontinuity_and_non_authoritative
13.40s call     tests/test_analytical_and_crank_nicolson.py::test_case_2b_mixed_bc_self_convergence_and_bounds
13.08s call     tests/test_parallel/test_parallel_training_and_benchmarks.py::test_subprocess_worker_failure_raises_cleanly
9.65s call     tests/test_pinn/test_pinn_scientific_validation.py::test_pinn_determinism_tf32_and_checkpoint_roundtrip
```

---

## 3. Baseline Protection Check

- Protected directories (`git diff --quiet 17f40a4 -- src/thermosim/physics src/thermosim/pinn src/thermosim/reference src/thermosim/parallel experiments`) → **`protected_exit=0`**.
- [`WCE_Hackathon_2027_PS3.pdf`](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) SHA-256 unchanged: `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`.
