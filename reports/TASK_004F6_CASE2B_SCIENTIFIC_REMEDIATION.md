# TASK 004F.6 — Case-2B Scientific Remediation & Governance Continuation

**Date:** 2026-12-15  
**Repository:** `F:\wce 2027 thermosim AI` (`master`, base commit `ce98ffb` + Task 004F.5 / 004F.6 working-tree updates; **uncommitted, awaiting owner approval**)  
**Authority:** [`WCE_Hackathon_2027_PS3.pdf`](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) (`69,179` bytes, unchanged); zero threshold relaxations; zero Phase 5 UI work.

---

## 1. Governance Restoration & Preservation Verification

Per project-owner clarification, `p=1.5` was authorized only as an investigation candidate rather than promoted as the unconditional canonical model:

| Role | Directory | `model.pt` SHA-256 (prefix) | `t_sample_power` | Status & Integrity Check |
|---|---|---|---|---|
| **Active Canonical `Case-2B`** | `experiments/pinn/outputs/Case-2B/` | `384763f4b6cb95e6` | `1.0` | Restored to original `p=1.0` checkpoint; matches `configs.json`, `manifest.json`, `eval_manifest.json`, `fields.npz`, and `results_summary.json["Case-2B"]`. |
| **Preserved `p=1.0` Archive** | `experiments/pinn/outputs/candidates_task004F5/Case-2B_p1_previous_canonical/` | `384763f4b6cb95e6` | `1.0` | Preserved untouched (`manifest.json`, `model.pt`, `metrics.json`, `history.json`). |
| **Preserved `p=1.5` Candidate** | `experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/` | `61c57249ff90c0d9` | `1.5` | Preserved complete (`model.pt`, `manifest.json`, `eval_manifest.json`, `metrics.json`, `fields.npz`, PNGs). |
| **Candidate `C1` (Pure Modified MLP)** | `experiments/pinn/outputs/candidates_task004F6/C1_modmlp_spatiotemporal/` | `4da4ce57c6979909` | mixed `(x, t)` | Trained separately (`5000` Adam + `300` `float64` L-BFGS, `505.7 s`, `2491.7 MB` VRAM). |
| **Candidate `C2` (Similarity Features)** | `experiments/pinn/outputs/candidates_task004F6/C2_bl_similarity_features/` | `2c7463804a029449` | mixed `(x, t)` | Trained separately (`5000` Adam + `300` `float64` L-BFGS, `282.5 s`, `1366.2 MB` VRAM). |
| **Candidate `C3` (`erfc` Step-Lifted)** | `experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/` | `ed7744d998c679db` | `1.0` | Trained separately (`5000` Adam + `300` `float64` L-BFGS, `248.3 s`, `1111.2 MB` VRAM). |

Re-running `.venv\Scripts\python.exe -m pytest tests/test_pinn/test_pinn_scientific_validation.py -v` on the restored active `p=1.0` canonical version produces `6 passed, 1 failed in 74.55s`: specifically, `Case-2B` passes `relL2 = 0.811% <= 3%` and `Nt=101 epsE = 1.232%`, **and honestly fails** the strict converged `Nt=401` gate (`1.686% > 1.5%`) and uniform held-out PDE cap (`0.0620 > 0.01`) without relaxing any threshold.

---

## 2. Root-Cause Investigation of Physical Errors (`p=1.0` vs `p=1.5`)

Diagnostic evaluation ([`remediate_case2b_candidates.py`](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/remediate_case2b_candidates.py)) isolated the exact origin across all six candidate audit axes:

1. **Evaluation & Reference Solver (Clean):** NOT an evaluation bug. Independent fine Crank-Nicolson (`201 x 201 x 801`) yields $\Delta U_{\text{ref}}(10\text{ s}) = 717,942.0\text{ J/m}$ and $\Delta U_{\text{ref}}(1000\text{ s}) = 5,318,953.5\text{ J/m}$ (matching the semi-infinite analytical integral $2k\Delta T\sqrt{t/\pi\alpha}\cdot L_y \approx 719.3\text{ kJ/m}$ minus Robin edge loss); on the coarse `nt=201[::2]` canonical CN grid, $\Delta U_{\text{ref}}(10\text{ s}) = 698,321.9\text{ J/m}$ (`2.7%` lower from $\Delta t = 5\text{ s}$ Rannacher steps) and $\Delta U_{\text{ref}}(1000\text{ s}) = 5,319,156.7\text{ J/m}$.
2. **Origin of the `34.11 K` Initial-Temperature Error (`p=1.5`):** At `(x = 0, t = 0)`, `Case-2B` prescribes IC $T_0(0, y) = 300\text{ K}$ while left Dirichlet BC enforces $T(0, y, t>0) = 350\text{ K}$. A continuous $C^\infty$ `tanh` MLP must take a single value at `(0, y, 0)`. Under `t_sample_power = 1.5`, left Dirichlet collocation density in $t < 10\text{ s}$ increased ~4.8x (`0.98% -> 4.69%`, down to $\tilde{t} \approx 6\times 10^{-7}$), pulling the neural corner `T(0, x=0)` up to `327.5–334.11 K` (`ic_max_abs_err = 34.11 K`, raising `heldout_ic_mse` `5.8x` from `9.35e-5` to `5.44e-4`). Meanwhile, `p=1.0` oscillates to `291.02–320.04 K` (`L_inf = 20.03 K`, `9 K` below physical minimum).
3. **Origin of the `-8.81%` (`10 s`) and `-1.82%` (`1000 s`) Stored-Energy Shortfalls & Wall Under-Prediction (`p=1.5`):**
   - Temporal-only grading ($\tilde{t} = u^{1.5}$) leaves **$x$ completely uniform** on $[0, 0.4]\text{ m}$, so at $t = 10\text{ s}$ (diffusion layer $\delta \approx 2\sqrt{\alpha t} = 2.35\text{ cm}$, i.e. $\tilde{x} < 0.059$), `~94%` of early-$t$ interior points fall outside the active heated-wall layer.
   - Simultaneously, a smooth global `tanh` network cannot represent the singular $t^{-1/2}$ wall heat flux ($q_{\text{in,left}}(t=0^+) \to \infty$, analytical `35,965 W/m` at $10\text{ s}$). On `p=1.5`, `q_in_left(0)` saturates at `85,094 W/m` and `q_in_left(10 s) = 39,636 W/m`; integrating across $t \in [0, 10]\text{ s}$ delivers **`636,783 J/m` vs `698,322 J/m` (`-61,539 J/m`, `-8.81%`)**. Because the model obeys the PDE well for $t \ge 20\text{ s}$ (`epsE = 0.660%`), that missing `~61–97 kJ/m` startup enthalpy never recovers, leaving `dU(1000 s)` at **`5,222,146` vs `5,319,157 J/m` (`-1.82%`)**.

---

## 3. Unified Candidate Comparison (Identical Canonical Grid, Reference Solver & SI Units)

Every model was evaluated identically (`nx=101, ny=101, nt=101`, converged `Nt=(101, 201, 401)`, `2D Sparse Crank-Nicolson nt=201[::2]`, uniform `seed+10000` held-out Sobol batch):

| Metric (Canonical Gate) | `canonical_p1.0` | `candidate_p1.5` | `C1_modmlp_spatiotemporal` *(Pure Neural)* | `C2_bl_similarity_features` | **`C3_erfc_step_lifted`** *(Recommended)* |
|---|---|---|---|---|---|
| **Representation / Sampling** | `4x128 tanh`, uniform Sobol `p=1.0` | `4x128 tanh`, temporal `t~ = u^1.5` | Modified MLP `4x128 tanh`, mixed `(x, t)` wall-startup grading, `w_ic=20` | `sqrt(t~)`, `tanh(x~/2sqrt(Fo t~ + eps))`, mixed `(x, t)` | Exact step-singularity `erfc` + smooth `4x128 tanh` residual, Sobol `p=1.0` |
| **Rel. L2 ($\Delta T$) (`<= 3.0%`)** | `0.811%` ✓ | `1.377%` ✓ | `0.726%` ✓ | `1.268%` ✓ | **`0.272%`** ✓ |
| **Rel. L2 excl. $t=0$** | `0.585%` | `0.457%` | `0.639%` | `1.006%` | **`0.249%`** |
| **Global Max Abs Error $L_\infty$** | `20.03 K` | `34.11 K` | `9.51 K` | `21.34 K` | **`2.02 K`** |
| **Initial-Condition Max Error $t=0$** | `20.03 K` | `34.11 K` | `9.51 K` | `21.34 K` | **`0.87 K`** |
| **Initial-Condition RMSE $t=0$** | `1.453 K` | `3.343 K` | `0.900 K` | `2.002 K` | **`0.286 K`** |
| **$T_{\min}$ (Data floor $300.0\text{ K}$)** | `291.02 K` | `295.78 K` | `297.75 K` | `296.87 K` | **`299.74 K`** |
| **Max Error $t=10\text{ s}$ / $t \ge 100\text{ s}$** | `10.93 / 0.49 K` | `3.22 / 0.80 K` | `4.02 / 1.79 K` | `8.13 / 1.38 K` | **`2.02 / 0.35 K`** |
| **Stored Energy Err at `10 s` (vs CN `nt=201`)** | `+0.40%` | **`-8.81%`** | `-10.80%` | `-19.92%` | **`+3.13%`** *(only **`+0.315%`** vs fine CN `801`)* |
| **Stored Energy Err at `1000 s`** | `-0.46%` | **`-1.82%`** | `-0.52%` | `-0.84%` | **`-0.25%`** |
| **Converged $\max\varepsilon_E$ (`Nt=401 <= 1.5%`)** | **`1.686%` ✗** | `0.660%` ✓ | `0.458%` ✓ | **`1.823%` ✗** | **`0.485%`** ✓ |
| **Fixed-$E_{\text{scale}}$ Max Imbalance** | `0.391%` | `0.129%` | `0.349%` | `0.409%` | `1.162%` |
| **Boundary Flux RMSE (`R / B / T` [W/m$^2$])** | `36.7 / 120.7 / 36.0` | `56.0 / 48.6 / 56.4` | `62.5 / 84.0 / 60.8` | `95.9 / 80.3 / 76.8` | **`36.6 / 29.3 / 28.5`** |
| **Held-Out PDE MSE (`< 0.01`)** | **`6.20e-2` ✗** | `4.34e-4` ✓ | `3.70e-4` ✓ | `4.76e-3` ✓ | **`2.16e-4`** ✓ |
| **Held-Out IC / BC MSE** | `9.35e-5 / 4.25e-4` | `5.44e-4 / 9.83e-5` | `3.75e-5 / 4.38e-4` | `1.53e-4 / 3.38e-4` | **`8.23e-6 / 1.23e-5`** |

---

## 4. Candidate Engineering Insights & Disclosed Caveats

1. **`C1_modmlp_spatiotemporal` (Best Pure-Neural Non-Ansatz Candidate):** Modified MLP gating + anisotropic `(x, t)` wall-startup grading + boosted `w_ic = 20` cut initial error **3.6x** (`34.11 K -> 9.51 K`), improved overall `relL2` to `0.726%`, dropped `dU(1000 s)` shortfall to `-0.52%`, and passed the converged `Nt=401` gate (`0.458%`) and PDE cap (`3.70e-4`). However, without an analytical or asymptotic $x/\sqrt{t}$ wall structure, any smooth `tanh` network still under-absorbs early flux in $t \in [0, 10]\text{ s}$ (`-10.80%`).
2. **`C2_bl_similarity_features` (Unusable Stiffness):** Feeding nonlinear stretched coordinate `tanh(x~ / 2 sqrt(Fo t~ + eps))` into the MLP without separating the step term creates sharp second-derivative stiffness in $\partial_{\tilde{t}\tilde{t}}$, hurting optimization (`epsE401 = 1.823%` FAIL, `dU(10 s) = -19.92%`).
3. **`C3_erfc_step_lifted` (Clear Technical Winner):** By leveraging exact linearity of the transient heat equation $\theta(\tilde{x}, \tilde{y}, \tilde{t}) = 0.5\operatorname{erfc}(\tilde{x} / 2\sqrt{\text{Fo}_{\max}\tilde{t}})\mathbf{1}_{\tilde{t}>0} + \theta_{\text{NN}}(\tilde{x}, \tilde{y}, \tilde{t})$, the residual field $\theta_{\text{NN}}$ becomes completely smooth ($C^\infty$), while `erfc` carries the exact $t^{-1/2}$ startup singularity analytically. **Implementation Detail Caught Live:** An initial `torch.clamp(x_t, min=0.0)` inside `StepLiftedHeatPINN.forward` zeroed the autograd derivative $\partial_x\operatorname{erfc}|_{x=0}$ at the left wall (`143.75%` spurious energy imbalance); removing `clamp` so `x_t` passes cleanly through $C^\infty$ `torch.special.erfc` yielded exact wall flux (`35,728 W/m` at `10 s`) and `0.485%` converged $\max\varepsilon_E$ at `Nt=401`.
   - **Honest Scope Caveat:** `C3` assumes known constant step jump $\Delta T_{\text{step}} = 50\text{ K}$ on a flat face $x=0$ to lift the 1D semi-infinite wall transient (exact for canonical step-Dirichlet `Case-2B`; would require automatic step-BC detection inside `HeatPINN` or remain a `StepLiftedHeatPINN` class option if promoted cleanly). Furthermore, on the coarse canonical `nt=201[::2]` CN reference, `C3` appears `+3.13%` high in $\Delta U(10\text{ s})$ purely because CN with $\Delta t = 5\text{ s}$ Rannacher steps slightly under-integrates startup energy (`698.3 kJ`), whereas against fine CN (`201 x 201 x 801`, `717.9 kJ`), `C3` (`720.2 kJ`) matches within **`+0.315%`**.

---

## 5. Reproducibility Evidence & Artifacts

- Candidate training & unified evaluation script: [`experiments/pinn/remediate_case2b_candidates.py`](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/remediate_case2b_candidates.py)
- Machine-readable side-by-side summary: [`experiments/pinn/outputs/candidates_task004F6/comparison_summary.json`](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/outputs/candidates_task004F6/comparison_summary.json)
- Per-candidate checkpoints, `manifest.json`, `fields.npz`, and PNGs: `experiments/pinn/outputs/candidates_task004F6/{C1_modmlp_spatiotemporal,C2_bl_similarity_features,C3_erfc_step_lifted}/`
- Seed & Precision: `seed=42`, `TF32=False`, `float32` Adam cosine -> `float64` L-BFGS polish on `RTX 5070 Laptop GPU`.

---

## 6. Recommendation (Awaiting Project-Owner Approval)

**Recommend promoting `C3_erfc_step_lifted` (Option 1 — Best Overall Scientific Closure)** if step-Dirichlet analytical superposition is approved for `Case-2B`: it is the **only** candidate that simultaneously satisfies every formal gate **and** closes every single unresolved physical diagnostic (`relL2 = 0.272%`, `IC Linf = 0.87 K`, `T_min = 299.74 K`, `dU(10 s) = +0.315%` vs fine CN, `dU(1000 s) = -0.25%`, `converged epsE = 0.485%`, `heldout PDE = 2.16e-4`). If strict black-box coordinate MLP without analytical step-lifting is preferred, **`C1_modmlp_spatiotemporal`** is the strongest pure-neural candidate (`0.726%` relL2, `0.458%` epsE401, `9.51 K` IC Linf, `-0.52%` dU at 1000 s, disclosing `-10.80%` early 10 s deficit).

**Stopped cleanly. No candidate has been promoted, and nothing has been committed.**
