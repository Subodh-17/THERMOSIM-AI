# Energy Conservation Verification Report — THERMOSIM AI (Task 003)

**Date:** 2026-12-14  
**Quadrature Rule:** Odd-grid Composite Simpson 1/3 (`audit_energy_conservation`)  
**Denominator Rule:** Active-flux normalization ($\max(|\Delta U|, |Q_{\text{bdry}}| + |Q_{\text{gen}}|)$ when active flux $> 0.01\,E_{\text{scale}}$; $E_{\text{scale}}$ floor for adiabatic/near-zero flux)

---

## 1. Non-Vacuous Quadrature Sanity Check (Exact Analytical Solutions)

| Case | Grid | Final $\Delta U$ $[\text{J}]$ | Final $Q_{\text{bdry,net}}$ $[\text{J}]$ | Max Imbalance $\varepsilon_E$ | Final $\varepsilon_E(t_{\max})$ | Gate |
|---|---|---|---|---|---|---|
| `Case-2A` Exact (2D Dirichlet) | `101×101`, `101` | `-1.592e+07` (`-36.75%` of $E_{\text{scale}}$) | `-1.592e+07` | **`1.869e-07`** | `1.869e-07` | PASS (`< 1e-4`) |
| `Case-1A` Exact (1D Robin) | `201`, `1001` | `-2.562e+07` (`-35.47%` of $E_{\text{scale}}$) | `-2.562e+07` | **`1.370e-04`** | `4.072e-06` | PASS (`< 1e-3` max, `< 1e-4` final) |

---

## 2. Crank-Nicolson Numerical Energy Balance Audits

| Case | Grid & Window | Max Imbalance $\varepsilon_E$ | Final $\varepsilon_E(t_{\max})$ | Notes & Tolerance |
|---|---|---|---|---|
| `Case-1B` (1D Adiabatic) | `201`, `101`, $t \in [0, 2000]\,\text{s}$ | **`4.766e-13`** | `4.766e-13` | $\max|\Delta U|/E_{\text{scale}} = 4.66\times 10^{-13}$ (machine precision; `< 1e-4`) |
| `Case-1A` (1D Steel Robin, Rannacher) | `201`, `201`, $t \in [0, 1000]\,\text{s}$ | **`8.190e-03`** (`0.819%`) | `2.657e-04` (`0.027%`) | Boundary flux via Robin BC; early $\sqrt{t}$ transient bounded under `<= 1.0%` |
| `Case-2A` (2D Dirichlet) | `101×101`, `101`, $t \in [0, 1000]\,\text{s}$ | **`3.641e-04`** (`0.036%`) | `3.641e-04` | Smooth boundary fluxes; PASS (`< 1e-3`) |
| `Case-2B` (2D Mixed-BC Gaussian) | `101×101`, `201`, $t \ge 20\,\text{s}$ | **`5.902e-03`** (`0.590%`) | `2.249e-03` (`0.225%`) | Post-step window avoids $t=0$ step-Dirichlet $t^{-1/2}$ singularity (`MR-14`); PASS (`<= 1.5%`) |
