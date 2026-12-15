# TASK 006 — Package 2T Implementation Report: Final Scientific Integrity Fixes (`N-M1`, `N-M2`)

**Baseline commit:** `17f40a498bea2a4e776cf219288caa1631394e9d` (`master`, uncommitted working tree)  
**Trigger:** Conditional findings `N-M1` and `N-M2` (plus deferred Lows `L-1..L-4`) from [`TASK_006_PACKAGE_2S_FRESH_INDEPENDENT_REVIEW.md`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_2S_FRESH_INDEPENDENT_REVIEW.md) (`PASS WITH CONDITIONS`).  
**Scope:** Backend checkpoint loading ([`core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py)), energy refinement verification ([`validation.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/validation.py)), regression suite ([`test_package2t_remediation.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_package2t_remediation.py)), and ledger/report updates. Protected modules (`src/thermosim/physics`, `src/thermosim/pinn`, `src/thermosim/reference`, `src/thermosim/parallel`, `experiments/`, `docs/`), canonical checkpoints, and `WCE_Hackathon_2027_PS3.pdf` are **untouched**.

---

## 1. Remediated Findings (`N-M1`, `N-M2`)

### `N-M1` — Eliminated `CheckpointCache` Post-Hash Disk Reopen TOCTOU
- **Root cause:** [`CheckpointCache.get`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L247-L327) previously read and SHA-256 hashed `model.pt` and `manifest.json`, then called `load_pinn_checkpoint(cdir, ...)` which re-opened the file paths on disk, allowing a concurrent swap (`A -> B -> A` or `hash(A)` + `weights(B)`) to pair `checkpoint_sha256` with different loaded weights.
- **Minimal fix in [`src/thermosim/backend/core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py):**
  - Removed the `load_pinn_checkpoint` import and instead imported `io`, `json`, `StepLiftedHeatPINN`, `build_pinn_model`, and `resolve_step_lift_params`.
  - In [`CheckpointCache.get`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L247-L327) (inside `self._lock`), `model.pt` (`pt_bytes`) and `manifest.json` (`man_bytes`) are read **once** via `.read_bytes()`, hashed (`ckpt_sha`, `man_sha`), checked against existing cache digests, and deserialized strictly from that single immutable byte snapshot — never re-opening any path on disk.
  - Added [`CheckpointCache._load_snapshot`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L137-L240) to parse `man_bytes` via `json.loads` and load `pt_bytes` via `torch.load(io.BytesIO(pt_bytes), map_location="cpu", weights_only=True)`, enforcing identical validation parity with `load_pinn_checkpoint` (dimension, `mlp` vs `step_lifted` key consistency, `step_lift_params` consistency against `resolve_step_lift_params(problem)`, legacy bufferless `C3_*` handling, `final_model_dtype` `float32`/`float64` casting, and strict `state_dict` loading).
  - Added [`CheckpointCache._evict_case_locked`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L242-L245) so any missing file, `OSError`, hash/format failure, or deserialization error evicts all CPU/device entries for that `case_id` and fails closed.

### `N-M2` — Recomputed Numerical 201-vs-401 Energy Refinement Gate (ADR-020)
- **Root cause:** [`validation.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/validation.py) previously accepted self-reported `converged: True` and arbitrary `nt_levels` ending at `401` (such as `[3, 401]` or `[400, 401]`) without verifying presence of `201`, checking `max_imbalance` parity, matching `gated_value`, or recomputing agreement against ADR-020 (`docs/validation/MATHEMATICAL_SPECIFICATION.md:151`).
- **Minimal fix in [`src/thermosim/backend/validation.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/validation.py):**
  - Defined [`ENERGY_REFINEMENT_REL_TOL = 0.10`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/validation.py#L87) (10% relative limit) and [`ENERGY_REFINEMENT_ABS_TOL = 1e-3`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/validation.py#L88) (0.1 percentage point floor) matching ADR-020 and `MATHEMATICAL_SPECIFICATION.md:151`.
  - Added [`_verify_energy_refinement`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/validation.py#L159-L254) and wired it into `build_validation_assessment`:
    - Fails (`fail`) if `converged` is explicitly `False`.
    - Returns `insufficient_evidence` if `converged` is missing or non-bool, if optional `rel_tol` > `0.10` or `abs_tol` > `1e-3`, if `nt_levels` is not strictly increasing positive integers containing `201` with finest level `nt_levels[-1] == 401`, if `max_imbalance` length differs from `nt_levels` or has negative/non-finite elements, or if `gated_value` disagrees with `max_imbalance[nt_levels.index(401)]`.
    - Recomputes `abs(v401 - v201) <= max(0.10 * v401, 1e-3)` strictly from the numerical array values regardless of `converged: True`, returning `fail` when disagreement exceeds the bound.
  - Confirmed against all 5 canonical `metrics.json` baselines (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`): all contain `nt_levels = [101, 201, 401]` and pass cleanly, including `Case-2A` (`v201 = 0.00035748...`, `v401 = 0.00039993...`, `rel_change = 0.1061`, satisfied by the ADR-020 `abs_tol = 1e-3` floor because `abs_change = 4.24e-5 <= 1e-3`).

---

## 2. Deferred Low Findings Logged (`L-1..L-4` from Package 2S Review)

Per the minimal-change mandate for Package 2T, the four Low findings from [`TASK_006_PACKAGE_2S_FRESH_INDEPENDENT_REVIEW.md`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_2S_FRESH_INDEPENDENT_REVIEW.md) were documented in [`TASK_006_GAP_AND_RISK_REGISTER.md`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_006_GAP_AND_RISK_REGISTER.md) without expanding edits into frontend components or protected experiments:

1. **`L-1` (`metrics.json` unbound to `checkpoint_sha256`):** `_read_canonical_evidence` checks `eval_manifest.checkpoint_sha256` against `model.pt`, while `metrics.json` lacks a SHA-256 link in `eval_manifest.json`. Accepted under the local-trusted-files threat model; future evaluation runs can record `sha256(metrics.json)`.
2. **`L-2` (Stale `caseDetail` after failed detail fetch):** In `frontend/src/App.tsx`, a failed `/cases/{case_id}` fetch sets only the error banner while prior `caseDetail` remains mounted. Deferred cleanly to Package 6 (clear `setCaseDetail(null)` on case change or fetch error).
3. **`L-3` (Placeholder `Recent runs` metadata on aborted `/results` load):** Superseded runs show placeholder `reference`/`auto` architecture fields until `/results` succeeds. Deferred cleanly to Package 6 (display `—` before metadata arrives).
4. **`L-4` (`F-M4` test independence & report wording clarification):** Clarified accurately here and in the risk register: eliminating `Nt=201` temporal upsampling removes the ~25 K temporal-interpolation smear across the `t=0` wall step (0 K temporal-interpolation smear), whereas CN start-up discretization error next to the wall is ~2.6 K at the first step (`nt=401` vs `nt=1201`) and decays to <= 0.07 K by 50 s (`~3.0 K` for the validated `nt=201` benchmark at `t=5 s`). Strengthening `test_fm4` with a `nt=1201` self-convergence assertion is deferred.

---

## 3. Repository Diff Summary (`git diff --stat 17f40a4`)

Measured after all Package 2T code, test, and ledger updates:

- **13 modified tracked files:** `2190 insertions(+), 309 deletions(-)` across `PROGRESS.md`, `frontend/src/{App.tsx,api/client.ts,components/*,types/api.ts}`, `reports/TASK_006_GAP_AND_RISK_REGISTER.md`, `src/thermosim/backend/{api.py,core.py,schemas.py,services.py}`, and `tests/test_frontend_e2e.py`.
- **Untracked additions:** `src/thermosim/backend/validation.py`, Package 2/2R/2S/2T test suites (`tests/test_package2*.py`), and Package 2/2R/2S/2T reports (`reports/TASK_006_PACKAGE_2*.md`).
- **Protected baseline directories unchanged:** `git diff --quiet 17f40a4 -- src/thermosim/physics src/thermosim/pinn src/thermosim/reference src/thermosim/parallel experiments docs` exited `0` (`protected_exit=0`).
