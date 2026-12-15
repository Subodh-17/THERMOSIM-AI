# TASK 006 — Package 2 (Scientific Result Integrity): Fresh Adversarial Review

**Reviewer:** Claude, acting as an independent scientific-computing and production-software auditor. I did not implement Package 2, and I did not rely on its implementation reports or on the earlier review (`TASK_006_PACKAGE_2_INDEPENDENT_REVIEW.md`, verdict PASS).
**Date:** 2026-12-15 · **HEAD:** `17f40a4` · **Scope:** the uncommitted Package 2 working tree
**Evidence:** `reports/TASK_006_PACKAGE_2_REVIEW_EVIDENCE.md` (section numbers below refer to it)

## Executive verdict: **FAIL**

Two **High** scientific-integrity defects are confirmed by reproduction, which triggers the brief's stop condition:

- **H-1. Missing canonical evidence is reported as a clean validation.** With `metrics.json` absent, a canonical case is reported as `scientifically_validated: true`, "Canonical Validated — All Gates & Diagnostics Clean". The energy axis shows `pass` and prints a 0.000% imbalance that was never measured.
- **H-2. Unfinished runs are reported as validated.** Running and cancelled canonical jobs report `scientifically_validated: true`. The UI's Recent Runs table shows a green "Canonical Validated" badge for them, and never updates it.

**Package 2 is not safe to commit in its current state.** Nothing was modified, committed or started (no Package 3).

The core numerical work is sound and reproduces:
- Case-2B against the validated 101×101×201 CN: 0.3052% at 101³; 0.297%, 0.340% and 0.319% at 51³, 51×51×21 and off-node 31³.
- Coarse on-grid CN results are reported separately.
- The PINN field is never altered.
- Off-node interpolation bias is small and conservative against an independent 301³ ground truth.
- Case-1A, Case-1B and Case-2B caveats appear as claimed.
- 91/91 tests pass, and the frontend type-checks and builds.

The defects are in how validation **state** is derived and propagated, not in the comparison numerics.

## Findings

| ID | Severity | Location | Finding | Status |
|---|---|---|---|---|
| **H-1** | **High** | `validation.py:411-469` (energy branch), `:566-630` (overall); `services.py:198-208` (`_read_canonical_metrics`), `:273-311` (`list_cases`), `:313-346` (case detail) | Missing or null canonical evidence is treated as passing. With no `metrics.json`, the BC and PDE axes become `unvalidated` (scope `none`). The energy axis becomes **`pass`** with summary "Canonical converged imbalance = 0.000%" (from `(hist_eps or 0)`), and the overall status becomes **`pass`, "All Gates & Diagnostics Clean"**, with `scientifically_validated=True` in the catalogue, the case detail and run metadata. Metrics that lack only the energy keys also give energy `pass`. `unvalidated` and `not_run` axes never block the overall pass. | **Confirmed** (evidence §5b) |
| **H-2** | **High** | `services.py:600-615`, `:643`, `:895`; `App.tsx:153-161`, `:95-107`, `:120-125`, `:188-190`; `OverviewDashboard.tsx:271` | `scientifically_validated` is computed **before execution** (`execution_status="queued"`) and returned for running, cancelled and failed jobs. Only the success path overwrites it. Observed on `/status`: `running` → `true`; `cancelled` → `true`. The Recent Runs table renders that submit-time flag as a green "Canonical Validated" badge and never refreshes it, so a cancelled or failed canonical run shows "Canonical Validated" next to its status. The mechanism predates Package 2, but Package 2 owns the validation state, and Review 3 item 1 requires that such runs cannot be marked validated. | **Confirmed** on the API (§5c). UI confirmed by reading the code, not in a browser |
| M-1 | Medium | `validation.py:484-494`, `:577-590` | Contradictory status for canonical **reference** runs. The PINN surrogate rel-L2 gate (3% for Case-2B) is applied to the reference solver's own discretization error. A completed 9³ CN run gives overall `fail` labelled "Canonical Reference Execution **Completed**", and the model axis says the run "**did not complete** (status='completed')". `/metadata` for the same run still says `scientifically_validated: true`. | Confirmed (§5d) |
| M-2 | Medium | `services.py:1245`, `validation.py:504-514` | `is_coarse_primary` is true only for non-canonical runs. Canonical comparisons against an **on-grid** CN (Case-2A with `crank_nicolson`; Case-1C's `auto` fallback when `t[1] < 0.5 s`) are labelled "Reference Comparison Compliant: live comparison against **validated** reference", with no coarse warning. Only Case-2B has the validated/coarse split. At tested grids the values are close to analytical (0.114% vs 0.104%), so no verdict is wrong today, but the label is false. | Confirmed (§3b) |
| M-3 | Medium | `validation.py:577-597`, run path `services.py:833-848` | Coarse canonical **reference-mode** runs (for example Case-2B CN at 21³, 1.32% from the validated reference) are `reference_only` / "Canonical Reference Solver", with `scientifically_validated: true` and no preview-grid caveat. Preview-grid limitations are only added for PINN runs. | Confirmed (§5d) |
| M-4 | Medium | `VisualisationSuite.tsx:394-423` (header `:403`) | The CSV frame export writes `grid=<full nx×ny×nt>` in its header while the rows come from the auto-downsampled preview, and records no `t_stride`, `spatial_stride` or `downsampled` flag. This fails Review 2 item 5 for CSV; the JSON export carries them. | Confirmed by reading the code |
| M-5 | Medium | `OverviewDashboard.tsx:271-279` | Even for completed runs, the Recent Runs table uses only the binary flag. Case-1A and Case-2B runs (`pass_with_limitations`) show the same green "Canonical Validated" as clean runs, so the amber caveat is not visible there (Review 3 item 7). The E2E only asserts this on the results view. | Confirmed by reading the code |
| L-1 | Low | `services.py:1143` | The validated reference is decimated in time (`sol.t[::2]`, `sol.T[::2]`) before interpolation. At off-node grids the reference's own interpolation error is 0.0405% rel L2 (L∞ 0.18 K) instead of 0.0236% without decimation. The reported PINN error is biased **high** by about 0.004 pp at 31³, which is conservative. | Confirmed (§3a) |
| L-2 | Low | `validation.py:77-107` | When a dimension doesn't divide evenly (for example canonical 100×100×100), auto-strides drop the far wall x = L and y = L from the preview. Not reachable at canonical 101 grids. The UI does show the stride note. | Confirmed (§4) |
| L-3 | Low | `services.py:1159-1165` (`RegularGridInterpolator` path) | The interpolated reference at t = 0 and on the boundary faces differs from the 301³ ground truth by up to 0.098 K and 0.145 K (linear interpolation of the IC hotspot and wall-step rows). The exact IC and BC could be evaluated on those slices. Effect on metrics is negligible. | Confirmed (§3a) |
| L-4 | Low | `validation.py:110-121` | For Case-1A, the historical "IC error" is taken from the global `l_inf` of `metrics.json`. It is numerically the t = 0 corner value, but the metric is conflated. Live runs compute the true IC error, so displayed live values are correct. | Confirmed by reading the code |
| ~~L-5~~ | — | `pytest` run | Withdrawn. One full run took 707 s, but a second gave 183.5 s, matching Package 1. Not a regression (evidence §2a). | Not reproduced |
| L-6 | Low | `PROGRESS.md`, `reports/TASK_006_GAP_AND_RISK_REGISTER.md` (working tree) | They already record Package 2 "DONE (PASS)" and G-03, G-18 and G-19 "CLOSED — Claude Review PASS" before this review. Package 1 is recorded as "DONE (PASS)" although its review verdict was APPROVED WITH MINOR FINDINGS. | Confirmed |
| I-1 | Info | `services.py:659-661` | A `wait_for_completion` timeout sets `cancel_event`, so it is reported as "cancelled by request" rather than `simulation_timeout`. This predates Package 2. | Confirmed |

## Assessment by review area

### Review 1 — reference interpolation and comparison: sound, with labelling gaps (M-2, L-1, L-3)

| Item | Verdict | Basis |
|---|---|---|
| 1. Validated 101×101×201 CN loaded and interpreted correctly | Pass | `solve_reference(nx=101, ny=101, nt=201)`. Reproduces 0.3052% exactly at 101³ |
| 2. Coordinates aligned | Pass | `_aligned_step` checks divisibility **and** `np.allclose` on coordinates; my 301³ check asserted alignment independently |
| 3. Exact slicing only when nodes coincide | Pass | 51³ and 51×51×21 use `exact_aligned_subgrid`; 31³ falls back to interpolation |
| 4. Off-node interpolation appropriate | Pass, with L-1 | Trilinear on a 101-node grid. Reference error 0.04% against a PINN error of 0.32%, conservative direction |
| 5. IC and BC consistent after interpolation | Pass, with L-3 | Deviations ≤ 0.15 K, only from interpolation |
| 6. Consistent metrics | Pass | One `compute_error_metrics` and one `T_base`; same domain, no masks |
| 7. Coarse vs canonical distinguished | **Partial** | Case-2B: yes (separate `coarse_reference_comparison`). Other canonical cases with on-grid CN: no (M-2) |
| 8. PINN never modified | Pass | `job.T_field` is passed unchanged in both paths |
| 9. Missing or invalid reference fails safely | Pass for reference data | `bounds_error=True` on the interpolator; misaligned grids interpolate rather than slice. (Missing *canonical metrics* do not fail safely: H-1) |

### Review 2 — auto-downsampling and outputs: mostly sound (M-4, L-2)

- Limits are enforced on the response only. The simulation, `T_field` and the energy audit stay full-resolution.
- `original_shape`, strides and `downsampled` are all returned, and coordinates are sliced in step with the field.
- Strides are deterministic, and the compare call reuses them so error fields align.
- Results-view labels state "Preview strides … of 101x101x101 full evaluation".
- The JSON export discloses downsampling and provenance. The CSV export does not (M-4).
- Very small 1D, 2D and odd grids are handled. Grids that don't divide evenly drop the far wall (L-2).

### Review 3 — validation state: **fails** (H-1, H-2, M-1, M-3, M-5)

| Item | Verdict |
|---|---|
| 1. Failed, cancelled or incomplete runs cannot be validated | **Fail** (H-2). The assessment axis itself is correct for `failed`/`cancelled`, but the exposed flag is not |
| 2. Historical evidence not presented as current-run validation | Pass. `evidence_scope` and `historical_vs_live_note` separate them |
| 3. `evidence_scope` consistent with evidence | **Fail** (H-1). The energy axis claims `historical_canonical` with no historical value present |
| 4. Failed gates not hidden by an overall PASS | Pass for *failed* gates (negative tests reproduce). **Fail** for *absent* gates (H-1) |
| 5. Reference-only vs PINN distinguished | Pass in labels. The PINN gate is misapplied to reference runs (M-1) |
| 6. Case-specific thresholds | Pass. `CANONICAL_THRESHOLDS` matches recorded gates (Case-2B 3% / 1.5%, Case-1B 0.5%, Case-0 IC 0.05) |
| 7. Amber caveats visible | Pass on results and catalogue; **fail** on Recent Runs (M-5) |
| 8. Null metrics not treated as passing | Pass for Case-1B ΔU (null preserved). **Fail** for energy, PDE and BC evidence (H-1) |
| 9. Contradictory combinations impossible | **Fail** (M-1; and H-2: `status=cancelled` with `scientifically_validated=true`) |

Spot checks the brief asked for:
- **Case-1A:** 8.470 K IC → `warning` "IC Corner Limitation"; 5.92% early-window ΔU limitation present; overall `pass_with_limitations`. Correct.
- **Case-2B:** startup smoothing → `pass_with_limitations`. The 3.11% ΔU caveat and the ADR-020 post-step window limitation are present. Correct.
- **Case-1B:** `delta_u_rel_diff_at_final` is `null`, not 0, with the adiabatic limitation present. Correct.

### Review 4 — regression and reproducibility: pass

- **Tests:** full suite 91 passed (twice; 183.5 s on the clean run); Package 2 + backend 15 passed.
- **Frontend:** `tsc --noEmit` clean; production build passes.
- **Canonical cases:** no regression. The six canonical metrics reproduce at validated resolution (§5a).
- **Scope:** `physics`, `pinn`, `reference`, `parallel` and `experiments` are unchanged. PDF SHA-256 unchanged.
- **E2E coverage:** extended for the new panels and the JSON export, but does not cover Recent Runs or the CSV export.

## Scientific limitations and unresolved uncertainty

- The interpolation-bias ground truth (CN 301³) carries its own discretization error. I used it only to measure the *difference* between two references at nodes they share.
- The UI parts of H-2, M-4 and M-5 are established by reading the code, not by browser interaction.
- CUDA paths were not exercised (CPU only).
- I did not test a `failed` (exception) job's flag directly. It follows the same code path as `cancelled`, which was observed.
- The memory estimator (`estimate_job_memory_mb`) was reviewed only for the canonical admission path, not calibrated against measured RSS or VRAM.

## Remediation plan for the implementation agent

1. **H-1.**
   - In `build_validation_assessment`, treat absent evidence as not-passed. For a canonical PINN, if `canonical_metrics` is `None`, or a required gate value (rel L2, converged εE, held-out PDE) is missing or non-finite, set that axis to `not_run` or `fail`, never `pass`.
   - Remove the `(hist_eps or 0)` fallback text.
   - Require every **required** gate (comparison or historical rel L2, energy, PDE) to be `pass` or `pass_with_limitations` with a real `measured_value` before `scientifically_validated=True`.
   - In `list_cases` and `get_case`, a checkpoint without readable `metrics.json` must not be validated.
   - Add a regression test using a scratch `outputs_dir` without `metrics.json`, plus one with metrics missing the energy keys.
2. **H-2.**
   - `_SimulationJob.scientifically_validated` must be `False` until the success path assigns it, and set to `False` in the `InterruptedError`, `TimeoutError` and `Exception` handlers.
   - In the frontend, refresh the Recent Runs row's validation fields from `res.metadata` on completion and from status on terminal states, or show "pending" until completion.
   - Add an API test: submit without waiting → `scientifically_validated == false` while running and after cancel.
3. **M-1 / M-3.**
   - Do not apply PINN surrogate gates to reference-mode runs. Report the reference-vs-validated difference as an informational discretization metric, and add a preview-grid limitation for reference runs off the validated grid.
   - Correct the "did not complete" text so it is used only when `execution_status != "completed"`.
4. **M-2.** Mark any on-grid CN reference used for a canonical comparison as `coarse` (or "on-grid, not the validated benchmark") unless it is the validated grid.
5. **M-4 / M-5.**
   - Add `downsampled`, `t_stride`, `spatial_stride`, the returned shape and the original shape to the CSV header.
   - Drive the Recent Runs badge from `validation_summary_status` / `overall_status` (amber for caveats).
   - Extend the E2E to check both.
6. **L-1 / L-3 (optional).** Interpolate from the full 201-step validated CN, and evaluate the exact IC and BC on t = 0 and wall slices.
7. **L-6.** Revert the "DONE (PASS)" / "CLOSED — Claude Review PASS" claims in `PROGRESS.md` and the gap register until Package 2 passes review. Record Package 1 as APPROVED WITH MINOR FINDINGS.

After remediation, re-run this review's probes (evidence §§3–5) and the full suite.

## Acceptance decision

**FAIL. Package 2 is not safe to commit.** H-1 and H-2 must be fixed and re-reviewed. M-1 to M-5 should be fixed in the same pass, because they share the validation-state code. The Low findings do not block committing.
