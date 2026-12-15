# TASK 005D — Independent Scientific Validation Report

**Date:** 2026-12-15  
**Base Commit:** `ce98ffbcadf2ffb91eb8095bd00d1014a994dcd0`  
**Verification Commands Executed Directly:**
- `.venv\Scripts\python.exe experiments\pinn\verify_case2b_c3_physics.py`
- Independent 6-case live `evaluate_pinn_against_reference` & Crank–Nicolson Rannacher regression run on CUDA (`RTX 5070 Laptop GPU`) + CPU (`float64`, `allow_tf32=False`)
- `.venv\Scripts\python.exe -m pytest -v` (`79 passed in 140.17s`)

---

## 1. Audited Core Mechanisms

- **Governing PDE & Scaling (`src/thermosim/physics/problem.py`, `losses.py`):** Non-dimensional $\partial_{\tilde{t}}\theta - \text{Fo}_{\max}\nabla_{\tilde{\mathbf{x}}}^2\theta - \tilde{q}''' = 0$ where $\theta = (T - T_{\text{ref}})/\Delta T_{\text{ref}}$ and $\text{Fo}_{\max} = \alpha t_{\max}/L_{\text{ref}}^2$, handling mixed Dirichlet, Neumann, and normalized high-Bi Robin BCs across 1D and 2D domains.
- **Model Factory & StepLifted Production (`src/thermosim/pinn/model.py`):** `load_pinn_checkpoint` uses `torch.load(..., map_location="cpu", weights_only=True)`, enforces explicit `model_type` compatibility (`HeatPINN` vs `StepLiftedHeatPINN`), caches exact step axes, and matches `cpu`/`cuda`/`float32`/`float64` parity (`tests/test_pinn/test_step_lifted_integration.py`).
- **Energy Conservation (`src/thermosim/physics/conservation.py`):** Composite Simpson quadrature across space and odd-step time grids comparing stored internal energy $\Delta U(t)$ against time-integrated boundary heat transfer $Q_{\text{bdry}}(t)$ and internal heat generation, enforcing dual-window reporting on step-discontinuous cases (`ADR-020`).

---

## 2. Independent 6-Case Canonical Regression Table

Evaluated live at `nx=101, nt=201` (1D PINNs), `nx=101, nt=101` (`Case-1C`), and `nx=101, ny=101, nt=101` (2D PINNs) on `cuda:0` (`RTX 5070 Laptop GPU`, TF32 off):

| Field / Metric | `Case-0` | `Case-1A` | `Case-1B` | `Case-1C` *(Ref-Only)* | `Case-2A` | `Case-2B` |
|---|---|---|---|---|---|---|
| **1. Reference Solution Type** | Closed-form analytical (`Case-0`) | Closed-form analytical (`Case-1A`) | Closed-form analytical (`Case-1B`) | Closed-form analytical (`Case-1C`) | Closed-form analytical (`Case-2A`) | 2D Sparse Crank–Nicolson (`splu`) |
| **2. Model Type / Provenance** | `mlp` (`HeatPINN`, `ad97c249596f`) | `mlp` (`HeatPINN`, `19023c61bb93`) | `mlp` (`HeatPINN`, `281d1f6f46f0`) | Reference-Only (`checkpoint_available=False`) | `mlp` (`HeatPINN`, `4f3faa2575fb`) | `step_lifted` (`StepLiftedHeatPINN`, `67861bf81e55`) |
| **3. Relative $L_2(\Delta T)$** | **`0.0476%`** (`4.755e-4`) | **`0.1662%`** (`1.662e-3`) | **`0.0294%`** (`2.936e-4`) | `0.4082%` (CN Rannacher vs Analytical) | **`0.0852%`** (`8.521e-4`) | **`0.3052%`** (`3.052e-3`) |
| **4. RMSE / MAE** | `1.199e-4` / `9.455e-5` (dimless) | `0.1355 K` / `0.0423 K` | `0.0161 K` / `0.0115 K` | `0.1937 K` / `0.0218 K` | `0.0194 K` / `0.0132 K` | `0.0781 K` / `0.0502 K` |
| **5. Max Abs Error ($L_\infty$)** | `4.828e-4` | `8.4705 K` *(t=0 step edge)* | `0.0951 K` | `6.6096 K` *(step transient)* | `0.2343 K` | `2.0013 K` |
| **6. Initial-Condition Error ($L_\infty$)** | `1.947e-4` | `8.4705 K` *(step jump)* | `0.0951 K` | `0.0000 K` | `0.1656 K` | `0.9068 K` |
| **7. Held-out BC Residual / Error** | `4.472e-8` | `5.184e-5` | `2.477e-7` | `0.0 K` (`t > 0`; `100 K` only at $t=0$ step) | `1.829e-7` | `1.739e-5` |
| **8. Held-out PDE Residual** (`seed+10000`) | `1.307e-6` | `2.288e-4` | `8.158e-6` | N/A (FDM/Analytical) | `3.066e-6` | **`2.172e-4`** |
| **9. Energy Imbalance $\max \varepsilon_E$** | **`0.0168%`** | **`0.6970%`** | **`0.0018%`** | **`0.0310%`** (post-step CN) | **`0.0280%`** | **`0.3984%`** (`Nt=101`) / **`0.4188%`** (`Nt=401`) |
| **10. Stored Energy vs Reference** | `-0.62433` vs `-0.62434` (`0.0015%`) | `-25.5865 MJ` vs `-25.6187 MJ` (`0.126%`) | `-918.8 J` vs `1.49e-8 J` (**`null`** rel diff) | `49.307 MJ` vs `49.280 MJ` (`0.055%`) | `-15.9258 MJ` vs `-15.9243 MJ` (`0.0095%`) | `5.3076 MJ` vs `5.3192 MJ` (`0.216%` @ 1000s) |
| **11. Eval Runtime / Device** | `0.365 s` (`cuda:0`) | `0.180 s` (`cuda:0`) | `0.033 s` (`cuda:0`) | `0.009 s` (`cpu`) | `0.609 s` (`cuda:0`) | `0.937 s` (`cuda:0`) |
| **12. Acceptance Gates & Result** | `L2<=1%`, `epsE<=1%` -> **PASS** | `L2<=2%`, `epsE<=1%` -> **PASS** | `L2<=2%`, `epsE<=0.5%` -> **PASS** | Ref-Only validated -> **PASS** | `L2<=2%`, `epsE<=1%` -> **PASS** | `L2<=3%`, `epsE<=1.5%` -> **PASS** |

---

## 3. Deep Verification of Promoted Production `Case-2B` (`StepLiftedHeatPINN`)

Re-running `verify_case2b_c3_physics.py` independently confirmed every production baseline metric without modification:
- **Checkpoint SHA-256:** `67861bf81e55c8f69f6c2508d81eae6c2d40b36b0fe7b156ff33412c7a042cc5` (`init_weights_sha256: 7f4630f684c7...`, `final_model_dtype: torch.float64`)
- **Step-Lift Analytical Parameters:** `fo_max = 0.086541`, `delta_theta_step = 0.499891`, `step_axis = 0`, `step_coord_tilde = 0.0`, `dist_sign = 1.0`.
- **Quadrature Convergence (`ADR-020`):**
  - `101 x 101`: `Nt=101 -> 0.003984`, `Nt=201 -> 0.004175`, `Nt=401 -> 0.004188` (`rel_change = 0.002975`, `converged = True`).
  - `201 x 201`: `Nt=201 -> 0.004172`, `Nt=401 -> 0.004185` (`rel_change = 0.002977`, `converged = True`).
  - Informational full-interval `t >= 0` max imbalance: `0.4482` (excluded from gate due to exact $t^{-1/2}$ startup singularity quadrature artifact per ADR-020).
- **Independent Stored Energy vs Fine `Nt=801` Crank–Nicolson:** `+0.1133%` at `t = 10 s`, `-0.2167%` at `t = 1000 s`.
- **Gate Verdict:** **ALL 6 CANONICAL CASES PASS** (`0` failed gates).
