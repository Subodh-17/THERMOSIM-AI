# TASK 005A — Test Report

**Date:** 2026-12-15  
**Environment:** Windows 11, Python `3.11.0`, PyTorch `2.14.0+cu130`, RTX 5070 Laptop GPU (`allow_tf32=False`), `fastapi 0.141.1`, `uvicorn 0.52.4`.  
**Result:** **`70 passed in 123.77s (0:02:03)`** (0 failed, 0 skipped, 0 relaxed assertions).

---

## 1. Suite Coverage Summary

| Test Suite | Tests | Result | Scope Verified |
|---|---:|---|---|
| [tests/test_backend/test_api_routes_and_validation.py](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_api_routes_and_validation.py) | `6` | **`6 passed`** | `/api/health`, CORS headers, `/api/system/info`, `/openapi.json`, all 6 `/cases` specs + `Case-1C` checkpoint absence + `Case-2B` `step_lifted` metadata, schema extra-forbid, even `nx/ny/nt` rejection, negative `k` & non-positive Kelvin rejection, custom+`pinn_pretrained` rejection, `Case-0` + `step_lifted` rejection, pre-allocation `resource_limit_exceeded`, concurrency cap (`429 too_many_jobs`), non-blocking health check, `/cancel`, `409` readiness guard, `CheckpointCache` reuse, and live Uvicorn process boot (`GET /api/health -> 200`). |
| [tests/test_backend/test_backend_scientific_integration.py](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_backend_scientific_integration.py) | `4` | **`4 passed`** | Real canonical `Case-1A` (`HeatPINN` CPU) + `/results` downsampling + `analytical` comparison (`relL2 <= 0.02`); real canonical `Case-2B` (`StepLiftedHeatPINN`, SHA `67861bf81e55`) on CUDA + Crank-Nicolson comparison (`relL2 <= 0.03`, `max_imbalance <= 0.015`) + clean `422` `analytical_unavailable`; custom 1D Copper Crank-Nicolson (`scientifically_validated=False`, `boundary_flux_mismatch=None`); `Case-1B` adiabatic PINN returning `delta_u_rel_diff_at_final=None` (never `0.0`); bounded custom `pinn_train` with `parallel_backend="thread_cpu"`. |
| Core Physics, FDM, Conservation, Parallel, & PINN Suites (`test_analytical_and_crank_nicolson.py`, `test_energy_conservation.py`, `test_environment_and_specs.py`, `test_mms_and_convergence.py`, `test_parallel/*`, `test_pinn/*`) | `60` | **`60 passed`** | Zero regressions across all 5 canonical scientific & conservation gates, `fields.npz` provenance, DDP/MP/CUDA parallel prediction & training parity, and `StepLiftedHeatPINN` integration tests. |

---

## 2. Exact Commands Run After Final Code Edit

1. `.venv\Scripts\python.exe -m pytest tests\test_backend -v` -> **`10 passed in 11.84s`**
2. `.venv\Scripts\python.exe -m pytest -v` -> **`70 passed in 123.77s (0:02:03)`**
