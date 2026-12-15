# TASK 004F.8 Scientific & Conservation Regression Report

**Scope:** Production training (`adam_steps=5000`, `lbfgs_mode="auto"`, `lbfgs_max_iter=300`, `seed=42`, `allow_tf32=False`) and scientific regression validation of promoted `StepLiftedHeatPINN` (`C3`) on `Case-2B`, plus full regression check across all 5 canonical cases (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`).

---

## 1. Promoted `Case-2B` (`StepLiftedHeatPINN`) vs Prior Baselines

Checkpoint SHA-256: **`67861bf81e55c8f69f6c2508d81eae6c2d40b36b0fe7b156ff33412c7a042cc5`**  
Training Runtime (RTX 5070 Laptop GPU, TF32 OFF): Adam `192.68s` (`5000` steps, `float32`) + L-BFGS `59.55s` (`300` max iter, `float64`) = **`252.23s`** (`1109.2 MB` peak VRAM).

| Metric | Gate / Target | Prior `p=1.0` (`384763f4`) | Candidate `C3` (Task 004F.7) | **Promoted Production `C3` (`67861bf8`)** | Status |
|---|---|---|---|---|---|
| Relative $L_2(\Delta T)$ (`Nt=101`) | `<= 3.00%` | `0.811%` | `0.2717%` | **`0.3052%`** (`0.003052`) | **PASS** |
| MAE / RMSE / $L_\infty$ (`Nt=101`) | Low | `0.155 / 0.289 / 17.64 K` | — / `0.866 K` IC | **`0.0502 / 0.0781 / 2.001 K`** | **PASS** |
| IC $L_\infty$ (`t = 0`) | `< 3.0 K` | `~17.64 K` (`p=1.5`: `34.11 K`) | `0.8664 K` | **`0.9068 K`** | **PASS** |
| Converged Post-Step $\varepsilon_E$ (`101x101`, `Nt=201 -> 401`) | `<= 1.50%` & converged | `1.686%` (**FAIL**) | `0.4851%` | **`0.4188%`** (`0.4175% -> 0.4188%`, `rel_chg = 0.297%`) | **PASS** |
| Grid-Refined Post-Step $\varepsilon_E$ (`201x201`, `Nt=201 -> 401`) | Converged & `<= 1.50%` | `1.687%` (**FAIL**) | `0.4858%` | **`0.4185%`** (`0.4172% -> 0.4185%`, `rel_chg = 0.298%`) | **PASS** |
| Stored Energy $\Delta U$ at `10 s` vs CN (`Nt=801`) | Within reference parity | `+1.4%` (`p=1.5`: `-8.81%`) | `+0.3165%` | **`+0.1133%`** | **PASS** |
| Stored Energy $\Delta U$ at `1000 s` vs CN (`Nt=801`) | Within reference parity | — (`p=1.5`: `-1.82%`) | `-0.2445%` | **`-0.2167%`** | **PASS** |
| Held-out Interior PDE MSE | `< 0.01` | `0.0623` (**FAIL**) | `2.158e-4` | **`2.172e-4`** (`pde_rms = 0.01474`) | **PASS** |

*Note on ungated diagnostic:* `delta_u_vs_ref_max_rel = 3.107%` on the coarse `Nt=101` reference comparison grid; against the fine `Nt=801` Crank-Nicolson reference, stored energy agrees to **`+0.113%`** at `t = 10 s` and **`-0.217%`** at `t = 1000 s`. No thresholds were modified or relaxed anywhere.  
*Reproducibility:* Extended physics and `Nt=801` CN checks are reproduced directly by [verify_case2b_c3_physics.py](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/verify_case2b_c3_physics.py) (`outputs/Case-2B/extended_physics.json`).

---

## 2. Full 5-Case Canonical Acceptance Status (`results_summary.json`)

| Case | `model_type` | `relative_l2_delta_t` | Gate | Converged $\varepsilon_E$ (`Nt=401`) | Gate | Held-out PDE MSE | Status |
|---|---|---|---|---|---|---|---|
| `Case-0` | `mlp` | `0.0468%` | `<= 1.0%` | `0.0168%` | `<= 1.0%` | `1.307e-6` | **PASS** |
| `Case-1A` | `mlp` | `0.1998%` | `<= 2.0%` | `0.7192%` | `<= 1.0%` | `2.288e-4` | **PASS** |
| `Case-1B` | `mlp` | `0.0294%` | `<= 2.0%` | `0.0018%` | `<= 0.5%` | `8.158e-6` | **PASS** |
| `Case-2A` | `mlp` | `0.0852%` | `<= 2.0%` | `0.0400%` | `<= 1.0%` | `3.066e-6` | **PASS** |
| **`Case-2B`** | **`step_lifted`** | **`0.3052%`** | `<= 3.0%` | **`0.4188%`** | `<= 1.5%` | **`2.172e-4`** | **PASS** |
