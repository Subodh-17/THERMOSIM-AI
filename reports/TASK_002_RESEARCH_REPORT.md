# TASK 002 — Scientific Research & Mathematical Specification Report

**Project:** THERMOSIM AI (WCE Hackathon 2027 — Problem Statement 3)  
**Workspace:** `F:\wce 2027 thermosim AI\`  
**Date:** 2026-12-14  
**Authority:** [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf)  
**Status:** Specification & Independent Reviews Complete (Stopped prior to environment setup, package installation, or code implementation)

---

## 1. Epistemic Classification Summary

| Category | Key Items Established in TASK 002 |
|---|---|
| **[Verified Fact]** | All 5 PDF §3.6 URLs probed; DeepXDE (`200 OK`), PDEBench GitHub (`200 OK`), PDEBench DaRUS (`200 OK`), ASME (`403` automated block, metadata verified via indexing). `PDEBench/sim_diff_react.py` solves coupled nonlinear FitzHugh-Nagumo equations ($u - u^3 - k - v$, $u - v$), not Fourier heat conduction. `C:\nvm4w\nodejs\claude.cmd` (`2.1.346`, Pro plan) is installed and authenticated (distinct from the broken `%APPDATA%\npm\claude.ps1` shim noted in Task 001). |
| **[Research Finding]** | DeepXDE `heat.html` defines exact benchmark parameters ($\alpha = 0.4, L = 1, u(x,0)=\sin(\pi x)$, Dirichlet $0$). Classical Steel Robin slab ($\text{Bi} = 2.0$, `Case-1A`) solves the low-Biot Robin insensitivity blind spot identified by Claude Pro. |
| **[Engineering Proposal]** | Rev 2 Minimum Viable Architecture (MVA) specifications: dimensionless `tanh` MLP baseline, Sobol collocation, Adam + optional `float64` L-BFGS, post-hoc Simpson First-Law conservation audit ($\varepsilon_E$), analytical + 1D/2D Crank-Nicolson `splu` reference solvers with MMS verification, and 3-mode subprocess-isolated parallel benchmarks (`seq_cpu`, `thread_cpu`/`mp_cpu`, `cuda_gpu`). |
| **[Unresolved Decision]** | Project owner sign-off required on: (1) MVA scope prioritization (`ADR-007` — Python CLI + `matplotlib` visuals first, React/FastAPI web UI as Phase 5 GOOD-TO-HAVE), and (2) whether any optional extensions (Modified MLP, RFF, XPINN Tier 4) are kept in reserve only if baseline `tanh` MLP misses accuracy targets. |

---

## 2. Organizer Reference Verification (`research/REFERENCES_REVIEW.md`)

Full details are documented in [REFERENCES_REVIEW.md](file:///F:/wce%202027%20thermosim%20AI/research/REFERENCES_REVIEW.md):
1. **ASME Paper:** *Physics-Informed Neural Networks for Heat Transfer Problems* — S. Cai, Z. Wang, S. Wang, P. Perdikaris, G. E. Karniadakis (*ASME J. Heat Transfer*, 143(6), `060801`, 2021, DOI `10.1115/1.4050542`). Motivates mesh-free thermal PINNs and convective BC handling; publisher URL returned `403` to automated HTTP checks.
2. **DeepXDE Heat Equation Example (`200 OK`):** Adopted directly as `Case-0` smoke/parity benchmark.
3. **DeepXDE Documentation (`200 OK`):** Documents RAR, gPINN, hard constraints, RFF, and parallel demos used as design patterns; DeepXDE itself remains benchmark-only (`ADR-001`).
4. **PDEBench GitHub (`200 OK`) & Dataset DaRUS (`200 OK`):** Direct inspection of `sim_diff_react.py` verified coupled FitzHugh-Nagumo reaction-diffusion without thermal properties or thermal BCs; **excluded** from pure heat-conduction validation (`ADR-012`).

---

## 3. Mathematical Specification & First Experiment Selection

Full formulations are in [MATHEMATICAL_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/MATHEMATICAL_SPECIFICATION.md):
- **Governing PDEs:** General 3D isotropic transient conduction $\rho c_p \partial_t T = \nabla\cdot(k\nabla T) + q'''$, specialized to constant-property 1D and 2D forms ($\partial_t T = \alpha \nabla^2 T + q'''/(\rho c_p)$, $\alpha = k/(\rho c_p)$), with explicit homogeneity, isotropy, constant-property, and adiabatic lateral/planar assumptions documented.
- **Boundary Sign Conventions:** Consistent outward unit normal $\mathbf{n}$ with Dirichlet ($T = T_b$), inward-flux Neumann ($k\nabla T\cdot\mathbf{n} = q''_{\text{in}}$), and Robin ($-k\nabla T\cdot\mathbf{n} = h(T - T_\infty)$), plus 2D corner precedence (Dirichlet overrides Robin/Neumann).
- **Non-Dimensionalization:** Deterministic $L_{\text{ref}}, T_{\text{ref}}, \Delta T_{\text{ref}}$ (with $1.0\,\text{K}$ positive floor), dimensionless temperature $\theta$, Fourier number $\text{Fo}_{\max}$, and Biot number $\text{Bi}$.
- **Starting Configurations:** Selected **1D rod first (`Case-0`, `Case-1A`, `Case-1B`, `Case-1C`)** followed by **2D rectangular plate (`Case-2A`, `Case-2B`)**:
  - Notably, **remediated `Case-1A`** uses Carbon Steel ($L = 0.2\,\text{m}$, $t_{\max} = 1000\,\text{s}$, $T_0 = 400\,\text{K}$, left insulated, right Robin $h = 500\,\text{W}/(\text{m}^2\cdot\text{K}), T_\infty = 300\,\text{K}$, $\text{Bi} = 2.0$), eliminating both the low-Biot Robin insensitivity blind spot and the step-Dirichlet $t^{-1/2}$ singular flux at $t=0$.
- **Energy Conservation Audit:** Distinguishes pointwise $\mathcal{R}_{\text{pde}}$ from post-hoc Simpson 1/3 First-Law integral balance $\varepsilon_E(t)$ with active-flux normalization (avoiding floor masking) and non-vacuous quadrature sanity checks on `Case-1A` and `Case-2A` ($\varepsilon_E < 10^{-4}$).

---

## 4. Reference Solver, PINN & Parallel Specifications

- **Reference Solvers ([REFERENCE_SOLVER_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/REFERENCE_SOLVER_SPECIFICATION.md)):**
  - Closed-form exact solutions for `Case-0`, `Case-1A` (eigenvalue $\lambda_m \tan\lambda_m = \text{Bi}$), `Case-1B`, `Case-1C` ($t \ge 0.5\,\text{s}$), and `Case-2A`.
  - `float64` 1D Crank-Nicolson (`solve_banded`) and 2D sparse Crank-Nicolson (`splu`) with second-order ghost-node time averaging, 2D corner stencils, 4-step Rannacher smoothing for discontinuous step data only, and mandatory smooth MMS mixed-BC + source ($q''' \ne 0$) + $O(\Delta x^2 + \Delta t^2)$ convergence gates ($p \in [1.90, 2.10]$) before benchmarking PINNs.
  - Evaluation metrics: MAE, RMSE, $e_{L_2,\text{abs}}$, baseline-subtracted $e_{L_2,\Delta T}$ ($\epsilon = 10^{-12}$), $e_{L_\infty}$, and spatiotemporal error slices.
- **PINN Training ([PINN_TRAINING_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/PINN_TRAINING_SPECIFICATION.md)):**
  - MVA baseline: dimensionless `tanh` MLP (`4x64` 1D, `4x128` 2D), Sobol sampling, fixed dimensionless weights ($w_{\text{pde}}=1, w_{\text{ic}}=5, w_{\text{bc}}=5$), high-$\text{Bi}$ Robin normalization inside square, Adam cosine decay + optional `float64` L-BFGS, TF32 disabled + runtime-asserted, and CPU-seeded `state_dict` sharing across devices.
- **Parallel Computing & Benchmarks ([PARALLEL_BENCHMARK_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/PARALLEL_BENCHMARK_SPECIFICATION.md)):**
  - Explicitly covers **Objective A** (parallel spatiotemporal grid inference) and **Objective B** (parallel model training) in isolated subprocesses comparing `seq_cpu` (`threads=1, interop=1`) vs `thread_cpu` ($P \in \{8, 24\}$ separating P-core and hybrid CPU scaling) / shared-memory `mp_cpu` vs `cuda_gpu` (`RTX 5070 Laptop GPU`) + optional `mp_cpu_subdomain` Schwarz benchmark.
  - Mandates `torch.cuda.synchronize()`, `torch.cuda.reset_peak_memory_stats()`, 50 ms resource polling, cold-start vs warm steady-state split, dimensionless `float32` inference parity ($\max|\theta_{\text{cpu}} - \theta_{\text{gpu}}| \le 10^{-5}$), and multi-seed training parity ($|\Delta \bar{e}_{L_2,\Delta T}| \le 0.5\%$).

---

## 5. Independent Reviews & Remediation Summary

Both independent review tracks completed cleanly in read-only mode without modifying original files:

1. **EGM Goldfish Reviews ([EGM_MATHEMATICAL_REVIEW.md](file:///F:/wce%202027%20thermosim%20AI/reports/EGM_MATHEMATICAL_REVIEW.md)):**
   - Selected 4 relevant Goldfish personas (`egm-zoom-out`, `egm-design`, `egm-implementation-readiness`, `egm-comprehension`); excluded `egm-codebase-details` & `egm-bootstrap-orchestrator` as premature.
   - Surfaced scope bloat (conflation of optional React/FastAPI UI and speculative PINN/ADI features into MUST-HAVE), symbol collisions ($\theta$, $T$, $\mathcal{R}_{\text{pde}}$), undefined scaling constants, missing `.detach()` on causal weights, impossible `float32` Kelvin ULP parity (`< 10^-5 K` at `400 K`), vacuous `Case-1B` quadrature sanity check, and 2D corner/CFL pitfalls.
2. **Claude Pro Audit ([CLAUDE_MATHEMATICAL_REVIEW.md](file:///F:/wce%202027%20thermosim%20AI/reports/CLAUDE_MATHEMATICAL_REVIEW.md)):**
   - Executed via `C:\nvm4w\nodejs\claude.cmd` (`2.1.346`, Pro plan).
   - Verified governing PDE, Fourier/Robin/Neumann signs, Copper/Steel numbers, and exact analytical forms for `Case-0`, `Case-1B`, `Case-2A`.
   - Caught **3 critical blockers**: (a) ~7.3% flux quadrature error (~4% $\varepsilon_E$) on step-Dirichlet $t^{-1/2}$ singularities; (b) **low-Biot Robin blind spot** on Copper ($\text{Bi}=0.0623$, ~0.4% budget effect) unable to detect broken Robin BCs under a $2\%$ $L_2$ gate; and (c) impossible `float32` Kelvin ULP parity (`3.05e-5 K` spacing at `400 K`) — plus the factor-of-2 2D Crank-Nicolson oscillation bound error, `Case-1C` early-time Gibbs decay, hybrid P/E-core efficiency distortion, and `VALIDATION_PLAN.md` vs `MATHEMATICAL_SPECIFICATION.md` $\varepsilon_E$ inconsistency.
3. **Unified Rev 2 Remediation & Preserved Disagreements:**
   - All Blockers and Major findings from both EGM and Claude Pro were resolved in **Rev 2** of the four validation specs, `VALIDATION_PLAN.md`, `PS3_REQUIREMENTS_TRACEABILITY.md`, `MATHEMATICAL_RISK_REGISTER.md` (`MR-13`–`MR-17`), and `DECISIONS.md` (`ADR-007`–`ADR-012`), while preserving the strategic disagreement between `egm-zoom-out` (minimal Python CLI + `matplotlib` critical path) and full-stack web UI in `PS3_REQUIREMENTS_TRACEABILITY.md` and `EGM_MATHEMATICAL_REVIEW.md`.

---

## 6. Completion Gate Checklist (Section 13)

| Gate Criterion | Status | Evidence |
|---|---|---|
| 1. All mandatory PS3 requirements accounted for | **PASS** | [PS3_REQUIREMENTS_TRACEABILITY.md](file:///F:/wce%202027%20thermosim%20AI/docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md) |
| 2. Mathematical formulations documented | **PASS** | [MATHEMATICAL_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/MATHEMATICAL_SPECIFICATION.md) |
| 3. IC & BCs explicitly defined for first experiment | **PASS** | `Case-0`, `Case-1A` ($\text{Bi}=2.0$), `Case-1B`, `Case-1C` |
| 4. Reference-solver strategy justified | **PASS** | [REFERENCE_SOLVER_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/REFERENCE_SOLVER_SPECIFICATION.md) |
| 5. PINN losses formally specified | **PASS** | [PINN_TRAINING_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/PINN_TRAINING_SPECIFICATION.md) |
| 6. Energy conservation verification defined | **PASS** | [MATHEMATICAL_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/MATHEMATICAL_SPECIFICATION.md) §5 |
| 7. Parallel training & prediction benchmarking addressed | **PASS** | [PARALLEL_BENCHMARK_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/PARALLEL_BENCHMARK_SPECIFICATION.md) |
| 8. Independent EGM review documented | **PASS** | [EGM_MATHEMATICAL_REVIEW.md](file:///F:/wce%202027%20thermosim%20AI/reports/EGM_MATHEMATICAL_REVIEW.md) |
| 9. Claude review documented (or explicitly marked blocked) | **PASS** | [CLAUDE_MATHEMATICAL_REVIEW.md](file:///F:/wce%202027%20thermosim%20AI/reports/CLAUDE_MATHEMATICAL_REVIEW.md) |
| 10. Unresolved disagreements recorded | **PASS** | [EGM_MATHEMATICAL_REVIEW.md](file:///F:/wce%202027%20thermosim%20AI/reports/EGM_MATHEMATICAL_REVIEW.md) §3 & `TASK_002_RESEARCH_REPORT.md` §1 |

---

## 7. Next Action Required from Project Owner

Review and approve the Rev 2 specifications and Minimum Viable Architecture scope (`ADR-007`) before authorizing **TASK 003** (Git initialization, Python 3.11 `.venv` creation, and verified analytical/Crank-Nicolson reference solver implementation).
