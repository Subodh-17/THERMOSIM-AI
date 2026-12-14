# TASK 003 — Repository, Environment and Reference Solver Report

**Project:** THERMOSIM AI (WCE Hackathon 2027 — Problem Statement 3)  
**Workspace:** `F:\wce 2027 thermosim AI\`  
**Date:** 2026-12-14  
**Status:** Complete (Stopped prior to PINN or frontend implementation)

---

## 1. Stage A — Repository & Environment Summary

- **Git Repository:** Initialized clean `.git` repository with `.gitignore` protecting `.venv/`, `runs/`, `outputs/`, `node_modules/`, and binary artifacts; [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) (`69,179` bytes) verified untouched.
- **Project-Local Python 3.11 `.venv`:** Created from global Python `3.11.0` (`--system-site-packages`), preserving global Python 3.11 and Miniconda Python 3.14 untouched. Editable `thermosim` package installed via `pip install --no-build-isolation --no-deps -e .`.
- **Verified Stack:** `numpy 2.4.6`, `scipy 1.17.1`, `torch 2.14.0+cu130` (`CUDA 13.0` on `NVIDIA GeForce RTX 5070 Laptop GPU`), `matplotlib 3.11.1`, `pydantic 2.13.5`, `pytest 9.0.2`, `psutil 7.2.2`. Manifests saved in [pyproject.toml](file:///F:/wce%202027%20thermosim%20AI/pyproject.toml) and [requirements.lock.txt](file:///F:/wce%202027%20thermosim%20AI/requirements.lock.txt).
- **Full Verification Details:** [ENVIRONMENT_VERIFICATION_REPORT.md](file:///F:/wce%202027%20thermosim%20AI/reports/ENVIRONMENT_VERIFICATION_REPORT.md)

---

## 2. Stage B — Reference Solver & Validation Implementation

### Implemented Modules
- [problem.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/physics/problem.py): `MaterialProperties`, `BoundaryCondition`, `ScalingInfo`, `ProblemSpec` (Pydantic validation, deterministic scaling, Section 3.5 `case_manifest()`).
- [cases.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/physics/cases.py): All 6 canonical benchmark cases (`Case-0`, `Case-1A`, `Case-1B`, `Case-1C`, `Case-2A`, `Case-2B`).
- [conservation.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/physics/conservation.py): Odd-grid composite Simpson 1/3 First-Law energy auditor (`audit_energy_conservation`) with active-flux normalization.
- [metrics.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/physics/metrics.py): MAE, RMSE, $e_{L_2,\text{abs}}$, $e_{L_2,\Delta T}$, $L_\infty$, and spatiotemporal error profiles.
- [analytical.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/reference/analytical.py): Closed-form analytical solvers (`Case-0`, `Case-1A` via `brentq` eigenvalues $\lambda_m \tan\lambda_m = \text{Bi}$, `Case-1B`, `Case-1C` for $t \ge 0.5\,\text{s}$, `Case-2A`).
- [crank_nicolson.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/reference/crank_nicolson.py): `float64` 1D (`solve_banded`) and 2D sparse (`splu`) Crank-Nicolson solvers with 2nd-order ghost-node time averaging, 2D corner precedence, and 4-step Backward Euler Rannacher smoothing for discontinuous IC/BCs.

### Verification Results (`pytest`: `16 passed in 10.28s`)
- **Analytical Parity:** `Case-0` (`8.28e-6`), `Case-1A` (`1.42e-4`), `Case-1B` (`3.41e-6`), `Case-2A` (`4.60e-5`), `Case-1C` ($t \ge 0.5\,\text{s}$, `6.37e-4`), and `Case-2B` fine-grid comparison (`1.03e-3`).
- **Convergence Orders:** 1D MMS spatial (`2.0159`, `2.0101`) & temporal (`2.0114`, `2.0279`); 2D MMS spatial (`1.9928`, `1.9976`) & `Case-2A` temporal (`1.9524`, `2.0434`). Full data in [CONVERGENCE_REPORT.md](file:///F:/wce%202027%20thermosim%20AI/reports/CONVERGENCE_REPORT.md).
- **Energy Conservation:** `Case-2A` exact quadrature (`1.87e-7`), `Case-1B` FDM (`4.77e-13`), `Case-1A` FDM (`8.19e-3`), `Case-2A` FDM (`3.64e-4`), `Case-2B` post-step FDM (`5.90e-3`). Full data in [ENERGY_CONSERVATION_REPORT.md](file:///F:/wce%202027%20thermosim%20AI/reports/ENERGY_CONSERVATION_REPORT.md).

---

## 3. Specification Refinement Note Recorded During Implementation

During execution of `test_fdm_energy_conservation_across_cases` and `test_1d_spatial_and_temporal_order_2`, empirical runs revealed that `Case-1A` ($T_0 = 400\,\text{K}$ uniform initial condition with active right Robin cooling $\text{Bi}=2.0$) exhibits an initial boundary-flux jump ($\partial_x T(L, 0^-) = 0$ vs $\partial_x T(L, 0^+) = -1000\,\text{K/m}$), causing boundary-derivative oscillation in unsmoothed Crank-Nicolson. Setting `is_step_discontinuous=True` on `Case-1A` activated 4 Backward Euler Rannacher half-steps (reducing `Case-1A` $L_2$ error to `0.0142%` and energy imbalance to `0.819%` under Robin BC flux), while 1D temporal $O(\Delta t^2)$ convergence was cleanly verified on the smooth `MMS-1D` problem (`ADR-013`).

---

## 4. Next Gate

Stop here per Task 003 protocol. **PINN implementation (`TASK 004`) requires separate project-owner approval.**
