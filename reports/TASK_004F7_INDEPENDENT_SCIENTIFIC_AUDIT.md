# TASK 004F.7 — Independent Scientific Audit of `C3_erfc_step_lifted`

**Date:** 2026-12-15  
**Target Candidate:** `experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/` (`model.pt` SHA-256 `ed7744d998c679dbe9...`, `size = 404,837` bytes)  
**Hardware / Precision Environment:** RTX 5070 Laptop GPU (`8150.6 MB` VRAM), Intel i9-14900HX (`24C/32T`), Python `3.11.0`, PyTorch `2.14.0+cu130` (`CUDA 13.0`), `allow_tf32=False`, `float32_matmul_precision="highest"`.

---

## 1. Mathematical & Physical Derivation Audit

`StepLiftedHeatPINN` (`experiments/pinn/remediate_case2b_candidates.py:130-154`) decomposes the `Case-2B` dimensionless temperature $\theta(\tilde{x}, \tilde{y}, \tilde{t}) = (T - 300)/100$ as:
$$\theta(\tilde{x}, \tilde{y}, \tilde{t}) = \theta_{\text{step}}(\tilde{x}, \tilde{t}) + \theta_{\text{NN}}(\tilde{x}, \tilde{y}, \tilde{t}), \qquad \theta_{\text{step}}(\tilde{x}, \tilde{t}) = \Delta\theta_{\text{step}}\,\operatorname{erfc}\!\left(\frac{\tilde{x}}{2\sqrt{\text{Fo}_{\max}\,\tilde{t}}}\right)\mathbf{1}_{\tilde{t} > 0}, \quad \Delta\theta_{\text{step}} = 0.5$$

1. **Governing PDE Residual ($\tilde{t} > 0, \tilde{x} > 0$):** Because `Case-2B` solves linear constant-property transient conduction ($\partial_{\tilde{t}}\theta = \text{Fo}_{\max}\nabla_{\tilde{\mathbf{x}}}^2\theta$, $q'''=0$), and $\partial_{\tilde{t}}\theta_{\text{step}} = \text{Fo}_{\max}\partial_{\tilde{x}\tilde{x}}\theta_{\text{step}}$ analytically with $\partial_{\tilde{y}\tilde{y}}\theta_{\text{step}} \equiv 0$, the step term contributes **zero** analytical PDE error. Direct `float64` CUDA autograd across 1,000 interior points (`task-1390`) verified $\max |\partial_{\tilde{t}}\theta_{\text{step}} - \text{Fo}_{\max}\partial_{\tilde{x}\tilde{x}}\theta_{\text{step}}| = \mathbf{3.33 \times 10^{-16}}$.
2. **Initial-Condition Compatibility ($\tilde{t} = 0$):** `t_pos_mask = (t_t > 0.0)` and `t_safe = torch.where(t_t > 0.0, t_t, 1.0)` guarantee $\theta_{\text{step}}(\tilde{x}, 0) \equiv 0$ everywhere with zero division-by-zero `NaN`s in backward graphs. At $\tilde{t}=0$, $\theta_{\text{NN}}$ fits the smooth Gaussian IC $T_0(x, y) = 300 + 100\exp(-((x-0.2)^2 + (y-0.15)^2)/0.005)$. At the heated wall $x=0$, $T_0(0, y) \in [300.00037, 300.03353]\text{ K}$, so lifting $\Delta T_{\text{step}} = 50\text{ K}$ leaves a smooth $\le 0.0335\text{ K}$ corner adjustment cleanly resolved by $\theta_{\text{NN}}$.
3. **Boundary Conditions ($\tilde{t} \ge 10^{-6}$):**
   - Left Dirichlet ($x=0$): `x_t` is passed directly (unclamped) to $C^\infty$ `torch.special.erfc`, yielding exact boundary value $\theta_{\text{step}}(0, \tilde{t}>0) = 0.5$ ($T=350\text{ K}$) and exact singular flux $-\Delta\theta_{\text{step}} / \sqrt{\pi\,\text{Fo}_{\max}\,\tilde{t}}$ without PyTorch subgradient zeroing. Live measured left-wall rate at $t = 10\text{ s}$: **`35,727.7 W/m`** vs semi-infinite analytical `35,967 W/m` (`-0.67%`).
   - Top/Bottom Neumann ($y = 0, 0.3\text{ m}$): $\partial_{\tilde{y}}\theta_{\text{step}} \equiv 0$, preserving adiabatic BCs cleanly.
   - Right Robin ($x = 0.4\text{ m}$): `erfc` contributes a smooth tail ($\le 0.0081$ / `0.81 K` by `1000 s`), which $\theta_{\text{NN}}$ compensates inside the combined Robin residual.
4. **SI Dimensional Consistency:** Scaling $T = 300 + 100\,\theta$, $L_{\text{ref}} = 0.4\text{ m}$, $t_{\max} = 1000\text{ s}$, $\text{Fo}_{\max} = 0.08654112434228745$, SI fluxes `[W/m^2]`, and energies `[J/m]` were verified consistent.

---

## 2. Independent Reproduction of All Reported Metrics

Verified live via `.venv\Scripts\python.exe` against `Case-2B` CN references (`task-1371`, `task-1390`, and temporal diagnostic run) and compared against the Task 004F.6 report:

| Metric | Task 004F.6 Claim | Independent Reproduction | Formal Gate | Status |
|---|---|---|---|---|
| **Relative L2 ($\Delta T$)** (`nt=101`, CN `nt=201[::2]`) | `0.272%` (`0.00272`) | **`0.2717%` (`0.002717`)** | `<= 3.0%` | **PASS** |
| **MAE / RMSE (`101^3` grid)** | `0.0411 K / 0.0695 K` | **`0.04113 K / 0.06953 K`** | — | Verified |
| **Global Max Error ($L_\infty$)** | `2.02 K` | **`2.0248 K`** *(occurs at $t=10\text{ s}$)* | — | Verified |
| **Initial-Condition Max Error ($t=0$)** | `0.87 K` | **`0.8664 K`** (`rmse = 0.2858 K`) | — | Verified |
| **Minimum Predicted Temperature ($T_{\min}$)** | `299.74 K` | **`299.7437 K`** (`-0.26 K` minor undershoot vs `300 K`) | — | Verified |
| **Converged Energy Imbalance (`101 x 101`, `Nt=101/201/401`)** | `0.485%` (`Nt=401`) | **`0.4631% / 0.4854% / 0.4851%`** (`rel_chg = 6.06e-4`, `converged=True`) | `<= 1.5%` | **PASS** |
| **Spatially Refined Energy Imbalance (`201 x 201`, `Nt=201/401`)** | *(Newly verified)* | **`0.4861% / 0.4858%`** (`rel_chg = 5.40e-4`, `converged=True`) | `<= 1.5%` | **PASS** |
| **Stored-Energy Error at `10 s` (vs coarse CN `nt=201`)** | `+3.13%` | **`+3.1332%`** (`720,201.7` vs `698,321.9 J/m`) | — | Verified |
| **Stored-Energy Error at `10 s` (vs fine CN `201x201x801`)** | `+0.315%` | **`+0.3165%`** (`720,201.7` vs `717,942.0 J/m` in `task-1390`; `+0.315%` on `101^3` grid) | — | Verified |
| **Stored-Energy Error at `1000 s` (vs coarse / fine CN)** | `-0.25%` | **`-0.2484%`** (vs CN201) / **`-0.2445%`** (vs CN801 `5,318,953.5 J/m`) | — | Verified |
| **Boundary Flux RMSE (`R / B / T` [W/m$^2$])** | `36.6 / 29.3 / 28.5` | **`36.62 / 29.33 / 28.52`** *(beats `p=1.0` & `p=1.5`)* | — | Verified |
| **Held-Out PDE / IC / BC MSE (`seed+10000` Sobol)** | `2.16e-4` (PDE) | **`2.1577e-4`** (`ic = 8.234e-6`, `bc = 1.229e-5`) | `< 0.01` | **PASS** |
| **Reproducibility / `fields.npz` SHA-256 Parity** | `ed7744d998c679db` | **Confirmed `fields sha match: True`** (`ed7744d998c679db`), `float32` CPU/CUDA parity `1.07e-6 <= 1e-5` | `<= 1e-5` | **PASS** |

---

## 3. Temporal Error Profile (`C3` vs Restored `p=1.0` & `p=1.5`)

Across time (`nt=101`), `C3` stays well-behaved at every step:
- `t=0.0 s`: `rmse = 0.2858 K`, `Linf = 0.8664 K` (vs `20.03 K` on `p=1.0` and `34.11 K` on `p=1.5`)
- `t=10.0 s`: `rmse = 0.3736 K`, `Linf = 2.0248 K`
- `t=20.0 s`: `rmse = 0.1601 K`, `Linf = 0.5229 K`
- `t=50.0 s`: `rmse = 0.0777 K`, `Linf = 0.3320 K`
- `t=100.0 s`: `rmse = 0.0727 K`, `Linf = 0.3536 K`
- `t=500.0 s`: `rmse = 0.0412 K`, `Linf = 0.1081 K`
- `t=1000.0 s`: `rmse = 0.0484 K`, `Linf = 0.2229 K`

Fixed-scale full-interval imbalance (`1.162%` at `t=10 s`) reflects discrete Simpson quadrature across a masked `0 -> 35.7 kW/m` step flux (`Q_left(10s) = 216.7 kJ` vs exact `dU = 720.2 kJ`), not a physics error in `C3`'s temperature field.
