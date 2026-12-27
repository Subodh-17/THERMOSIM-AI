# Reference Solver Parity & Convergence Report — THERMOSIM AI (Task 003)

**Date:** 2026-12-14  
**Test Runner:** `<repo>/.venv\Scripts\python.exe -m pytest` (`16 passed in 10.28s`)  
**Solver Precision:** `float64`

---

## 1. Analytical vs Crank-Nicolson Parity Results

| Case | Reference | Grid (`Nx` / `Nx×Ny`, `Nt`) | MAE $[\text{K}]$ | RMSE $[\text{K}]$ | Relative $L_2$ ($\Delta T$) | $L_\infty$ $[\text{K}]$ | Gate |
|---|---|---|---|---|---|---|---|
| `Case-0` | DeepXDE 1D exact | `201`, `201` | `1.721e-06` | `2.093e-06` | **`8.278e-06`** (`0.00083%`) | `4.381e-06` | PASS (`< 0.1%`) |
| `Case-1A` | 1D Steel Robin ($\text{Bi}=2.0$, fine start) | `201`, `201` | `2.144e-04` | `5.638e-04` | **`6.910e-06`** (`0.00069%`) | `2.015e-02` | PASS (`< 0.1%`) |
| `Case-1B` | 1D Adiabatic cosine exact | `201`, `201` | `1.572e-04` | `1.871e-04` | **`3.410e-06`** (`0.00034%`) | `3.324e-04` | PASS (`< 0.1%`) |
| `Case-2A` | 2D Steel rectangular Dirichlet exact | `101×101`, `201` | `8.069e-04` | `1.044e-03` | **`4.599e-05`** (`0.00460%`) | `2.594e-03` | PASS (`< 0.1%`) |
| `Case-1C` | 1D Copper step-Dirichlet ($t \ge 0.5\,\text{s}$, fine start) | `201`, `1201` | `2.141e-04` | `1.315e-03` | **`2.775e-05`** (`0.0028%`) | `1.925e-01` | PASS (`< 0.2%`) |
| `Case-2B` | 2D Mixed-BC Gaussian (`101×101×201` vs `201×201×401` fine) | `101×101`, `201` | `1.167e-03` | `2.848e-03` | **`1.113e-04`** (`0.011%`) | `1.209e-01` | PASS (`< 0.15%`) |

*Rows `Case-1A`, `Case-1C` and `Case-2B` were re-measured on 2026-12-28 with the finer start (ADR-039). Before it their largest errors were 0.565, 6.42 and 1.49 K. The other rows have no sudden start and did not change.*

*Robin BC Sensitivity Check (`MR-13`):* Disabling the Robin BC on `Case-1A` ($h=0$) produced a `> 25%` $e_{L_2,\Delta T}$ deviation, confirming `Case-1A` strongly detects Robin BC sign/magnitude errors.

---

## 2. MMS Mixed-BC + Source Verification & Refinement Orders ($O(\Delta x^2 + \Delta t^2)$)

### 2.1 1D Spatial & Temporal Convergence (`MMS-1D`: non-zero Neumann + Robin + $q''' \ne 0$)
- **Spatial Refinement (`nt = 401`):**
  - `nx = 51`: $e_{L_2,\Delta T} = 9.193 \times 10^{-5}$
  - `nx = 101`: $e_{L_2,\Delta T} = 2.273 \times 10^{-5}$ $\implies p_x = \mathbf{2.0159}$
  - `nx = 201`: $e_{L_2,\Delta T} = 5.643 \times 10^{-6}$ $\implies p_x = \mathbf{2.0101}$
- **Temporal Refinement (`nx = 2001`):**
  - `nt = 11`: $e_{L_2,\Delta T} = 2.679 \times 10^{-5}$
  - `nt = 21`: $e_{L_2,\Delta T} = 6.645 \times 10^{-6}$ $\implies p_t = \mathbf{2.0114}$
  - `nt = 41`: $e_{L_2,\Delta T} = 1.629 \times 10^{-6}$ $\implies p_t = \mathbf{2.0279}$

### 2.2 2D Spatial & Temporal Convergence (`MMS-2D` & `Case-2A`)
- **Spatial Refinement (`MMS-2D`: time-varying Dirichlet + Robin + dual-ghost Neumann corners + $q''' \ne 0$, `nt = 201`):**
  - `26×26`: $e_{L_2,\Delta T} = 4.684 \times 10^{-4}$
  - `51×51`: $e_{L_2,\Delta T} = 1.177 \times 10^{-4}$ $\implies p_x = \mathbf{1.9928}$
  - `101×101`: $e_{L_2,\Delta T} = 2.947 \times 10^{-5}$ $\implies p_x = \mathbf{1.9976}$
- **Temporal Refinement (`Case-2A`, `nx = ny = 201`):**
  - `nt = 11`: $e_{L_2,\Delta T} = 2.778 \times 10^{-3}$
  - `nt = 21`: $e_{L_2,\Delta T} = 7.178 \times 10^{-4}$ $\implies p_t = \mathbf{1.9524}$
  - `nt = 41`: $e_{L_2,\Delta T} = 1.741 \times 10^{-4}$ $\implies p_t = \mathbf{2.0434}$

All measured spatial and temporal convergence orders lie squarely inside `[1.90, 2.10]`, confirming full second-order accuracy of both 1D and 2D Crank-Nicolson solvers.
