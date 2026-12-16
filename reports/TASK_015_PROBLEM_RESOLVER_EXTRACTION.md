# TASK 015 — `SimulationManager` Phase 2: `ProblemResolver` Extraction Report

**Target Module:** [`src/thermosim/backend/problem_resolver.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/problem_resolver.py) (`390` lines)  
**Modified Modules:** [`src/thermosim/backend/core.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py) (`951` lines, `+11`), [`src/thermosim/backend/services.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) (`2,816` -> `2,456` lines, `-360` net)  
**Starting Git Baseline:** `master @ 3b5bd13817460ae8b6b2065b12c81b98f89bd701` (`3b5bd13`, with prepared uncommitted TASK 014 audit docs in working tree and untracked `deliverables/` untouched)

---

## 1. Architectural Separation & Import Boundaries

1. **Zero Circular Dependencies (`core.py` -> `problem_resolver.py` -> `services.py`):**
   - Moved [`BackendError`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L69-L77) into `core.py` and re-exported `BackendError` in `services.py`, preventing a `problem_resolver.py` <-> `services.py` import cycle while preserving all existing `from thermosim.backend.services import BackendError` and `from thermosim.backend import BackendError` callers.
   - `problem_resolver.py` imports **only** stdlib (`dataclasses`, `math`, `typing`), `numpy`, `torch`, domain physics (`BoundaryCondition`, `MaterialProperties`, `ProblemSpec`, `get_canonical_case`), `resolve_step_lift_params`, `ANALYTICAL_CASE_IDS`, `.core` (`BackendError`, `BackendSettings`, `CheckpointCache`, `estimate_job_memory_mb`), and `.schemas` (`BoundaryConditionInput`, `InitialConditionInput`, `SimulationRunRequest`). AST inspection verifies zero upward imports of `.services`, `.store`, `.api`, `.app`, or `.catalog`.
2. **Genuine Separation vs Code Relocation (`ProblemResolver.build_problem_spec` vs `resolve`):**
   - [`ProblemResolver`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/problem_resolver.py#L118-L390) cleanly splits physical `ProblemSpec` construction (`build_problem_spec(req) -> tuple[ProblemSpec, bool]`) from runtime admission enforcement (`resolve(req) -> ResolvedProblem`):
     - `build_problem_spec`: Resolves canonical specs via `get_canonical_case` or constructs validated custom `ProblemSpec` instances (`dimension`, `geometry`, `t_max`, `material`, `build_ic_callable`, `bc_to_domain`, `has_t0_dirichlet_ic_mismatch`) with zero runtime hardware/resource-cap checks.
     - `resolve`: Calls `build_problem_spec`, then enforces spatial/temporal bounds (`max_spatial_dim`, `max_time_steps`, `max_total_grid_points`, `max_canonical_2d_grid_points`), device/CUDA compatibility, canonical checkpoint presence (`checkpoint_exists`), `pinn_train` caps + `step_lifted` compatibility, host RAM/CUDA VRAM budgets, and analytical solver eligibility.
3. **Preserved Compatibility Seams (`services.py`):**
   - Re-exports `BackendError`, `_ResolvedProblem = ResolvedProblem`, `_bc_to_domain = bc_to_domain`, `_build_ic_callable = build_ic_callable`, `_has_t0_dirichlet_ic_mismatch = has_t0_dirichlet_ic_mismatch` (preserving [`tests/test_package8_api_cleanups.py:22`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package8_api_cleanups.py)).
   - Instantiates `self.problem_resolver = ProblemResolver(self.settings, self.runtime.cache)` in [`SimulationManager.__init__`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py#L187) and delegates `_resolve_problem_and_validate(req)` to `self.problem_resolver.resolve(req)`.

---

## 2. `P3-L-2` (`/compare` Reload) Investigation & Fix

- **Root Cause Confirmed:** Previously, `SimulationManager._open_completed_snapshot(sim_id, need_problem=True)` (`services.py:1964-1966` pre-extraction) reconstructed `ProblemSpec` from `request_json` via `self._resolve_problem_and_validate(req_orig).problem`. That re-ran full execution admission checks (`torch.cuda.is_available()`, `checkpoint_exists()`, `max_spatial_dim`, `max_time_steps`, `max_total_grid_points`, `max_estimated_ram_mb`), causing `HTTP 422` failures when comparing persisted completed jobs after a host capability change, tight cap change, or checkpoint relocation.
- **Smallest Bounded Fix (`services.py:1604-1606`):** Updated the `need_problem=True` branch in [`_open_completed_snapshot`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py#L1604-L1606) to call:
  ```python
  prob, _is_canon = self.problem_resolver.build_problem_spec(req_orig)
  ```
- **Invariants Preserved:**
  - `.npz` presence and SHA-256 verification (`verify_result_integrity` / `load_result`) still execute unconditionally (`409 simulation_results_corrupt` on tampered `.npz`, `410 simulation_results_expired` on expired records).
  - `/compare` request validation (`analytical` rejected on `Case-2B`, `max_time_steps` cap on high-Nt `Case-2B`, `max_response_points` caps) remains enforced inside comparison computation against the *new* comparison payload `req`.
  - Regression test added in [`tests/test_backend/test_task015_problem_resolver.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_task015_problem_resolver.py) proves persisted canonical (`Case-1A`, `device='cuda'`) and custom runs succeed on `/compare` (`200`) across strict caps (`11×11`, `50` pts, `1.0 MB` RAM), unavailable CUDA, and unavailable checkpoints, while corrupted `.npz` still fails closed (`409`).
