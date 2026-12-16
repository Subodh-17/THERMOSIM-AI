# TASK 009 — Scientific Validation Audit Report

**Audit Date:** 2026-12-16  
**Audited Revision:** `97b2db5a78bf946031c79d0fd7e682f846c284e2` (`master`)  
**Environment:** Python `3.11.0`, `torch 2.14.0+cu130` (`CUDA: True`, `NVIDIA GeForce RTX 5070 Laptop GPU`), TF32 disabled (`allow_tf32=False`)

---

## 1. Governing Equations, Scaling & Discretization Correctness

1. **Transient Heat Conduction PDE & Dimensionless Formulation:**
   - Implemented in `src/thermosim/physics/problem.py` and `src/thermosim/pinn/losses.py`:
     $$\frac{\partial \theta}{\partial \tilde{t}} - \mathrm{Fo}_{\max} \nabla_{\tilde{\mathbf{x}}}^2 \theta - \tilde{q}''' = 0, \qquad \mathrm{Fo}_{\max} = \frac{\alpha t_{\max}}{L_{\text{ref}}^2}, \quad \alpha = \frac{k}{\rho c_p}$$
   - Autograd derivatives (`compute_spatial_grad_and_laplacian`) use `create_graph=True` for mixed time/second-order spatial derivatives; verified against closed-form exact Method of Manufactured Solutions (MMS) to **$< 10^{-12}$** in `tests/test_pinn/test_pinn_autograd_and_losses.py::test_compute_pinn_losses_mms_signs_and_mixed_bcs`.
   - Constant-temperature dimensionless scaling guards prevent divide-by-zero when $\Delta T_{\text{IC}} = 0$ (e.g., Robin cooling with uniform $T_0$ and $q''' = 0$ scales via $\Delta T_{\text{ref}}$ from BC/source bounds).
2. **Material Properties & Boundary Conditions:**
   - Validates $k, \rho, c_p > 0$ finite (`CARBON_STEEL`, `COPPER`, `DIMENSIONLESS_UNIT`), supports `dirichlet`, `neumann` (inward flux $q''_{\text{in}}$), and `robin` ($Bi = h L_{\text{ref}} / k$ normalized by $\max(1, Bi)$ in `losses.py:84-86`).
3. **Numerical Reference Solvers & Spatial/Temporal Convergence:**
   - **Closed-form analytical solutions** (`src/thermosim/reference/analytical.py`): `ANALYTICAL_CASE_IDS = ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A")`.
   - **Independent `float64` sparse Crank–Nicolson solvers** (`src/thermosim/reference/crank_nicolson.py`, Rannacher half-step startup smoothing for step discontinuities): verified second-order $O(\Delta x^2 + \Delta t^2)$ convergence in `tests/test_mms_and_convergence.py`, parity `< 0.1 K` against analytical benchmarks (`Case-0..2A`), and `L-4` independent `nt=401` vs `nt=1201` temporal convergence on `Case-2B` (`step 1` diff `0.3552 K < 0.50 K`; `t >= 50 s` diff `0.0150 K < 0.05 K`).
4. **First-Law Energy Conservation & Boundary Flux Auditor:**
   - Composite odd-grid Simpson `1/3` spatial + time quadrature (`src/thermosim/physics/conservation.py`) with 2nd-order one-sided FD fallback or exact autograd boundary normal derivatives `eval_boundary_normal_derivs`.
   - Refines across `nt_levels = (101, 201, 401)` (`audit_pinn_energy_convergence`) enforcing `max_imbalance` parity (`abs_change <= max(0.10 * val, 1e-3)` per ADR-020).
   - Dual reporting for step-discontinuous setups (`Case-2B`): full-interval informational imbalance is preserved transparently alongside the post-step gated metric ($t \ge 20\text{ s}$ for 2D, $t \ge 1\text{ s}$ for 1D); custom problems now inspect actual $t=0$ IC/BC mismatch (`_has_t0_dirichlet_ic_mismatch`, Package 8 `G-30`) so smooth custom Dirichlet runs audit over the full interval.

---

## 2. Canonical 6-Case Scientific Evidence (`experiments/pinn/outputs/`)

All 5 pretrained canonical checkpoints were **re-verified live on `97b2db5`** by `tests/test_pinn/test_pinn_scientific_validation.py` (`216 passed`) and `experiments/pinn/verify_case2b_c3_physics.py` (read-only execution on `Case-2B`), with canonical artifacts unmodified:

| Case | Physics / BCs | Model (`dtype`) | Checkpoint SHA-256 (prefix) | Rel $L_2(\Delta T)$ | RMSE | Max $\varepsilon_E$ (`nt=101`) | Gated $\varepsilon_E$ (`nt=401`) | $\Delta U$ vs Ref Max Rel | Held-Out PDE $L_2$ | Status |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---|
| **`Case-0`** | 1D Dimless ($\alpha=0.4$), $\sin(\pi x)$, Dirichlet $0$ | `HeatPINN` (`float64` L-BFGS) | `ad97c249596f` | `0.0468%` | `1.192e-4` | `0.0146%` | `0.0168%` | `0.0826%` | `1.307e-6` | **PASS** (Gate `<1%`) |
| **`Case-1A`** | 1D Steel, $400\text{ K}$, Left Neu $0$, Right Robin ($Bi=2.0$, $300\text{ K}$) | `HeatPINN` (`float32` Adam only) | `19023c61bb93` | `0.1998%` | `0.1631 K` | `0.6970%` | `0.7192%` | `5.923%` | `2.288e-4` | **PASS** (Gate `<2%` / `<1%`) |
| **`Case-1B`** | 1D Steel, $350+50\cos(\pi x/L)$, Adiabatic Neu $0$ | `HeatPINN` (`float64` L-BFGS) | `281d1f6f46f0` | `0.0294%` | `0.0161 K` | `0.00175%` | `0.00175%` | `null` ($\Delta U_{\text{ref}}\approx 0$) | `8.158e-6` | **PASS** (Gate `<2%` / `<0.5%`) |
| **`Case-1C`** | 1D Copper step Dirichlet ($400/300\text{ K}$, $T_0=300\text{ K}$) | **None (Reference-Only)** | `—` | `—` | `—` | `—` | `—` | `—` | `—` | **Reference-Only** (Honest, intentional) |
| **`Case-2A`** | 2D Steel ($0.4\times 0.3\text{ m}$), $\sin\sin$, Dirichlet $300\text{ K}$ | `HeatPINN` (`float64` L-BFGS) | `4f3faa2575fb` | `0.0852%` | `0.0194 K` | `0.0280%` | `0.0400%` | `0.1018%` | `3.066e-6` | **PASS** (Gate `<2%` / `<1%`) |
| **`Case-2B`** | 2D Steel Gaussian hotspot, Left Dir $350\text{ K}$, Right Robin $Bi=2$, T/B Neu $0$ | `StepLiftedHeatPINN` (`float64` L-BFGS) | `67861bf81e55` | `0.3052%` | `0.0781 K` | `0.3984%` *(post-step)* | `0.4188%` *(201²: `0.4185%`)* | `3.107%` *(CN801: `+0.113%`/`-0.217%`)* | `2.172e-4` | **PASS** (Gate `<3%` / `<1.5%`) |

---

## 3. Reproducibility, Provenance & Disclosed Scientific Limitations

1. **Numerical Reproducibility & Precision Safety:** `enforce_tf32_off()` disables TensorFloat-32 on Ampere/Ada/Blackwell GPUs (`allow_tf32=False`, `matmul_precision="highest"`), raising `RuntimeError` if violated. Canonical L-BFGS cases finalize in `float64`.
2. **Boundary-Step Singularities & Conservation Caveat (`Case-2B`, `Case-1A`, `Case-1C`):**
   - At $t \to 0^+$ under a discontinuous boundary step ($50\text{ K}$ jump on `Case-2B`), exact $\partial T/\partial x \sim t^{-1/2} \to \infty$ and $\Delta U \to 0$, producing a `44.82%` full-interval switched-denominator ratio near $t=0$ (fixed-scale energy imbalance over $E_{\text{scale}}$ is `1.160%`). Both full-interval and converged post-step ($t \ge 20\text{ s}$) values are exposed candidly in manifests and UI.
   - `Case-1C` remains **Reference-Only** (no pretrained PINN model) due to its two simultaneous $t=0$ boundary steps ($400\text{ K}$ left / $300\text{ K}$ right); UI & API prohibit misleading `"scientifically_validated"` badges for `Case-1C` and for any custom simulation.
   - `Case-1A` uses `lbfgs_mode='never'` (`l_inf = 8.47 K` near $t=0$ Robin corner transient; `boundary_flux_rmse` right `= 468.26 W/m^2`).
3. **Checkpoint Manifest Provenance (`G-23` / `L-1`):**
   - Newer checkpoints (`Case-1A`, `Case-2B`) record `init_weights_sha256` and `cudnn_allow_tf32` inside `manifest.json`; older retained `Case-0`, `Case-1B`, `Case-2A` manifests predate those fields (`G-23`, intentionally not back-filled without retraining).
   - Canonical `eval_manifest.json` records `checkpoint_sha256` while trusting local `metrics.json` without a separate `metrics_sha256` field (`L-1`, accepted low risk for immutable canonical outputs).
4. **On-Demand Backend Custom Runs:** Default custom PINN training caps (`max_train_adam_steps <= 2000`, `max_train_collocation_points <= 4096`) prioritize bounded interactive responsiveness over publication-grade convergence and are unconditionally labeled `unvalidated`.
