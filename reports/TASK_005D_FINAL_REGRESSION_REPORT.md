# TASK 005D — Final Regression Gate Report

**Date:** 2026-12-15  
**Base Commit:** `ce98ffbcadf2ffb91eb8095bd00d1014a994dcd0`  
**specification PDF SHA-256:** `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`  
**Execution Order:** Run **after** all `TASK 005D` edits (`pyproject.toml`, `README.md`), with zero tests deleted, skipped, xfailed, or weakened.

---

## 1. Regression Gate Outcomes

| Gate | Command Executed | Outcome | Runtime |
|---|---|---|---|
| **Frontend TypeScript + Production Bundle** | `Set-Location frontend; npm run build` (`tsc --noEmit && vite build`) | **PASS (exit code `0`)** — 1,638 modules built cleanly | `23.39 s` |
| **Full Python + API + Parallel + Browser E2E Suite** | `.venv\Scripts\python.exe -m pytest -v` | **`79 passed`** (`0 failed`, `0 skipped`, `0 xfailed`) | `140.17 s (0:02:20)` |
| **Independent `Case-2B` Fine-Grid (`201x201`, `Nt=801`) Verification** | `.venv\Scripts\python.exe experiments\pinn\verify_case2b_c3_physics.py` | **PASS** (`relL2=0.3052%`, `epsE(401)=0.4188%`, `PDE=2.172e-4`) | ~`10 s` |
| **Live 6-Case Evaluation Regression Matrix** | Independent Python `evaluate_pinn_against_reference` + `Case-1C` CN check | **6/6 PASS** (`Case-0, 1A, 1B, 1C, 2A, 2B`) | `~9 s` |
| **Live Security & Project Demo API Sequence** | Live `uvicorn` subprocess HTTP security + `Case-2B` CUDA + `thread_cpu` + Custom Copper checks | **PASS** (traversal `404`, CORS strict, `custom_validated=False`) | `~8 s` |

---

## 2. Full Suite Breakdown (`79 passed`)

- `tests/test_analytical_and_crank_nicolson.py` (`7 passed`)
- `tests/test_backend/test_api_routes_and_validation.py` (`6 passed`)
- `tests/test_backend/test_backend_scientific_integration.py` (`4 passed`)
- `tests/test_energy_conservation.py` (`3 passed`)
- `tests/test_environment_and_specs.py` (`5 passed`)
- `tests/test_frontend_e2e.py` (`1 passed` — live Edge browser Workflows A/C/D/E across `1440x900`, `768x1024`, `390x844` + `11` screenshots, zero console/page errors outside simulated kill)
- `tests/test_fullstack_integration.py` (`8 passed` — Workflows A/B/C across all 6 cases, `Case-1B` `null` energy ratio, `HTTP 422`/`429`, zero thread leaks, perf telemetry)
- `tests/test_mms_and_convergence.py` (`5 passed`)
- `tests/test_parallel/test_parallel_prediction.py` (`8 passed`)
- `tests/test_parallel/test_parallel_training_and_benchmarks.py` (`11 passed`)
- `tests/test_pinn/test_pinn_autograd_and_losses.py` (`6 passed`)
- `tests/test_pinn/test_pinn_scientific_validation.py` (`7 passed`)
- `tests/test_pinn/test_step_lifted_integration.py` (`8 passed`)
