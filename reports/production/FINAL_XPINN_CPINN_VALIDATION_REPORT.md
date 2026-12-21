# Final Release Gate — 1D Spatial XPINN/cPINN Validation Report (`REQ-3.3-GH-01`)

**Date:** 2026-12-21 (IST / UTC)
**Honest Requirement Status:** **`PARTIAL`** *(Additive Experimental Prototype Verified; NOT Promoted Into Cloud API/UI; Single-Domain Baseline Retained)*
**Source Module:** `src/thermosim/pinn/domain_decomp.py`
**Test Suite:** `tests/test_pinn/test_domain_decomposition_xpinn.py` (`3` unit/convergence tests, verified in full regression)
**Validation Script / Data:** `experiments/pinn/run_xpinn_validation.py` → `reports/production/xpinn_cpinn_case0_validation.json`

---

## 1. Mathematical Formulation (Distinct from Sample-Parallel Gloo DDP)

- **Domain Partition:** $\Omega = [0, L_x] \times [0, t_{\max}]$ split into $M \ge 2$ contiguous non-overlapping spatial subdomains $\Omega_m = [x_{m-1}, x_m]$ with local normalized coordinate $\xi_m = \frac{x - x_{m-1}}{x_m - x_{m-1}} \in [0, 1]$, width $\Delta\tilde{x}_m = (x_m - x_{m-1})/L_x$, and global dimensionless time $\tilde{t} = t/t_{\max} \in [0, 1]$.
- **Local Networks:** Independent `HeatPINN(dimension=1, ...)` parameters per subdomain.
- **Scaled PDE Residual:** $\partial_{\tilde{t}}\theta_m - \frac{\text{Fo}_{\max}}{\Delta\tilde{x}_m^2}\partial_{\xi_m}^2\theta_m = 0$.
- **Interface Conditions ($x_m$, $\xi_m = 1$ left vs. $\xi_{m+1} = 0$ right):**
  1. Temperature continuity (cPINN + XPINN): $\theta_m(1, \tilde{t}) - \theta_{m+1}(0, \tilde{t}) = 0$
  2. `k_ref`-normalized conductive heat-flux continuity (cPINN): $\frac{k_m / k_{\text{ref}}}{\Delta\tilde{x}_m}\partial_{\xi_m}\theta_m(1, \tilde{t}) - \frac{k_{m+1} / k_{\text{ref}}}{\Delta\tilde{x}_{m+1}}\partial_{\xi_{m+1}}\theta_{m+1}(0, \tilde{t}) = 0$ *(prevents physical $k^2$ scaling dominance in future multi-material slabs)*
  3. PDE residual continuity (XPINN): $R_m(1, \tilde{t}) - R_{m+1}(0, \tilde{t}) = 0$
- **Input Validation Hardening:** `predict_grid` strictly validates 1D non-empty `x_grid` in `[0, Lx]` and `t_grid` in `[0, t_max]` (`tolerance=1e-12`), preventing silent out-of-bounds zero-fill.
- **Optimization:** `enforce_tf32_off()`, deterministic Sobol sampling, `float64`, Adam (`lr=2e-3`, cosine decay) + `L-BFGS` (`strong_wolfe`).
- **Energy Conservation:** Post-hoc composite Simpson First-Law audit via existing `thermosim.physics.audit_energy_conservation` on the stitched prediction field.

---

## 2. Fair Multi-Seed RTX 5070 Comparison (`Case-0`, `101×101`, `float64`, 3 Seeds)

Protocol: `NVIDIA GeForce RTX 5070 Laptop GPU`, `torch 2.14.0+cu130`, `allow_tf32=False`, **explicit CUDA warmup**, **alternating execution order** across `seeds = [42, 43, 44]`, **matched budgets** (`1,024` interior, `128` IC, `128` BC per end), `800` Adam + `100` L-BFGS, **matched end-to-end inference timing** (NumPy grid → meshgrid → H2D → forward → D2H).

| Metric *(mean ± std, n=3)* | 2-Subdomain XPINN/cPINN (`4,482` params) | Matched Single-Domain `HeatPINN` (`4,897` params) | Comparison |
| :--- | :---: | :---: | :--- |
| `rel_l2_delta_t` | **`0.472% ± 0.051%`** (`0.416%–0.513%`) | **`0.220% ± 0.081%`** (`0.149%–0.309%`) | Single-domain **`2.15×` tighter** |
| `MAE` | `9.61e-4 ± 1.07e-4` | `4.27e-4 ± 1.59e-4` | Single-domain `2.25×` lower |
| `RMSE` | `1.20e-3 ± 1.28e-4` | `5.59e-4 ± 2.06e-4` | Single-domain `2.15×` lower |
| `L_inf` | `5.74e-3 ± 1.13e-3` | `2.87e-3 ± 7.83e-4` | Single-domain `2.00×` lower |
| Held-out PDE residual MSE | `3.57e-4 ± 2.46e-5` | `1.31e-4 ± 2.97e-5` | Both strongly converged (`<< 1e-2`) |
| Interface Temp Jump (RMSE / Max) | **`8.68e-4 ± 4.63e-4`** / `2.84e-3 ± 1.11e-3` | N/A | Continuous `< 1e-3` across $x=0.5$ |
| Interface Flux Jump (RMSE / Max) | **`6.94e-4 ± 1.54e-4`** / `2.74e-3 ± 1.36e-3` | N/A | Flux-continuous `< 1e-3` across $x=0.5$ |
| First-Law Energy Imbalance (`max`) | **`0.398% ± 0.195%`** (`0.229%–0.611%`) | `0.591% ± 0.590%` (`0.107%–1.248%`) | XPINN tighter on this 800-step budget |
| First-Law Energy Imbalance (`final`) | `0.221% ± 0.191%` | `0.045% ± 0.036%` | Single-domain tighter at $t_{\max}$ |
| **Training Time** (`cuda`, `float64`) | `28.97 ± 2.01 s` | `10.46 ± 0.10 s` | **`2.77×` slower** (coupled 2-net autograd) |
| **End-to-End Inference** (`101×101`) | `1.99 ± 0.66 ms` | `1.25 ± 0.02 ms` | **`1.60×` slower** (matched prep + dispatch) |

*(Note: Eliminating the earlier cold-start CUDA bias and inference-prep asymmetry reduced the measured training overhead from `2.97×` → `2.77×` and inference overhead from `3.26×` → `1.60×`.)*

---

## 3. Why `REQ-3.3-GH-01` Is Honestly Classified `PARTIAL` & Kept Experimental

1. **Sequential single-device optimization (not parallel subdomain training):** The PDF wording *"dividing the physical system into smaller subdomains and training multiple PINN models in parallel"* is only partially satisfied — subdomains own independent weights and local maps, but are optimized jointly inside a single sequential Python loop on one GPU.
2. **Domain & BC scope:** Only 1D homogeneous Dirichlet (`Case-0`) is implemented and validated. 2D subdomains, Robin/Neumann outer BCs, and piecewise-$k$ multi-material slabs with an independent composite reference solver are not yet implemented.
3. **No scientific or speed justification to replace canonical `HeatPINN`:** On smooth 1D `Case-0`, single-domain `HeatPINN` delivers `2.15×` lower relative $L_2$ error, `2.77×` faster training, and `1.60×` faster inference.
4. **Application integration decision:** **Retain as an additive experimental module (`src/thermosim/pinn/domain_decomp.py`).** Do **not** wire into the cloud API/UI until multi-material / 2D / true parallel-subdomain benefits justify production maintenance and UX complexity.
5. **Prior independent Claude Code math review (`2.1.346`, read-only):** **`PASS` as an additive prototype (`0 CRITICAL`, `0 HIGH`)**; all 5 disclosed review caveats (`single seed`, `CUDA warmup/order`, `inference prep asymmetry`, `BC point budget`, `k_ref` + `x_grid` bounds check) have now been remediated.
