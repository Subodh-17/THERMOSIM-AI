# TASK 006 — Package 2: Implementation Report (Scientific Result Integrity)

**Baseline Commit:** `17f40a4` (`17f40a498bea2a4e776cf219288caa1631394e9d`)  
**Scope:** Gap closure for **`G-03`**, **`G-18`**, **`G-19`**, and complete **Scientific Provenance** (Findings 1–4 of Package 2), without modifying PINN architectures, canonical checkpoints, canonical acceptance gates, or `WCE_Hackathon_2027_PS3.pdf`.

---

## 1. Summary of Root Causes & Implemented Fixes

### Finding 1 (`G-03`): `Case-2B` Comparison Discrepancy (`~0.61%` / `~1.34%` vs `~0.3052%`)
- **Root Cause:** No hardcoded metric, stale cache, or model bug existed. Historical `Case-2B` validation ([`experiments/pinn/outputs/Case-2B/metrics.json`](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/outputs/Case-2B/metrics.json)) evaluated the promoted `StepLiftedHeatPINN` (`67861bf81e55c8f6`) on **`101x101x101`** against sparse 2D Crank-Nicolson (`splu`) integrated at **`nx=101, ny=101, nt=201 (dt = 5.0 s)`**. Meanwhile, the `/api/simulations/{simulation_id}/compare` handler solved Crank-Nicolson **on the caller's coarse request grid** (`51x51x51` -> `dt = 20.0 s` or `51x51x21` -> `dt = 50.0 s`). For the `t=20 s` step boundary ramp (`0.5s` transition / corner gradient), Crank-Nicolson time-truncation error at `dt = 20 s` and `dt = 50 s` shifted `T_ref` relative to the converged PDE solution:
  - `51x51x21`, CN `nt=21 (dt=50s)`: `relL2 = 1.3423%`, `L_inf = 3.7222 K`
  - `51x51x21`, CN `nt=201 (dt=5.0s)`: `relL2 = 0.3423%`, `L_inf = 0.9056 K`
  - `51x51x51`, CN `nt=51 (dt=20s)`: `relL2 = 0.6090%`, `L_inf = 3.4091 K` (exact `~0.61%` observed in baseline Playwright/UI runs)
  - `51x51x51`, CN `nt=201 (dt=5.0s)`: `relL2 = 0.2997%`, `L_inf = 0.9056 K`
  - `101x101x101`, CN `nt=201 (dt=5.0s)`: `relL2 = 0.3052%`, `L_inf = 2.0013 K` (exact `metrics.json`)
- **Fix Implemented:**
  - Added live validated-reference resolution (`_resolve_validated_case2b_reference` in `src/thermosim/backend/services.py`) for canonical `Case-2B` comparisons: live solves CN at `101x101x201 (dt = 5.0 s)` (~`0.297 s` elapsed) and aligns cleanly to the user's request grid via exact index slicing (`exact_aligned_subgrid`, e.g., `[::2, ::2, ::4]` for `51x51x51` / `[::2, ::2, ::10]` for `51x51x21`) when divisible, or `scipy.interpolate.RegularGridInterpolator` (`RegularGridInterpolator(linear)`) on arbitrary odd grids (e.g., `31x31x31`).
  - Separately computes and returns `coarse_reference_comparison` (the on-grid `dt = 20 s` / `50 s` Crank-Nicolson metrics + `discretization_gap_rel_l2` and explanation note) AND `canonical_validation_baseline` (sourced verbatim from `metrics.json`), without ever hardcoding `0.31%` or modifying the PINN output.

### Finding 2 (`G-18`): Canonical Validation Resolution & Pre-Allocation Memory Limits
- **Fix Implemented (`src/thermosim/backend/core.py`, `schemas.py`, `services.py`, `api.py`):**
  - Kept `max_total_grid_points = 250_000` strictly intact for **all custom and on-demand training runs**.
  - Added explicit validated-resolution registry `CANONICAL_VALIDATED_RESOLUTIONS` and `max_canonical_2d_grid_points = 1_030_301` (`101x101x101`), admitting canonical `pinn_pretrained` / `reference` 2D runs up to `101x101x101` while still rejecting over-limit canonical grids (e.g., `151x151x101` -> HTTP `422` `resource_limit_exceeded`).
  - Added pre-allocation memory estimation (`estimate_job_memory_mb(...)`) and enforced explicit RAM (`max_estimated_ram_mb = 512.0`) and CUDA VRAM (`max_estimated_vram_mb = 1024.0`) budgets before launching jobs (`422` `memory_budget_exceeded`).
  - Added `auto_downsample: bool` query/request option on `GET /api/simulations/{simulation_id}/results` and `POST /api/simulations/{simulation_id}/compare` plus `original_shape` & `compute_auto_strides(...)` so interactive browser visualization stays bounded (`<= 250,000` serialized JSON points) even when a simulation executes at `101x101x101` (`7.86 MB` float64 in-memory field).

### Finding 3 (`G-19`): Unambiguous 8-Axis Validation Badges & Limitation Disclosure
- **Fix Implemented (`src/thermosim/backend/validation.py`, `services.py`, `OverviewDashboard.tsx`, `VisualisationSuite.tsx`):**
  - Eliminated blanket green `"Canonical Validated"` pills/badges on cases with known diagnostic caveats (`Case-1A` t=0 corner `8.47 K` IC discrepancy & `5.92%` early-window `Delta U`; `Case-2B` `0.907 K` startup smoothing, `3.11%` early `Delta U`, ADR-020 post-step energy window, and preview-grid execution).
  - Exposed structured `ValidationAssessment` across all **8 required axes**:
    1. `model_validation`
    2. `initial_condition_compliance`
    3. `boundary_condition_compliance`
    4. `pde_residual_compliance`
    5. `energy_conservation_compliance`
    6. `reference_comparison_quality`
    7. `configuration_validity`
    8. `execution_status`
  - Added strict failure propagation: if any required gate fails (`rel_l2 > rel_l2_max`, `eps_e > eps_e_max`, `pde >= pde_max`, or `max_flux > bdry_flux_rmse_max`), `overall_status` is forced to `"fail"` and `scientifically_validated` to `False`.
  - Clearly distinguishes `historical_canonical`, `current_run`, and `hybrid` evidence (`historical_vs_live_note` and per-axis `evidence_scope`).
  - Surfaces nullable `delta_u_rel_diff_at_final` (`null` on adiabatic `Case-1B`, never coerced to `0%`).

### Finding 4: Scientific Provenance & Exports
- **Fix Implemented (`schemas.py`, `services.py`, `validation.py`, `VisualisationSuite.tsx`):**
  - Attached full `checkpoint_identity` (including `checkpoint_sha256`, `model_type`, `allow_tf32: false`), `reference_config`, grid/time dimensions, `METRIC_DEFINITIONS`, `CANONICAL_THRESHOLDS` (`numerical_tolerances`), and `validation_assessment` to simulation metadata, comparison responses, the Visualization Provenance tab, `Export Full JSON`, and `Export Frame CSV` headers.

---

## 2. Exact Changed & Added Files (vs Baseline `17f40a4`)

| File | Change Type | Summary | Lines (`+ / -`) |
|---|---|---|---|
| `src/thermosim/backend/validation.py` | **New** | `METRIC_DEFINITIONS`, `CANONICAL_THRESHOLDS` (`ic_diag_warn=0.05` on `Case-0`), `compute_auto_strides`, `is_validated_resolution`, 8-axis `build_validation_assessment` (incl. `reference_only` energy exemption, per-case IC bounds, `execution_status` fail propagation, null-safe `bc_res`, max-over-time ΔU discrepancy) | `+655 / 0` |
| `src/thermosim/backend/core.py` | Modified | `CANONICAL_VALIDATED_RESOLUTIONS`, `estimate_job_memory_mb`, RAM/VRAM & canonical 2D budget settings | `+45 / 0` |
| `src/thermosim/backend/schemas.py` | Modified | `ValidationAxisStatus`, `ValidationAssessment`, `CoarseReferenceComparison`, `CanonicalValidationBaseline`, `ResourceLimitsInfo`, `original_shape`, `auto_downsample`, provenance schemas | `+77 / 0` |
| `src/thermosim/backend/api.py` | Modified | `auto_downsample` query param on `/results` | `+2 / -1` |
| `src/thermosim/backend/services.py` | Modified | Canonical 2D grid admission, RAM/VRAM enforcement, live IC `L_inf` + held-out residuals, `auto_downsample`, `_resolve_validated_case2b_reference`, `coarse_reference_comparison`, `canonical_validation_baseline`, full provenance | `+461 / ~` (461 block delta across `services.py`) |
| `frontend/src/types/api.ts` | Modified | TypeScript definitions for 8-axis `ValidationAssessment`, provenance, coarse vs validated comparison, `auto_downsample` | `+99 / 0` |
| `frontend/src/api/client.ts` | Modified | `autoDownsample` query parameter support in `getResults` | `+2 / -1` |
| `frontend/src/App.tsx` | Modified | Passes `autoDownsample: true` on `/results` and aligns `/compare` stride/downsample parameters | `+3 / -2` |
| `frontend/src/components/OverviewDashboard.tsx` | Modified | Renders amber `(Caveats)` badges (`HeatPINN (Caveats)` / `StepLiftedHeatPINN (Caveats)`) when `overall_status === "pass_with_limitations"` | `+10 / -8` |
| `frontend/src/components/SimulationWorkspace.tsx` | Modified | Canonical 2D resolution awareness, RAM/VRAM limit feedback, `"Use Validated Grid"` quick button while preserving `250k` custom cap | `+46 diff lines` |
| `frontend/src/components/VisualisationSuite.tsx` | Modified | Replaced blanket green badge with `overall-validation-badge`, 8-axis `validation-assessment-panel`, `coarse-vs-validated-panel`, `canonical-baseline-panel`, metric/tolerance tables, and enriched JSON/CSV exports | `+228 diff lines` |
| `tests/test_package2_scientific_integrity.py` | **New** | Automated verification covering Package 2 requirements `1..11`, canonical reference exemption (`Case-1A`/`Case-1C`), out-of-range IC threshold checks, failed execution propagation, and `/compare` ΔU caveat preservation | `+355 / 0` |
| `tests/test_frontend_e2e.py` | Modified | Tightened E2E assertions for amber `(Caveats)` badges, `validation-assessment-panel`, `coarse-vs-validated-panel`, `canonical-baseline-panel`, JSON export provenance, and Step 9 custom reference check | `+22 diff lines` |

---

## 3. Verification Status & Remaining Limitations
- Backend/full suite + frontend build + Playwright E2E executed and verified (see `reports/TASK_006_PACKAGE_2_TEST_REPORT.md` for final run counts).
- **Remaining Disclosed Scientific Limitations (By Design — Model Weights Unchanged):**
  - `Case-1A` exhibits an `8.47 K` pointwise initial-condition mismatch at the `x = 1` incompatible Dirichlet/Robin corner (`t = 0`), plus an early-window `Delta U` divergence (`5.92%`).
  - `Case-2B` exhibits `0.907 K` startup smoothing at `101x101x101` (`L_inf = 2.001 K`), `3.11%` early-window `Delta U` discrepancy, and is energy-gated on the post-step window (`t >= 20.00 s`, ADR-020); interactive preview runs (`51x51x51`, `31x31x21`) still evaluate faster coarse grids and rely on `auto_downsample` (`<= 250,000` points) when displaying `101x101x101` fields in the browser.
  - `Case-1C` remains a reference-only preset (no canonical PINN model checkpoint).
