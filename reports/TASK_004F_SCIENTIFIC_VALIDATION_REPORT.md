# TASK 004F Scientific Validation, Conservation & Visualization Report

> **Correction notice (Task 004F.5, 2026-12-14).** The independent audit (`reports/CLAUDE_TASK_004F_INDEPENDENT_AUDIT.md`) found that some figures in this report do not hold, and `reports/TASK_004F5_REMEDIATION_REPORT.md` gives the corrected values. The text below is kept unchanged as the historical record. In particular:
> - Case-2B post-step $\varepsilon_E$ of `1.232%` was measured on a coarse $N_t=101$ grid. Converged at $N_t=401$ it is `1.686%`, above the 1.5% gate (ADR-020). The checkpoint described here was replaced on 2026-12-15 by the time-graded p = 1.5 model (ADR-023): converged `0.660%`, relL2 `1.38%`, stored energy `1.8%` below the reference at 1000 s (disclosed, not gated).
> - The full-interval maxima (`24.19%` PINN, `27.20%`/`26.04%` CN) are non-convergent quadrature artifacts. They are informational only.
> - All Task 004F **training** speedups (`9.53x`, `6.17x`, `6.48x`, `4.19x`, `56.38x`, `36.47x`, `3.23x`, `1.95x`) and the 1D GPU `0.88x` are retracted (ADR-021). Prediction speedups are unaffected apart from about a 10% bias from the in-process telemetry thread on the sequential baseline.


**Date:** 2026-12-14  
**Repository:** `F:\wce 2027 thermosim AI`  
**Audit Scope:** PS3 MUST-HAVE §3.3 & §3.4 Scientific Accuracy, Full-Interval & Post-Step Energy Conservation, `fields.npz` Provenance Export, and Multi-Timestamp 2D Visualization (`GAP-MH-04`, `GAP-MH-05`, `GAP-MH-06`, `GAP-MH-07`, `GAP-MH-08`).

---

## 1. Canonical Validation Summary Across All 5 Cases

Re-evaluation of all canonical trained checkpoints via `experiments/pinn/run_validation_suite.py --reeval-only --ablation` produced the following verified accuracy, energy-conservation, residual, and memory metrics (TF32 disabled, RTX 5070 Laptop GPU `8150.6 MB`, PyTorch `2.14.0+cu130`):

| Case ID | Dim | Optimizer | Reference Solver | Rel. L2 ($\Delta T$) | MAE | RMSE | $L_\infty$ | Held-out PDE MSE | Post-Step / Reported Max $\epsilon_E$ | Full-Interval Max $\epsilon_E$ (`t >= 0`) | Peak VRAM (Eval/Train MB) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `Case-0` | 1D | Adam + L-BFGS | Analytical DeepXDE (`Case-0`) | `0.00047` (`0.047%`) | `9.40e-5` | `1.19e-4` | `4.80e-4` | `1.31e-6` | `0.00015` (`0.015%`) | `0.00015` | `153.7` |
| `Case-1A` | 1D | Adam only (`lbfgs_mode="never"`) | Analytical Robin (`Case-1A`) | `0.00200` (`0.200%`) | `0.0445 K` | `0.1631 K` | `8.470 K` | `2.29e-4` | `0.00697` (`0.697%`) | `0.00697` | `103.4` |
| `Case-1B` | 1D | Adam + L-BFGS | Analytical Neumann (`Case-1B`) | `0.00029` (`0.029%`) | `0.0115 K` | `0.0161 K` | `0.095 K` | `8.16e-6` | `0.00002` (`0.002%`) | `0.00002` | `143.8` |
| `Case-2A` | 2D | Adam + L-BFGS | Analytical MMS (`Case-2A`) | `0.00085` (`0.085%`) | `0.0132 K` | `0.0194 K` | `0.234 K` | `3.07e-6` | `0.00028` (`0.028%`) | `0.00028` | `1101.8` |
| `Case-2B` | 2D | Adam + L-BFGS | 2D Sparse Crank-Nicolson (`nt=201` -> `101`) | `0.00811` (`0.811%`) | `0.0579 K` | `0.2075 K` | `20.035 K` | `0.06200` | `0.01232` (`1.232%`, `t >= 20s`, `Nt=99`) | **`0.24190` (`24.19%`)** | `1102.0` |

Every canonical case achieves $\text{Rel. L2 } (\Delta T) < 1\%$, beating the $< 2\%$ scientific target.

---

## 2. Full-Interval vs Post-Step Energy Conservation Analysis (`Case-2B`)

Per Task 004.5 (`GAP-MH-04`), reporting *only* the post-step window (`t >= 20.0 s`, odd `Nt = 99`) without also persisting the full-interval energy imbalance obscured an important mathematical behavior at $t = 0$. `src/thermosim/pinn/evaluate.py` and `results_summary.json` now compute, validate, and persist **both** windows openly:

1. **PINN Full-Interval Energy Audit (`Case-2B`, `t in [0, 1000] s`):**
   - `full_interval_max_energy_imbalance` = **`0.24190`** (`24.19%`)
   - `full_interval_final_energy_imbalance` = **`0.02625`** (`2.62%`)
   - `full_interval_q_bdry_by_face_J` = `{"left": 5609867.65, "right": -457209.28, "bottom": 1363.60, "top": 1903.89}` J/m
2. **PINN Post-Step Energy Audit (`Case-2B`, `t >= 20.0 s`, odd `Nt = 99`):**
   - `post_step_max_energy_imbalance` = **`0.01232`** (`1.23% <= 1.5%`)
   - `final_energy_imbalance` = **`0.00167`** (`0.17%`)
   - `q_bdry_by_face_J` = `{"left": 4729449.10, "right": -456914.50, "bottom": 1746.94, "top": 821.70}` J/m
3. **Independent Verification Against Exact 2D Crank-Nicolson Reference Field (Preflight Phase A):**
   To distinguish PINN approximation error near the left step-Dirichlet edge (`L_inf = 20.035 K`, held-out PDE MSE `0.06200`) from uniform time-quadrature bias over the analytic $q(0, t) \propto t^{-1/2}$ step singularity, `audit_energy_conservation` was evaluated directly on the Crank-Nicolson reference temperature grid (`nx = 101, ny = 101`):
   - CN `nt = 101`: `full_max = 0.27200`, `post_max (t >= 20 s) = 0.00643`
   - CN `nt = 201`: `full_max = 0.26043`, `post_max (t >= 20 s) = 0.00590`
   - The semi-infinite heat flux integral into the left face (`5.61 MJ - 4.73 MJ = 0.88 MJ` in the first 20 s) creates an integrable $t^{-1/2}$ singular flux at $t = 0^+$; composite Simpson integration on uniform $\Delta t = 10\text{ s}$ (even on the Crank-Nicolson reference solution itself) overestimates early cumulative heat input by `~26–27%` until the thermal layer resolves across $\Delta t$. Outside $t < 20\text{ s}$, PINN imbalance settles to `1.232%` max and `0.167%` final, compared to CN's `0.643%` max on `nt=101`.

**Boundary-Flux Cross-Checks (`boundary_flux_rmse` vs analytical/CN reference fluxes):**
- `Case-1A`: `{"left": 44.83, "right": 468.26}` W/m$^2$
- `Case-1B`: `{"left": 3.76, "right": 6.68}` W/m$^2$
- `Case-2B`: `{"right": 36.69, "bottom": 120.71, "top": 36.01}` W/m$^2$ (Dirichlet `left` face flux magnitude differs at step $t=0$ where CN finite-difference $O(1/\Delta x)$ differs from smooth neural gradient)

---

## 3. Section 3.5 Dataset Provenance & `fields.npz` Persistence (`GAP-MH-05`, `GAP-MH-06`, `GAP-MH-07`)

- **`ProblemSpec.case_manifest()` (`src/thermosim/physics/problem.py`):**
  Every canonical case (`Case-0`, `Case-1A`, `Case-1B`, `Case-1C`, `Case-2A`, `Case-2B`) now explicitly includes:
  - `coordinate_units`, `time_units`, `temperature_units`
  - `material.units` (`k`, `rho`, `cp`, `alpha`)
  - `initial_temperature` (`description`, `T0_K_range`, spatial probes `sample_probes`, `units`)
  - `boundary_conditions.*.units` and `source_terms`
- **Dense Field Persistence (`save_prediction_fields_npz` / `load_prediction_fields_npz`):**
  Each `experiments/pinn/outputs/<CaseID>/fields.npz` archive stores compressed `float64` `T_pinn`, `T_ref`, `x`, `y`, `t`, plus `metadata_json` containing schema version `thermosim.fields.v1`, complete `case_manifest`, exact grid resolution (`nx`, `ny`, `nt`), array shape/dtype, `reference_source`, `checkpoint_path`, and SHA-256 `checkpoint_sha256` integrity hash. All 5 canonical `fields.npz` files pass strict round-trip shape & finiteness validation in `pytest`.

---

## 4. Multi-Time 2D Heat Propagation & Comparison Plots (`GAP-MH-08`)

`plot_pinn_diagnostics` (`src/thermosim/pinn/evaluate.py`) now produces two distinct multi-time visualizations for 2D cases (`Case-2A`, `Case-2B`) in addition to 1D cases:
1. `comparison.png`: 3x5 multi-timestamp comparison grid (`Ref`, `PINN`, `|Err|`) across 5 temporal snapshots (`0%, 25%, 50%, 75%, 100%` of $t_{\max}$) with physical aspect ratio (`aspect="equal"`), shared temperature/error colorbars, and consistent SI unit formatting (`t={tv:.3g}s`, dimensionless for `Case-0`).
2. `heat_propagation_profiles.png`: Spatial centerline temperature profiles $T(x, y_{\text{mid}}, t_k)$ at the 5 snapshots paired with a center-point temporal probe $T(x_{\text{mid}}, y_{\text{mid}}, t)$ tracking thermal penetration over time.
