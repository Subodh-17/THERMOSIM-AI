# TASK 006 — Package 2: Scientific Integrity Report

**Baseline Commit:** `17f40a4`  
**Audit Date:** 2026-12-15  

---

## 1. Before / After Scientific Transparency Matrix (Findings 1–4)

| Area | Before Package 2 | After Package 2 |
|---|---|---|
| **`Case-2B` Reference Comparison (`G-03`)** | `/compare` ran Crank-Nicolson only on the coarse request grid (`51x51x51` -> `dt=20s` or `51x51x21` -> `dt=50s`), causing users to see **`0.6090%`** / **`1.3423%`** vs the documented **`0.3052%`** (`metrics.json`) with no explanation. | Live solves validated Crank-Nicolson at **`101x101x201` (`dt = 5.0 s`)** (`~0.297 s`), evaluates exact subgrid alignment or `RegularGridInterpolator(linear)` (`0.2997%` at `51x51x51`, `0.3052%` at `101x101x101`), AND reports `coarse_reference_comparison` (`0.6090%` at `51x51x51`) + `canonical_validation_baseline` separately. |
| **Canonical 2D Resolution (`G-18`)** | Blanket `max_total_grid_points = 250,000` blocked validated `Case-2B` (`101x101x101 = 1,030,301` pts) from executing in-app without any memory estimation. | Preserves `250,000` cap on custom & on-demand training runs; admits canonical `pinn_pretrained`/`reference` runs up to `1,030,301` pts (`max_canonical_2d_grid_points`), enforces RAM (`512 MB`) & VRAM (`1024 MB`) pre-allocation budgets (`422 memory_budget_exceeded`), and uses `auto_downsample` (`<= 250,000` serialized points) for interactive UI delivery. |
| **Validation Badge Integrity (`G-19`)** | Blanket green `"Canonical Validated"` appeared on all 5 PINN cases, obscuring `Case-1A` (`8.47 K` IC corner, `5.92%` early `Delta U`) and `Case-2B` (`0.907 K` startup smoothing, `3.11%` early `Delta U`, ADR-020 post-step window, coarse grids). | 8-axis `ValidationAssessment` surfaces per-axis status (`pass`, `pass_with_limitations`, `warning`, `fail`, `unvalidated`, `reference_only`, `not_applicable`, `not_run`), forces `fail` if any gate fails, separates `historical_canonical` vs `current_run` vs `hybrid` evidence, and turns `Case-1A`/`Case-2B` pills amber `(Caveats)`. |
| **Scientific Provenance** | Exports lacked full metric equations, canonical tolerances, checkpoint SHA-256 + `allow_tf32`, reference solver discretization flags, and coarse-vs-validated breakdown. | Full provenance embedded in `/metadata`, `/compare`, Provenance UI tab, `Export Full JSON`, and `Export Frame CSV` headers. |

---

## 2. `Case-2B` Discretization Sensitivity Breakdown (`G-03`)

Measured live against promoted canonical checkpoint `StepLiftedHeatPINN` (`67861bf81e55c8f6`):

| Evaluation Grid (`nx x ny x nt`) | Crank-Nicolson Grid (`cn_nt`, `dt`) | Relative $L_2(\Delta T)$ | $L_\infty$ Error | Classification |
|---|---|---|---|---|
| `51 x 51 x 21` | `51 x 51 x 21` (`dt = 50.0 s`) | `1.3423%` | `3.7222 K` | Coarse on-grid CN (`coarse_reference_comparison`) |
| `51 x 51 x 21` | `101 x 101 x 201` (`dt = 5.0 s`) | `0.3423%` | `0.9056 K` | Validated CN subgrid (`[::2, ::2, ::10]`) |
| `51 x 51 x 51` | `51 x 51 x 51` (`dt = 20.0 s`) | `0.6090%` | `3.4091 K` | Coarse on-grid CN (`coarse_reference_comparison`) |
| `51 x 51 x 51` | `101 x 101 x 201` (`dt = 5.0 s`) | `0.2997%` | `0.9056 K` | Validated CN subgrid (`[::2, ::2, ::4]`) |
| `31 x 31 x 31` | `101 x 101 x 201` (`dt = 5.0 s`) | `< 0.60%` | `< 1.0 K` | `RegularGridInterpolator(linear)` over validated CN |
| **`101 x 101 x 101`** | **`101 x 101 x 201` (`dt = 5.0 s`)** | **`0.3052%`** | **`2.0013 K`** | **Exact canonical validated baseline (`metrics.json`: `0.00305238668`)** |

---

## 3. Canonical Case Baselines & Disclosed Limitations (`metrics.json` Verified)

| Case | Rel $L_2(\Delta T)$ (Gate) | Gated $\varepsilon_E$ (`Nt=401` / Gate) | Held-out PDE (`< 0.01`) | Diagnostic $L_\infty$ / $\Delta U_{\text{max}}$ | Overall 8-Axis Status |
|---|---|---|---|---|---|
| **`Case-0`** | `0.0468%` (`<= 1.0%`) | `0.0168%` (`<= 1.0%`) | `1.307e-6` | `4.80e-4` / `0.0826%` | **`pass`** (clean green at `101x201`) |
| **`Case-1A`** | `0.1998%` (`<= 2.0%`) | `0.7192%` (`<= 1.0%`) | `2.288e-4` | **`8.470 K`** / **`5.923%`** | **`pass_with_limitations`** (`IC Corner Limitation`, `Delta U Caveat`) |
| **`Case-1B`** | `0.0294%` (`<= 2.0%`) | `0.0018%` (`<= 0.5%`) | `8.158e-6` | `0.095 K` / `null` (adiabatic) | **`pass`** (at `101x201`; nullable $\Delta U_{\text{rel}} = \text{null}$ preserved) |
| **`Case-1C`** | N/A (Reference-Only) | `<= 1.0%` | N/A | Analytical / Rannacher CN | **`reference_only`** |
| **`Case-2A`** | `0.0852%` (`<= 2.0%`) | `0.0400%` (`<= 1.0%`) | `3.066e-6` | `0.234 K` / `0.1018%` | **`pass`** (at `101x101x101`) |
| **`Case-2B`** | `0.3052%` (`<= 3.0%`) | `0.4188%` (`<= 1.5%`, post-step) | `2.172e-4` | **`2.001 K`** / **`3.107%`** | **`pass_with_limitations`** (startup smoothing, ADR-020 post-step window, `Delta U Caveat`) |

---

## 4. Scientific Provenance Preserved in API & Exports
Every `/metadata`, `/compare`, `Export Full JSON`, and `Export Frame CSV` artifact now preserves verbatim:
- Checkpoint identity (`case_id`, `model_type`, `checkpoint_sha256`, `allow_tf32: false`).
- Executed grid `(nx, ny, nt)`, `original_shape`, `downsampled` / `auto_downsample` stride info, and physical material / IC / BC summary.
- Reference solver identity, time step (`ref_solve_dt`), solve dimensions (`ref_solve_nx`, `ref_solve_ny`, `ref_solve_nt`), and interpolation method.
- Exact `METRIC_DEFINITIONS` formulas (`relative_l2_delta_t`, `relative_l2_abs`, `rmse`, `mae`, `l_inf`, `max_energy_imbalance`).
- Canonical acceptance gates (`CANONICAL_THRESHOLDS`) and full 8-axis `ValidationAssessment`.
