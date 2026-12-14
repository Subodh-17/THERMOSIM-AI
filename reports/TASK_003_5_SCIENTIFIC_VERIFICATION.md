# TASK 003.5 — Independent Scientific & Energy Verification Report (Audits A & B)

**Date:** 2026-12-14  
**Scope:** Independent clean-room verification of `thermosim.physics` and `thermosim.reference` (not relying solely on existing `pytest` assertions).

---

## 1. Audit A — Independent Reference Solver Correctness

### 1.1 Analytical PDE / IC / Eigenvalue Verification (Clean-Room Central-Difference Probes)
Evaluated analytical functions directly against $\partial_t T - \alpha \nabla^2 T = 0$, $T(\mathbf{x}, 0) - T_0(\mathbf{x}) = 0$, and boundary/eigenvalue conditions:
- **`Case-0`:** `max|PDE_res| = 5.930e-04` (finite-diff probe error), `max|IC_err| = 0.000e+00`.
- **`Case-1A` ($\text{Bi}=2.0$):** Eigenvalue root residual $\max_m |\lambda_m \tan\lambda_m - 2.0| = \mathbf{7.720\times 10^{-12}}$ ($M=100$ modes). Note: Prior to remediation, `solve_case_1a_analytical` had a `0.4073 K` $O(1/m^2)$ series truncation error at $(x=L, t=0)$ (derived independently by Claude Pro as $\approx 0.4\,\text{K}$); fixed by returning exact `T0` at `t == 0.0` (`max|T(x,0) - 400| == 0.0` verified).
- **`Case-1B`:** `max|PDE_res| = 8.902e-07`, `max|IC_err| = 0.000e+00`.
- **`Case-2A`:** `max|PDE_res| = 6.926e-05`, `max|IC_err| = 0.000e+00`.

### 1.2 Independent Time-Integrator Cross-Check (`scipy.integrate.solve_ivp` Method of Lines `BDF`)
To avoid validating Crank-Nicolson only against closed forms or itself, `Case-1A` (1D) and `Case-2B` (2D mixed Dirichlet + Neumann + Robin) were independently solved using `scipy.integrate.solve_ivp(..., method="BDF")`:
- **`Case-1A` (`nx=101, nt=101`, `CN` vs `BDF` `rtol=1e-9`):** $e_{L_2,\Delta T} = \mathbf{3.254\times 10^{-4}}$ (`float64`).
- **`Case-2B` (`41×31`, $t > 0$, `CN` vs `BDF` `rtol=1e-7`):** $e_{L_2,\Delta T} = \mathbf{5.064\times 10^{-3}}$ (`float64`).

### 1.3 Rannacher Smoothing & 2D Corner / Convergence Verification
- **Rannacher Oscillation Suppression (`Case-1A` at $x=L$):**
  - *Without Rannacher:* `relL2_dT = 3.237e-4`, boundary derivative $\partial_n T(L, t_0\dots t_5) = [0.0, -1864.3, +56.3, -1771.5, +59.6, -1697.1]\,\text{K/m}$ (severe odd-even ringing).
  - *With 4-step Rannacher:* `relL2_dT = 1.393e-4` (post-$t=0$ fix), boundary derivative $\partial_n T(L, t_0\dots t_5) = [0.0, -918.1, -884.1, -857.9, -838.0, -821.2]\,\text{K/m}$ (monotonically smooth).
- **2D Robin-Robin & Dirichlet-over-Robin Corners (`MMS-2D-RR`, `81×81×81`):** Verified $e_{L_2,\Delta T} < 5\times 10^{-4}$ with time-varying Dirichlet, Robin, and $q''' \ne 0$.
- **2D Time-Varying Mixed-BC + Source Temporal Convergence (`MMS-2D-Temporal`, `nx=ny=201`):**
  - `nt = 11`: $2.194\times 10^{-3}$
  - `nt = 21`: $5.631\times 10^{-4}$ $\implies p_t = \mathbf{1.9621}$
  - `nt = 41`: $1.388\times 10^{-4}$ $\implies p_t = \mathbf{2.0200}$

---

## 2. Audit B — Independent Energy Balance Reconstruction

Cross-checked `audit_energy_conservation` against independent `scipy.integrate.simpson` calls across every canonical case and new non-symmetric / volumetric-source tests:

| Case / Test | Window & Grid | $\Delta U$ / $Q_{\text{gen}}$ Signature | $\max_t \varepsilon_E(t)$ | Physical / Quadrature Finding |
|---|---|---|---|---|
| **`Case-0`** (1D CN) | $t \in [0, 1]$, `201×201` | $\Delta U_{\text{scipy}} = -0.624336$, $Q_{\text{scipy}} = -0.624380$ | **`7.064e-05`** | Exact agreement between `scipy.integrate.simpson` and `audit_energy_conservation`. |
| **`Case-1A`** (1D Robin, Exact) | $t \in [0, 1000\,\text{s}]$, `201×1001` | $\Delta U = -2.562\times 10^7\,\text{J}$ (`-35.5%` $E_{\text{scale}}$) | **`1.370e-04`** (final `4.072e-06`) | $T(L, t) \approx 400 - c\sqrt{t}$ boundary-layer slope causes $O(\Delta t^{1.5})$ near $t=0$ under uniform Simpson (`0.819%` on `201×201` FDM under Robin flux, `8.59%` if using flat-IC FD derivative at $t=0$). |
| **`Case-1B`** (1D Adiabatic Cosine) | $t \in [0, 2000\,\text{s}]$, `201×101` | $\Delta U \equiv 0$ (antisymmetric) | **`4.766e-13`** | Confirmed Claude Pro note: single-mode $\cos(\pi x/L)$ cancels by symmetry. |
| **`Adiabatic-Asym`** (Non-symmetric) | $t \in [0, 2000\,\text{s}]$, `201×101` | Asymmetric $\cos(\pi x/L) + \cos(2\pi x/L)$ | **`6.442e-07`** | Non-symmetric adiabatic conservation verified ($\max|\Delta U|/E_{\text{scale}} = 6.28\times 10^{-13}$). |
| **`Case-1C`** (1D Step-Dirichlet) | `[0, 600s]` vs `[1.0s, 600s]`, `201×1201` | $t^{-1/2}$ singular flux at $t=0$ | Full: **`0.2701`**; Post $1\,\text{s}$: **`0.0072`** (final `0.0001`) | Confirms Step-BC Exclusion Note (`MR-14`): $t=0$ flux singularity dominates full-interval uniform quadrature. |
| **`Case-2A`** (2D Dirichlet Exact) | $t \in [0, 1000\,\text{s}]$, `101×101×101` | $\Delta U = -1.592\times 10^7\,\text{J}$ (`-36.75%` $E_{\text{scale}}$) | **`1.869e-07`** | Non-vacuous $N_t=101$ Simpson sanity gate passes `< 1e-4` (FDM: `3.641e-04`). |
| **`MMS-1D` & `MMS-2D`** ($q''' \ne 0$) | `Nt=101`, non-zero $Q_{\text{gen}}$ | $Q_{\text{gen}} = -351.7\,\text{kJ}$ (1D), $+482.8\,\text{kJ}$ (2D) | **`4.245e-10`** (1D), **`7.698e-07`** (2D) | Both `Q_gen` paths and `compute_boundary_flux_mismatch` (`<= 2.57e-12 W/m^2`) verified `< 1e-4` on `Nt=101`. |
| **`Case-2B`** (2D Mixed + Step Left) | Refinement: `51×51×101` $\to$ `151×151×301` | Step-Dirichlet left edge ($300 \to 350\,\text{K}$) | Full: `0.2567` $\to$ `0.2170`; Post ($t \ge 20\,\text{s}$): **`0.0213`** $\to$ **`0.0059`** $\to$ **`0.0027`** | Post-step imbalance converges monotonically ($O(\Delta x^2)$) below `1.5%` target (`0.59%` at `101×101×201`). |
