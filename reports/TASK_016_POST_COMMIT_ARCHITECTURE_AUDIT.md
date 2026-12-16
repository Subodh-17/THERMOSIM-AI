# TASK 016 — Post-Commit Architecture & Contract Audit

**Audited Commits:** `c9801cf` (`ProblemResolver` extraction + `P3-L-2` fix) & `13d45ce` (lazy-mount `findByRole` test wait fix in `mobileUxAndBenchmarkSync.test.tsx`)  
**Branch:** `master`

---

## 1. Backend Dependency Graph Verification (Zero Cycles, Strict Layering)

Verified directly via Python `ast` parse across all `12` modules in `src/thermosim/backend/`:

| Module | Internal Backend & Project Imports | Tier |
|---|---|---|
| `binary_protocol.py` | *(none)* | Leaf |
| `schemas.py` | *(none)* | Leaf |
| `store.py` | *(none)* | Leaf |
| `core.py` | `thermosim.physics`, `thermosim.pinn` | Tier 1 (`BackendError`, `BackendSettings`, `CheckpointCache`, `BoundedFieldCache`, `BackendRuntime`) |
| `validation.py` | `.core`, `.schemas` | Tier 2 |
| `problem_resolver.py` | `.core`, `.schemas`, `thermosim.physics`, `thermosim.pinn`, `thermosim.reference` | Tier 2 (`ProblemResolver`, `ResolvedProblem`, `build_ic_callable`, `has_t0_dirichlet_ic_mismatch`, `bc_to_domain`) |
| `catalog.py` | `.core`, `.schemas`, `.validation`, `thermosim.physics` | Tier 3 (`CanonicalCaseCatalog`) |
| `services.py` | `.binary_protocol`, `.catalog`, `.core`, `.problem_resolver`, `.schemas`, `.store`, `.validation`, `thermosim.{parallel,physics,pinn,reference}` | Tier 4 (`SimulationManager` facade) |
| `api.py` | `.binary_protocol`, `.schemas`, `.services` | Tier 5 |
| `app.py` | `.api`, `.core`, `.schemas`, `.services`, `.store` | Tier 6 |
| `__init__.py` | `.app`, `.core`, `.services` | Tier 7 |
| `__main__.py` | `.app` | CLI Entry |

- **Verified Boundary:** [`problem_resolver.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/problem_resolver.py) has **zero** dependencies on `.services`, `.store`, `.api`, `.app`, `.catalog`, `.validation`, or `.binary_protocol`, and **zero circular imports** exist anywhere in `src/thermosim/backend/`.

---

## 2. `ProblemResolver` Contract & Scope Verification (`c9801cf`)

1. **`build_problem_spec` Independence:** `ProblemResolver.build_problem_spec(req)` (`problem_resolver.py:125-261`) resolves canonical specs (`get_canonical_case`) or constructs validated custom `ProblemSpec` instances without enforcing `max_spatial_dim`, `max_time_steps`, `max_total_grid_points`, `torch.cuda.is_available()`, `checkpoint_exists()`, `pinn_train` caps, or RAM/VRAM budgets.
2. **Submission-Time Admission Preservation (`resolve`):** `ProblemResolver.resolve(req)` (`problem_resolver.py:263-390`) calls `build_problem_spec(req)` and preserves every error code, HTTP `422`/`404` status, and validation guard identically (`Case-1C` Reference-Only rejects `pinn_pretrained` with `checkpoint_unavailable`, `Case-2B` rejects `analytical` solver, canonical 2D grid exceptions preserved).
3. **`/compare` Reload (`P3-L-2`) & Integrity Preservation:** `SimulationManager._open_completed_snapshot(..., need_problem=True)` (`services.py:1604-1606`) uses `self.problem_resolver.build_problem_spec(req_orig)`. Persisted completed runs compare cleanly (`200`) across changed server caps/device/checkpoint state while expired rows (`410`) and tampered `.npz` / `request_json` (`409`) remain strictly rejected.
4. **Compatibility Seams & Scope Guard:** `services.py` (`2,456` lines, `-360` net) preserves `BackendError`, `_ResolvedProblem`, `_bc_to_domain`, `_build_ic_callable`, `_has_t0_dirichlet_ic_mismatch`, and `_resolve_problem_and_validate` delegation cleanly. `git show --stat c9801cf` confirms zero unintended edits to Phase 3/3.5/4/5 code (`_open_completed_snapshot` structure, `_solve_reference_grid`, `_resolve_validated_case2b_reference`, `_execute_job`).

---

## 3. Scientific Parity Consistency (`reverify_task016.json`)

Comparison of fresh TASK 016 [`reverify_task016.json`](file:///F:/wce%202027%20thermosim%20AI/reports/task016_evidence/reverify_task016.json) vs [`reverify_task015.json`](file:///F:/wce%202027%20thermosim%20AI/reports/task015_evidence/reverify_task015.json) and TASK 013 [`reverify_final.json`](file:///F:/wce%202027%20thermosim%20AI/reports/task013_evidence/reverify_final.json):

- `Case-0`: SHA `ad97c249596f`, `same_sha=True`, `same_rel_l2=True`, `abs_diff=7.157844624525525e-09`, **`pass=True`**
- `Case-1A`: SHA `19023c61bb93`, `same_sha=True`, `same_rel_l2=True`, `abs_diff=0.0`, **`pass=True`**
- `Case-1B`: SHA `281d1f6f46f0`, `same_sha=True`, `same_rel_l2=True`, `abs_diff=1.448216108233119e-09`, **`pass=True`**
- `Case-2A`: SHA `4f3faa2575fb`, `same_sha=True`, `same_rel_l2=True`, `abs_diff=5.196127786941465e-09`, **`pass=True`**
- `Case-2B`: SHA `67861bf81e55`, `same_sha=True`, `same_rel_l2=True`, `abs_diff=0.0`, **`pass=True`**

`git diff --name-only f57faf2..HEAD -- experiments/` is empty (`0` changes to checkpoints, solvers, BCs/ICs, or physics specs).
