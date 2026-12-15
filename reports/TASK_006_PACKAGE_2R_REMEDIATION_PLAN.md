# TASK 006 — Package 2R: Validation Integrity Remediation Plan (Rev 3 — Challenge-Hardened)

**Date:** 2026-12-15 · **Base HEAD:** `17f40a4`  
**Inputs:** [`reports/TASK_006_PACKAGE_2_FRESH_ADVERSARIAL_REVIEW.md`](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_2_FRESH_ADVERSARIAL_REVIEW.md), [`reports/TASK_006_PACKAGE_2_REVIEW_EVIDENCE.md`](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_2_REVIEW_EVIDENCE.md), Architecture Challenge Rounds 1 & 2.

---

## 1. Unified Validation State Model

### 1.1 Exact Status Enumerations & Semantics
- **Backend `ValidationAxisStatus.status`:**  
  `Literal["pass", "pass_with_limitations", "fail", "warning", "unvalidated", "insufficient_evidence", "not_run", "not_applicable"]`
- **Backend `ValidationAssessment.overall_status` & `SimulationStatusResponse.validation_status`:**  
  `Literal["pass", "pass_with_limitations", "fail", "insufficient_evidence", "pending", "reference_only", "unvalidated"]`
- **Frontend `RecentRunValidationStatus` (`types/api.ts`):**  
  `OverallValidationStatusCode | "pending" | "unknown"` (exhaustive `switch` + `never` guard — `"unknown"` covers transient network/404 poll errors).
- **Single Unambiguous Meaning of `scientifically_validated` (`B2`):**  
  `scientifically_validated == True` strictly means: **"A canonical PINN surrogate checkpoint/run has verified complete canonical acceptance gates (`pass` or `pass_with_limitations`)."**
  - Canonical `pinn_pretrained` completed runs (or verified catalog presets with `has_ckpt=True`): `True` ONLY when all required canonical axes hold valid passing evidence and no failure occurs.
  - **ALL** reference-mode runs (`execution_mode="reference"`, including analytical, validated `101^3` CN, and coarse CN), `Case-1C` catalog (`checkpoint_available=False`), custom runs, on-demand `pinn_train`, `pending` (`queued`/`running`), `cancelled`, `failed`, and `insufficient_evidence` runs: **`scientifically_validated == False`**.
  - Reference-solver accuracy and grid quality are expressed unambiguously via `validation_status = "reference_only"` plus explicit `reference_quality_kind` (`"analytical_exact"`, `"validated_benchmark_exact"`, `"validated_benchmark_subgrid"`, `"validated_benchmark_interpolated"`, `"validated_benchmark_upsampled"`, `"coarse_on_grid_cn"`).

### 1.2 Per-Axis Acceptance Matrix & Strict Axis Precedence (`B1`, `B3`, `B7`, Loopholes `#1..#15`)

- **Strict Per-Axis Precedence Order:** Every single axis evaluates conditions in strict priority: **`fail > insufficient_evidence > warning > pass_with_limitations > not_run > pass`**. For example, `energy_convergence.converged is False` ALWAYS evaluates to `fail`, never bypassed by a live on-grid check.
- **Strict Finite Extraction & Live Non-Finite Rule (`B3`):** Both historical (`metrics.json`) and live (`live_ic_l_inf`, `live_eps_e`, `live_pde_residual`, `live_bc_residual`, `live_compare_rel_l2`, `live_du_rel_diff`) numeric values pass through `_finite_float(val)` (rejects `None`, `bool`, non-numeric strings, `NaN`, `±Inf`). **Zero `or 0` fallbacks anywhere in `validation.py`.** Any non-`None` yet non-finite *live* value immediately triggers `status = "fail"`, `any_gate_failed = True`, `overall_status = "fail"`, and `scientifically_validated = False`.
- **Canonical Artifact & Checkpoint Hash Integrity (`_read_canonical_evidence` in `services.py`):**
  - Cache key is **`(case_id, metrics_mtime_ns, eval_manifest_mtime_ns, model_pt_mtime_ns)`**; if `metrics.json`, `eval_manifest.json`, or `model.pt` is missing/deleted on disk, immediately evict stale cache entries (`#1`) and return structured status (`metrics_missing`, `eval_manifest_missing`, `checkpoint_missing`).
  - Corrupt `manifest.json` in `_case_checkpoint_info` fails safely (`checkpoint_available=False`, `checkpoint_error="corrupt_manifest"`, no HTTP 500 on `/cases`, `#3`).
  - Non-dict `metrics.json`, `eval_manifest.json`, `heldout_residuals`, or `boundary_flux_rmse` returns structured `invalid_metrics_schema` / `insufficient_evidence` without crashing (`#2`, `#4`).
  - Both catalog checks (`list_cases`/`get_case`) AND runtime job evaluation compare **`actual_ckpt_sha256`** (from `CachedCheckpoint.checkpoint_sha256` at runtime / `sha256(model.pt)` in catalog) against `eval_manifest["checkpoint_sha256"]` (`#5`, Blocker #4). Mismatch or missing `eval_manifest.json` -> `insufficient_evidence` (`scientifically_validated = False`).
  - Canonical PINN case (`Case-0, 1A, 1B, 2A, 2B`) with missing checkpoint (`checkpoint_available=False`) reports `validation_summary_status = "insufficient_evidence"`, `scientifically_validated = False` (NEVER `"reference_only"`, `#14`).

| Axis | Allowed for Clean `pass` | Caveat (`pass_with_limitations` / `warning`) | Blocking Failure (`fail`) | Missing/Incomplete (`insufficient_evidence` / `not_run`) |
|---|---|---|---|---|
| **`configuration_validity`** | `pass` (canonical PINN locked) | — | — | `unvalidated` -> blocks overall |
| **`execution_status`** | `pass` (`completed`); OR `not_run` **only when** `execution_status == "not_started"` (catalog) | — | `fail` (`failed`/`cancelled`) | `warning` (`queued`/`running`) -> `"pending"`, `False` |
| **`reference_comparison_quality`** | `pass`: passing `live_compare_rel_l2 <= rel_l2_max` against authoritative ref (`analytical_exact`, `validated_benchmark_exact`, `validated_benchmark_subgrid`), OR (when no live compare run yet) finite historical `metrics.json["relative_l2_delta_t"] <= rel_l2_max` (`evidence_scope="historical_canonical"`, `"Canonical Baseline Verified (Live Pending)"`) | `pass_with_limitations` (`validated_benchmark_interpolated` / `validated_benchmark_upsampled` with `<= rel_l2_max`); OR **`warning`** (`coarse_on_grid_cn` parity regardless of whether `rel_l2 > rel_l2_max` — coarse CN solver error never permanently fails a PINN!) | `fail`: non-finite live rel-L2; OR **authoritative** ref `rel_l2 > rel_l2_max`; OR historical `rel_l2 > rel_l2_max` | `insufficient_evidence` (`scope="none"`): missing/null historical `relative_l2_delta_t` with no authoritative validated-grid live comparison |
| **`energy_conservation_compliance`** | `pass`: `energy_convergence` dict has `converged is True`, `nt_levels[-1] == 401`, finite `gated_value <= eps_e_max`, AND (`live_eps_e is None` or (`at_val_grid` and `live_eps_e <= eps_e_max`)); OR (if `energy_convergence` absent and not failed) live run at `at_val_grid` has finite `live_eps_e <= eps_e_max` (`scope="current_run"`) | `pass_with_limitations` (`Case-1A`/`2B` early-window `Delta U > du_rel_diag_warn`, or preview-grid passing `live_eps_e` while historical `Nt=401` passes); `warning` if off-grid `live_eps_e > eps_e_max` (`#12`, honest `>` text, never `<= lim`) | `fail` (highest precedence!): non-finite live `eps_e`; OR `energy_convergence.converged is False` (`#6`); OR `gated_value > eps_e_max`; OR (`at_val_grid` and `live_eps_e > eps_e_max`) | `insufficient_evidence` (`scope="none"`): missing/null `energy_convergence.gated_value` (never falls back to coarse `max_energy_imbalance` masquerading as `Nt=401`, `#7`) unless `at_val_grid` has finite passing `live_eps_e` (`#11`) |
| **`pde_residual_compliance`** | `pass`: finite `heldout_residuals.pde < pde_max` (and finite `live_pde_residual` if supplied) | — | `fail`: non-finite `live_pde_residual`; OR historical `pde >= pde_max` | `insufficient_evidence`: missing/null `heldout_residuals.pde` or missing `metrics.json` |
| **`boundary_condition_compliance`** | `pass`: finite `heldout_residuals.bc` (`"BC Evidence Present (Diagnostic)"`, `#9`), AND if `bdry_flux_rmse_max` is defined (`Case-1B`), BOTH `left` and `right` faces in `boundary_flux_rmse` are finite and `<= bdry_flux_rmse_max` (`#8`) | `pass_with_limitations` (`Case-1A`/`2B` step/corner flux caveat with finite `heldout_residuals.bc`) | `fail`: non-finite `live_bc_residual`; OR `max_flux > bdry_flux_rmse_max` | `insufficient_evidence`: missing/null `heldout_residuals.bc`, OR (`Case-1B`) missing/partial/null `boundary_flux_rmse` faces |
| **`initial_condition_compliance`** | `pass`: finite live `live_ic_l_inf <= 0.05` (`Case-0`), `<= 0.5 K` (`Case-2B`), or `<= 2.0 K` (`Case-1A/1B/2A`) | `pass_with_limitations`: `Case-2B` live `0.5 < L_inf <= 2.0 K`; `warning`: `Case-1A` `2.0 < L_inf <= 15.0 K` corner caveat (`8.47 K`) | `fail`: non-finite live IC; OR exceeding `ic_diag_warn` (`0.05` for `Case-0`, `2.0` for `1B/2A/2B`, `> 15.0 K` for `Case-1A`) | In catalog (`not_started`): `Case-0/1B/2A/2B` use `not_run` (`"Live t=0 L_inf Pending (Hist RMSE Diagnostic)"`, **B7**); `Case-1A` uses `warning` (`"Historical Global L_inf Proxy = 8.47 K (t=0 Corner)"`, **L-4**). Completed runs require finite `live_ic_l_inf`! |

- **Overall Derivation Rule (`B1`, `B3`, `H-1`):**
  1. Execution `queued` / `running` -> `overall_status = "pending"`, `scientifically_validated = False`.
  2. Execution `failed` / `cancelled` -> `overall_status = "fail"`, `scientifically_validated = False`.
  3. Custom / `pinn_train` -> `overall_status = "unvalidated"`, `scientifically_validated = False`.
  4. Canonical `reference` (`exec_mode == "reference"`) or `Case-1C` catalog -> `overall_status = "reference_only"`, `scientifically_validated = False` (**B2**). Reference `energy_axis` and `cmp_axis` use `status = "not_applicable"` (with informational measured values) and coarse CN grid caveats (`M-2`, `M-3`).
  5. Otherwise (`is_canon_pinn`):
     - If ANY required axis is `"fail"` (`any_gate_failed`) -> `"fail"`, `False`.
     - Else if `checkpoint_evidence_error` (`missing metrics.json`, `eval_manifest_missing`, `checkpoint_hash_mismatch`, `corrupt_json`) OR ANY of `(bc, pde, energy, cmp)` is `"insufficient_evidence"`/`"not_run"`/`"unvalidated"` OR (`execution_status == "completed"` and `ic` is `"not_run"`/`"insufficient_evidence"`) -> **`"insufficient_evidence"`**, `False`.
     - Else if `disclosed_limitations` non-empty OR any axis is `"pass_with_limitations"` or `"warning"` -> **`"pass_with_limitations"`**, `True`.
     - Else -> **`"pass"`**, `True`.

*(Note: **L-3** — up to `0.15 K` linear interpolation difference on exact t=0/boundary slices vs 301³ CN — is explicitly deferred/accepted as documented Low observation with negligible metric impact.)*

---

## 2. Lifecycle, Concurrency & Monotonic `/compare` Write-Back (`H-2`, `B4`, `B5`, `B6`)

1. **Zero Torn Reads, Zero Late-Cancel Leaks, Lock-Safe Readers (`B5`, `B6`):**
   - Delete pre-execution `build_validation_assessment` from `_resolve_problem_and_validate`.
   - `_SimulationJob` initializes `scientifically_validated = False`, `validation_status = "pending"`, `validation_label = "Pending Execution Completion"`.
   - **Atomic Commit (`B5`, `B6`):** Inside `_execute_job`, right before finalizing under `with self._jobs_lock:`:
     - Re-check `if job.cancel_event.is_set(): raise InterruptedError("Simulation cancelled by request.")` (eliminates late-cancel race cleanly!).
     - Otherwise assign `job.metadata`, `job.scientifically_validated`, `job.validation_status`, `job.validation_label`, `job.x/y/t/T_field/...`, and `job.status = "completed"` **together inside `with self._jobs_lock:`**.
   - **Lock-Protected Readers & Queue Cancel:** `get_status`, `get_metadata`, `get_results`, `compare_with_reference`, AND `cancel_simulation` (queued-cancel branch sets `status="cancelled"`, `scientifically_validated=False`, `validation_status="fail"`, `validation_label="Not Validated (Execution Cancelled)"`) ALL acquire `with self._jobs_lock:`.
   - **Read-Time Derivation (`B5`):** Inside `get_status`, `queued`/`running` ALWAYS derive `(False, "pending", "Pending Execution Completion")`, and `cancelled`/`failed` ALWAYS derive `(False, "fail", "Not Validated (Execution Cancelled)" / "Not Validated (Execution Failed)")`.
   - Keep `SimulationStatusResponse.status` unchanged (`queued|running|completed|failed|cancelled`); do NOT invent a `"cancelling"` state (`B6`). Distinguish internal `TimeoutError` (`status="failed", stage="timeout"`) vs `wait_for_completion` wait timeout (`job.cancel_event.set()` -> `status="cancelled"`).

2. **Strictly Monotonic, Atomic `/compare` Write-Back & Stored Verdict Return (`B4`):**
   - `CompareResponse` adds three authoritative stored-job fields: **`job_validation_status`**, **`job_validation_label`**, and **`job_scientifically_validated`** reflecting the post-write-back stored job verdict (`CompareResponse.validation_assessment` returns `updated_assess` for that single request).
   - `is_authoritative_ref = ref_quality_kind in ("analytical_exact", "validated_benchmark_exact", "validated_benchmark_subgrid", "validated_benchmark_interpolated", "validated_benchmark_upsampled")`.
   - Inside `with self._jobs_lock:` after computing `updated_assess`:
     - **Universal Sticky Fail:** If `job.validation_status == "fail"` (from ANY prior run/IC/energy/NaN/compare failure) or `job.status != "completed"`: NEVER overwrite stored verdict (`scientifically_validated=False`, `validation_status="fail"`).
     - Else if `is_authoritative_ref`:
       - Compute strictly monotonic target status: if `updated_assess.overall_status == "fail"` -> `"fail"` (`False`); elif `job.validation_status == "insufficient_evidence"` -> keep `"insufficient_evidence"` (`False`); elif `job.validation_status == "pass_with_limitations"` and `updated_assess.overall_status == "pass"` -> keep `"pass_with_limitations"` (`True`); else accept `updated_assess.overall_status` (`compare_sci_ok`).
       - Atomically swap immutable metadata copy: `job.metadata = job.metadata.model_copy(update={...})` along with `job.validation_status`, `job.validation_label`, and `job.scientifically_validated` inside the same lock!
     - Else (`coarse_on_grid_cn`): coarse compare NEVER fails (`M-1`/Blocker #1) and NEVER overwrites stored job verdict (`job.metadata`, `job.validation_status`, `job.scientifically_validated` stay untouched!).
   - Frontend `onComparisonReady` syncs `recentRuns` and `results.metadata` ONLY from `CompareResponse.job_validation_status` / `job_validation_label` / `job_scientifically_validated`.

---

## 3. Solver-Aware Reference Quality (`M-1`, `M-2`, `M-3`, `L-1`)

- **Runtime + Compare Classification (`reference_quality_kind`):**
  - **Analytical (`analytical_exact`):** Exact on ANY grid (`Case-0, 1A, 1B, 2A`, and `Case-1C` when `nt <= 2` or `t[1] >= 0.5`). **Never** flagged with coarse-grid CN caveats (`M-3`).
  - **Case-2B Validated CN (`solve_reference(prob, nx=101, ny=101, nt=201)`):**
    - Store **full 201 time steps** `(sol.x, sol.y, sol.t, sol.T)` (`dt = 5.0 s`) in `job.validated_2b_ref_cache` (**L-1**).
    - `nx == 101 and ny == 101 and nt == 101` (`ts=2, xs=1, ys=1`): `interp_method = "exact_identity"`, `interpolated = False`, `reference_quality_kind = "validated_benchmark_exact"` (`0.3052%` exact match to `1e-12`).
    - Aligned subgrid (`ts/xs/ys` exact integer divisibility & coordinate match, e.g., `51x51x51` -> `ts=4`, `51x51x21` -> `ts=10`, `26`, `9`): `interp_method = "exact_aligned_subgrid"`, `reference_quality_kind = "validated_benchmark_subgrid"`.
    - Off-node `nt <= 201`: `RegularGridInterpolator(linear)` over full `dt=5.0s` reference, `reference_quality_kind = "validated_benchmark_interpolated"` (`31^3` interpolation error vs `301^3` truth `<= 0.025%`).
    - `nt > 201` (up to `401`): `reference_quality_kind = "validated_benchmark_upsampled"`, labelled `"RegularGridInterpolator(linear, upsampled finer than reference dt=5.0s)"`.
  - **All Other On-Grid Crank-Nicolson (`coarse_on_grid_cn`):**
    - `Case-0/1A/1B/2A` when caller chooses `crank_nicolson`, `Case-1C` `auto` fallback (`t[1] < 0.5`) or `crank_nicolson`, `Case-2B` runtime `reference` unless `nx==101 and ny==101 and (nt==101 or nt==201)`, and all custom CN runs:
    - Classified explicitly as **`coarse_on_grid_cn`**. Never claims `"validated reference"`; `cmp_axis` gets `status="warning"` (for canonical PINN compared against coarse CN instead of analytical/benchmark) or `status="not_applicable"` with discretization caveat (`M-1`, `M-3`) on reference-mode runs (e.g., `Case-2B` reference `21^3` adds `"Coarse/preview CN grid 21x21x21 (spatial/temporal discretization differs from canonical 101x101x201 CN); reference-only run is preview parity"`).
- **M-1 Strict Execution Wording Guard:** `"did not complete"` ONLY emitted when `execution_status not in ("completed", "not_started")`. Reference-mode `/compare` (`is_canon_ref`) reports discretization parity on `cmp_axis` (`status="not_applicable"`, `threshold=None`) and NEVER triggers PINN `rel_l2_max` failure (`M-1`).

---

## 4. Frontend Safety, Polling Race Elimination & CSV Provenance (`H-2`, `M-4`, `M-5`, `B8`)

- **Polling & Row Sync (`frontend/src/App.tsx`):**
  - Add `activePollIdRef` / `pollGenRef`: every `tick` captures `(simId, gen)` before `await apiClient.getSimulationStatus(simId)`; immediately returns if invalidated by `stopPolling()`, new submit, or cancel.
  - Monotonic row updates keyed by `simulation_id`: terminal states (`completed`, `failed`, `cancelled`) never regress to `queued`/`running`; poll ticks sync `scientifically_validated`, `validation_status`, `validation_label`; `loadSimulationOutput` updates validation fields; `onComparisonReady` syncs row + `results.metadata` validation state ONLY from `CompareResponse.job_validation_status` / `job_validation_label` / `job_scientifically_validated`.
  - Network/404 polling errors set `validation_status = "unknown"` (non-green fail-closed badge).
- **Exhaustive Fail-Closed UI Badges (`B8`, `M-5` in `OverviewDashboard.tsx` & `VisualisationSuite.tsx`):**
  - Every badge helper uses exhaustive `switch` + `never` default returning neutral/rose styling — **ZERO green fallbacks** anywhere (including Catalogue cards, Recent Runs table, and `VisualisationSuite` overall/axis badges).
- **CSV Export Provenance (`M-4` in `VisualisationSuite.tsx`):**
  - Read `downsampled`, `t_stride`, `spatial_stride`, `original_shape`, `shape` directly from `results.temperature_field` (no invented per-axis spatial stride names).
  - Write `is_canonical`, `validation_status`, RFC-4180 quote-escaped `validation_label` (`"` -> `""`), `orig_grid`, `exported_grid`, `exported_frame_index`, `original_time_index = safeFrame * t_stride`, exact `far_boundary_dropped_x = (orig_nx - 1) % spatial_stride !== 0` (and `far_boundary_dropped_y` only when `is2D`; omit `y` completely in 1D), and sliced `coordinates.t[safeFrame]`.

---

## 5. Planned Verification & Regression Tests (Phase 4)
1. **H-1 unit + API suite:** Missing `metrics.json`, `metrics.json` deleted after caching, `model.pt` replaced after caching, non-dict JSON, corrupt `manifest.json`, `eval_manifest` `checkpoint_sha256` mismatch, explicit `null` required metrics (`relative_l2_delta_t`, `max_energy_imbalance`, `heldout_residuals.pde/bc`, `boundary_flux_rmse` partial faces), `energy_convergence.converged: false`, strings/bools in metrics, missing optional metrics pass, legitimate `Case-1B` adiabatic `null` ΔU, mixture of passing + unvalidated axes, `NaN` live `T_field` (`B3`), zero `or 0` source check in `validation.py`, canonical PINN missing checkpoint -> never `"reference_only"`.
2. **H-2 lifecycle + API + concurrency tests:** Async submit (`running` -> `False` / `"pending"`), delayed `_execute_job` poll in commit window -> `False`, queued cancel -> `False`/`"fail"`, late cancel -> cleanly `cancelled`/`False`, failed/timeout -> `False`/`"fail"`, completed canonical PINN -> `True`, `/compare` fail sticks across `/status` & `/metadata`, coarse `/compare` cannot fail or upgrade verdict (`B4`).
3. **M-1..M-5 + L-1 tests:** `Case-2B` reference `5^3`, `9^3`, `21^3`, `101^3` (`reference_only`, `scientifically_validated=False`, preview caveats on coarse grids, zero contradictory text); `Case-2A` CN & `Case-1C` `t[1]<0.5s` coarse CN comparison labels; `L-1` `Case-2B` `101^3` exact `0.3052%` parity (`1e-12`) + `nt > 201` upsampling label + `31^3` `<= 0.025%` vs `301^3`; **Vitest + React Testing Library** tests for `OverviewDashboard` Recent Runs & Catalog (`running`, `cancelled`, `failed`, `Case-1A/2B` caveats, unknown status non-green!), `App.tsx` stale-poll race + `onComparisonReady` sync with fake timers, and `VisualisationSuite` CSV export (`51^3`, `101^3` downsampled `t=2,s=2`, non-divisible `100^3`, `nt=3`, `1D 3x401`, custom `case_id=null` + quotes); **Playwright E2E** extended to Recent Runs + CSV download inspection; **full 6-case + full `pytest` + `tsc --noEmit && vite build`**.
4. **L-6 doc correction:** Revert premature PASS/CLOSED claims in `PROGRESS.md` & `TASK_006_GAP_AND_RISK_REGISTER.md` (reopen `G-03`, `G-18`, `G-19`, mark Package 1 `APPROVED WITH MINOR FINDINGS`).
