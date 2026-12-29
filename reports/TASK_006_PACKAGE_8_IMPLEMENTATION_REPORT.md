# TASK 006 Package 8 Implementation & Verification Report (`G-25`, `G-26`, `G-30`, `L-4`)

**Date:** 2026-12-16  
**Baseline Commit:** `635c98ed6e51c2d1931c1e6d1e57bca80b386187` (`master`)  
**Targets Closed:** `G-25` (**Low**), `G-26` (**Low**), `G-30` (**Low**), `L-4` (**Deferred Low**)

---

## 1. Summary of Changes

1. **`G-25` — Clean Public Cross-Module Boundaries:**
   - Promoted `_eval_boundary_normal_derivs`, `_validation_axes`, `_predict_T_grid`, and `_energy_window_start` in `src/thermosim/pinn/evaluate.py` to public functions (`eval_boundary_normal_derivs`, `validation_axes`, `predict_T_grid`, `energy_window_start`) and exported them in `src/thermosim/pinn/__init__.py` while keeping thin private `_...` aliases for zero breaking changes.
   - Updated `src/thermosim/backend/services.py` to import those public functions from `thermosim.pinn`.
   - Added `async def SimulationManager.wait_for(...)` in `src/thermosim/backend/services.py` and updated `src/thermosim/backend/api.py` (`POST /api/simulations/run?wait_for_completion`) to call `await manager.wait_for(status.simulation_id)` instead of `manager._get_job(...)`.

2. **`G-26` — Single Canonical Analytical Case Source of Truth:**
   - Defined `ANALYTICAL_CASE_IDS: tuple[str, ...] = ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A")` in `src/thermosim/reference/analytical.py` and exported it via `src/thermosim/reference/__init__.py`.
   - Replaced all 4 duplicated tuples across `src/thermosim/backend/services.py` (3 locations) and `src/thermosim/pinn/evaluate.py` (1 location).

3. **`G-30` — Accurate Custom $t=0$ IC/BC Discontinuity Detection:**
   - Added `_has_t0_dirichlet_ic_mismatch(dim, lx, ly, ic_fn, bcs)` in `src/thermosim/backend/services.py` probing actual $t=0$ boundary values against Dirichlet face temperatures (`tol = 1e-6 * max(1.0, max|IC|, |BC|)`).
   - Smooth custom Dirichlet configurations matching $T(x,0)$ on all walls (e.g. matching uniform or sine IC) are no longer falsely truncated by post-step energy windows or flagged for step-discontinuity smoothing, while true wall steps remain detected (`tests/test_package8_api_cleanups.py`).

4. **`L-4` — Independent `nt=1201` Crank-Nicolson Convergence Assertion:**
   - Added independent `solve_reference(prob, nx=101, ny=101, nt=1201)` temporal convergence verification inside `test_fm4_case2b_high_nt_wall_step_discontinuity_and_non_authoritative` (`tests/test_package2s_remediation.py`), confirming step-1 (`< 0.50 K`; measured `0.3552 K`) and `t >= 50s` (`< 0.05 K`; measured `0.0150 K`) agreement.
   - Also raised cold-import subprocess timeout (`30s -> 60s`) in `tests/test_backend/test_bind_security.py` after observing a `30.05s` Windows cold-import timeout.

---

## 2. Verification & Review Status

- **Full Sequential Regression Suite (Post-Final-Edit):**
  `.venv\Scripts\python.exe -m pytest -v --durations=15` -> **`216 passed in 1311.29s (0:21:51)`** (`0` failed, `0` skipped, exit code `0`).
- **Frontend Status:** No `frontend/` files modified since verified Package 7 build (`tsc --noEmit` 0 errors, `7/33` Vitest passed, `vite build` clean `96.74 kB` gzip entry).
- **Independent Review Note:** An invoked `self` subagent (`bf5393e1-cbf2-403e-a490-939e4b4f88c5`) failed to start due to upstream API quota exhaustion (`RESOURCE_EXHAUSTED 429`). Every production diff hunk against `635c98e` was manually line-audited (`api.py`, `services.py`, `pinn/__init__.py`, `pinn/evaluate.py`, `reference/__init__.py`, `reference/analytical.py`) alongside the full `216`-test pass.
- **Protected Checksum & Clean Workspace:** the project specification PDF SHA-256 unchanged (`7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`), `experiments/` & canonical checkpoints untouched, `runs/` absent.
