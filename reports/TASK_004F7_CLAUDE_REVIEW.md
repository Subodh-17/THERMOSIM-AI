# TASK 004F.7 — Independent Reviewer Reports (Claude Code Pro & Gemini Fresh-Context)

**Date:** 2026-12-15  
**Audited Candidate:** `C3_erfc_step_lifted` (`experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/`, `model.pt` SHA-256 prefix `ed7744d998c679db`)  
**Hardware Context Disclosed to Reviewers:** NVIDIA GeForce RTX 5070 Laptop GPU (`8150.6 MB` VRAM), Intel Core i9-14900HX (`24` physical / `32` logical cores), `31.64 GB` RAM, Windows 11, Python `3.11.0`, PyTorch `2.14.0+cu130` (`CUDA 13.0`), TF32 disabled.

---

## 1. External Independent Audit — Claude Code Pro (`task-1396`, Strict Read-Only)

**Assignment:** Strict read-only inspection (`Read`, `Glob`, `Grep` only; zero edits, zero executions) of `WCE_Hackathon_2027_PS3.pdf`, `remediate_case2b_candidates.py`, `C3_erfc_step_lifted/`, `comparison_summary.json`, `ROLLBACK_MANIFEST_TASK004F7.json`, `TASK_004F6_CASE2B_SCIENTIFIC_REMEDIATION.md`, `src/thermosim/physics/cases.py`, `src/thermosim/pinn/`, `src/thermosim/parallel/`, and `tests/test_pinn/test_pinn_scientific_validation.py`.

### Claude Pro Verdict
> **"Verdict: conditional no-go for promotion as-is. The C3 math is sound and it is the best Case-2B candidate. But it can't be promoted yet: nothing in `src/` or the tests can load it, and dropping it into `outputs/Case-2B/` would break the Case-2B parallel benchmark, which is a PS3 must-have."**

### Verified Checks (Claude Code Pro)
1. **Analytical `erfc` step-lifting mathematics:** Validated exact 2D heat PDE satisfaction ($\theta_t = \text{Fo}\,\theta_{xx}$, $y$-independent), clean $\tilde{t} = 0$ zero masking (`torch.where` avoiding `0/0` NaNs), `0.034 K` Gaussian corner residual cleanly absorbed, Neumann zero-flux preservation, Robin $x=L_x$ compensation, and exact $t>0$ left-wall autograd flux ($35,728\text{ W/m}$ vs analytical $35,949\text{ W/m}$, `-0.6%`).
2. **PS3 Integrity vs Analytical Cheating:** Confirmed no reference data is used in training; `0.5*erfc(...)` is standard half-space singularity subtraction while 2D Gaussian cooling, Robin cooling, and spatial-temporal interactions remain neural-PDE-learned under the identical batch (`16384/1024/512`, `w=1/5/5`) and smaller training budget (`5000` Adam + `300` L-BFGS). Must be disclosed transparently.
3. **Metric Audit:** Reproduced `relL2 = 0.00272` (`0.0027170`), `IC_Linf = 0.87 K` (`0.8664`), `dU(10s) = +3.13%` vs coarse CN201, `dU(1000s) = -0.25%`, `converged epsE = 0.00485` (`0.0048513`), `heldout PDE = 2.16e-4`, and analytically confirmed `2k*dT*sqrt(t/(pi*alpha))*Ly ~ 718.99 kJ/m` (`C3` `720.20 kJ/m` is within `~+0.17%` of analytic semi-infinite / `+0.315%` of fine CN801).

### Ranked Findings (Claude Code Pro)
| Severity | ID | Finding |
|---|---|---|
| **Critical** | `C-1` | **No loader can read `C3`:** `model.pt` keys are `residual_net.net.*`; every loader in `tests/`, `run_validation_suite.py`, `parallel/_cli.py`, `parallel/benchmark.py`, and `parallel/prediction.py` builds a plain `HeatPINN` strictly and crashes (and stripping prefix would silently drop the `erfc` lift -> ~50 K error). Promoting `C3` breaks `Case-2B` parallel benchmarks (PS3 must-have). |
| **Critical** | `C-2` | **Checkpoint does not self-describe:** `fo_max` and `delta_theta_step` are plain attributes, not buffers/manifest fields; `C3/manifest.json` lacks architecture class; `StepLiftedHeatPINN` exists only in `experiments/`, not `src/thermosim/pinn/`. |
| **High** | `H-1` | Hardcoded `delta_theta_step = 0.5` & left-wall geometry (`remediate_case2b_candidates.py:483`), blocking interactive UI (`GOOD-TO-HAVE`) or arbitrary step jumps unless derived from `ProblemSpec` and guarded cleanly. |
| **High** | `H-2` | `src/thermosim/parallel/training.py` still trains plain `HeatPINN`, creating architecture mismatch if `Case-2B` canonical switches to `C3` without parallel trainer support & benchmark re-run. |
| **Medium** | `M-1` | Fine CN (`717,942 J/m`) was run ad-hoc (not persisted as a file); `+0.315%` rounding vs `+0.316%`. *(Verified live in `task-1390`: `+0.3165%` exact `float64`.)* |
| **Medium** | `M-2` | `C3` fixed-scale full-interval imbalance (`1.16%`) & `Q_left_full` (`5.317 MJ`) are caused by `t=0` masked flux in uniform Simpson quadrature, not a physics defect (disclose openly). |
| **Medium** | `M-3` | `C3` directory currently uses `task004F6_metrics.json` instead of canonical `metrics.json` & `eval_manifest.json`. |
| **Low** | `L-1..L-4` | Minor `299.74 K` (`-0.26 K`) undershoot; theoretical early `t~=1e-6` `float32` cancellation; uniform `heldout` sampling sparsity at startup; `clamp` failure not persisted separately. |

---

## 2. Independent Fresh-Context Gemini Audit (`4b39a06e`, Read-Only Sandbox)

**Verdict:** **`DO NOT PROMOTE AS-IS (HOLD / CONDITIONAL PROMOTION ONLY)`** — Independently confirmed exact PDE/IC/BC/Robin derivations, verified `float32` CPU vs RTX 5070 CUDA parity (`max|diff| = 1.07e-6 <= 1e-5`), confirmed fine CN `201x201x801` (`717,942 J/m`, `C3` `+0.315%`), and independently flagged **3 Critical blockers** (`StepLiftedHeatPINN` missing from `src/thermosim/pinn/`, `PINNConfig`/`manifest`/`configs.json`/`parallel` incompatibility, and missing canonical `metrics.json` / `eval_manifest.json`) plus **2 High** (`dimension=1` silent slicing hazard if reused generically; stale `ADR-023` traceability text + parallel benchmark sync).

---

## 3. Joint Audit Conclusion
Both independent reviewers converged on the exact same verdict: **`C3` passes all mathematical and scientific accuracy/conservation criteria, but FAILS Task 004F.7 Gate #5/#7 for direct promotion as-is** due to unresolved Critical/High codebase-integration, loader/serialization, step-parameter derivation, and parallel-benchmark alignment blockers.
