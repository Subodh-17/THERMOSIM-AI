# TASK 004F.5 — Independent Scientific, Numerical & Performance Audit

**Project:** THERMOSIM AI (project specification
**Audited commit:** `ce98ffbcadf2ffb91eb8095bd00d1014a994dcd0` (`master`), working tree clean apart from the two `TASK_004F5_*` hand-off files
**Audit mode:** independent, adversarial, read-only. No source, spec, threshold, artifact or environment was changed. All diagnostics ran from a temporary directory outside the project with `PYTHONDONTWRITEBYTECODE=1`. Afterwards `find -newer` and `git status` showed no project file had changed.
**Auditor:** Claude (Opus 5.5), Claude Code desktop
**Date:** 2026-12-14

---

## 1. Executive verdict

**Overall verdict: FAIL — REMEDIATION REQUIRED (targeted, bounded).**
**Phase 5 readiness: NOT READY.** Phase 5 can start as soon as the blocking conditions in §11 are closed. None of them needs an architectural change.

This verdict is about Task 004F's claims. It does not say the engine is broken. The PINN engine, the reference solvers, the parallel prediction paths and the DDP training implementation are sound. I verified each one directly and reproduced several. The verdict is driven by four things:

1. **The Case-2B energy-conservation pass does not survive a converged evaluation (CRITICAL, F-01).** The persisted post-step imbalance of 1.232% (≤ 1.5% gate) depends on the coarse `Nt = 101` evaluation grid. Refining time to `Nt = 201` or `401`, and space to `201 × 201`, converges it to **1.666–1.687%, peaking at t ≈ 45 s**. That exceeds the project's own 1.5% gate. The excess comes from the model, not from quadrature: it is spatially and temporally converged, and it matches a PDE residual concentrated near the left wall for t < 100 s.
2. **The full-interval Case-2B metric (24.19% PINN, 27.20% / 26.04% CN) cannot be used to judge the model (HIGH, F-03).** It does not converge under refinement. Its maximum always lands on the first time node where the `0.01·E_scale` denominator switch activates. Its value depends on the evaluation grid: the same PINN scores 24.19% at `Nt = 101` and 13.44% at `Nt = 201`.
3. **The headline training-benchmark numbers do not hold up (HIGH, F-04, F-05).**
   - The sequential baseline varied 2.4× between trials (n = 2 warm).
   - DDP w4 shows more than 100% efficiency even against the fastest sequential trial.
   - The published "RTX 5070 is slower than one CPU core for 1D training (0.88×)" did not reproduce. I measured 17.6 ms/step live, against 109.5 ms/step recorded.
4. **None of the raw evidence is under version control (HIGH, F-02).** The checkpoints, `fields.npz`, `metrics.json`, benchmark CSV/JSON and charts are all gitignored. The audited commit cannot reproduce or even contain the evidence its reports cite, and on a clean checkout the canonical-gate tests skip silently.

**What is verified and sound:**
- **Reference solver:** I reproduced the Crank-Nicolson reference exactly (27.200% / 0.643% at `nt = 101`; 26.043% / 0.590% at `nt = 201`).
- **DDP:** the sample-weighted gradient is mathematically exact. I reproduced parameter parity with the sequential run independently (4.8e-7 to 8.9e-7 on Case-2B after 20 steps; 7.0e-5 to 8.1e-5 on Case-1A after 200 steps). So DDP does the same optimization work as the sequential run.
- **Prediction benchmarks:** parallel prediction parity holds (≤ 1.4e-6 in θ). The timings are stable (n = 5, CV < 6%).
- **CUDA timing:** every timed region is correctly bracketed by `torch.cuda.synchronize`.
- **TF32:** it is disabled and asserted.
- **Test suite:** 51 of 51 tests pass live (143.7 s).
- **Accuracy:** four of the five canonical cases are robustly accurate and conservative.

**PDF compliance:** every specification §3.3 MUST-HAVE is functionally implemented. The §3.4 "Performance Benchmarking" MUST-HAVE is met by the prediction benchmarks. As reported, it is only partially met for training (§8).

| Severity | Count | IDs |
|---|---:|---|
| CRITICAL | 1 | F-01 |
| HIGH | 4 | F-02, F-03, F-04, F-05 |
| MEDIUM | 7 | F-06 – F-12 |
| LOW | 8 | F-13 – F-20 |

---

## 2. Methodology

### 2.1 Sources read
- the project specification PDF (both pages, read directly)
- `PROJECT_CONTEXT.md`, `PROGRESS.md`, `DECISIONS.md` (ADR-001 to ADR-019)
- `docs/requirements/REQUIREMENTS_TRACEABILITY.md`
- The four `docs/validation/*_SPECIFICATION.md` files
- All five `reports/TASK_004F_*.md` reports, plus the two `TASK_004F5_*` hand-off files

### 2.2 Code inspected line by line
- `src/thermosim/physics/conservation.py`, `cases.py`
- `src/thermosim/reference/crank_nicolson.py`
- `src/thermosim/pinn/{model,losses,trainer,evaluate,config}.py`
- `src/thermosim/parallel/{training,prediction,benchmark,_cli,telemetry,results}.py`
- `experiments/pinn/run_validation_suite.py`
- The relevant tests

### 2.3 Raw artifacts inspected
- `experiments/benchmarks/outputs/{prediction_benchmarks.csv, training_benchmarks.csv, benchmark_results.json}`, including every individual warm and cold sample
- `experiments/pinn/outputs/*/{metrics,manifest,history}.json`, `fields.npz` and `comparison.png`
- `results_summary.json`

### 2.4 Independent reproductions
All of these were read-only scripts that import `thermosim` and write nothing to the repo.

| ID | What | Outcome |
|---|---|---|
| R-A1 | CN Case-2B energy audit at `(nx, nt)` = (101, 101), (101, 201), (101, 401), (101, 801), (201, 201), (201, 801), plus the sliced-reference variant | Reproduced the reported CN figures exactly; showed the metric does not converge |
| R-A2 | Pure-math test: `_cum_simpson_time` applied to a t^-1/2 rate | Relative error at node m is independent of Δt (self-similar) |
| R-A3 | PINN Case-2B audit at `Nt` = 101 / 201 / 401 and `nx = ny` = 101 / 201; post- and full-interval windows | Post-step converges to ≈ 1.69% (fails the 1.5% gate) |
| R-A4 | Stored energy ΔU(t): PINN against fine CN (201 × 201 × 801) | Within 2.4% at t = 10 s, ≤ 0.71% for t ≥ 100 s, 0.45% at 1000 s |
| R-A5 | PINN PDE-residual localisation on an unseen uniform 41 × 41 × 31 grid | Residual concentrated at t̃ < 0.025 and near x = 0 |
| R-A6 | `fields.npz`: SHA-256 check, error localisation, maximum-principle check | All SHA-256 values match; Case-2B undershoots to 291 K at t = 0 |
| R-A7 | Case-1A (canonical and L-BFGS ablation): location of the maximum imbalance | Always the first "active" node (t = 20 s) |
| R-B1 | Live `train_seq_cpu` with telemetry polling at 0.05 s against effectively off (3600 s), alternated | Telemetry adds 8–12% to the sequential baseline |
| R-B2 | Live `train_cuda_gpu`, warm, Case-1A and Case-2B | 17.6 ms/step (1D) and 23.9 ms/step (2D) |
| R-B3 | Same-session `train_seq_cpu`, `train_ddp_cpu` w4/w8 and `train_cuda_gpu`, with parameter parity against sequential | Parity reproduced; speedups below those reported |
| R-T | Full `pytest` run (`-p no:cacheprovider`, `--basetemp` outside the repo) | **51 passed in 143.72 s** |

Appendix A has the reproduction snippets.

### 2.5 Labelling
Every finding is labelled **Verified defect** (reproduced or directly evidenced), **Hypothesis** (plausible, not proven) or **Recommendation**.

### 2.6 Not done
- I did not re-train any canonical checkpoint, which would take about 7 minutes of GPU time per case plus about an hour for the full benchmark suite.
- I did not run `run_parallel_benchmarks.py`, because it writes into the project.
- My timing re-measurements are short and exploratory. They are evidence about reliability, not a replacement benchmark.

---

## 3. Case-by-case scientific assessment (Investigation E)

### 3.1 Common to all cases (verified)

**Architecture.** The network is a `tanh` MLP with Xavier-normal weights and zero biases: `[2, 64×4, 1]` for 1D and `[3, 128×4, 1]` for 2D. Inputs are dimensionless (x̃, [ỹ], t̃). This matches PINN spec §2.2.

**PDE residual.** `losses.compute_pinn_losses` computes the residual `r = ∂θ/∂t̃ − Fo_max ∇²θ − q̃'''`, with exact autograd second derivatives (`create_graph=True`). This matches Math spec §3. The weights are w_pde = 1, w_ic = 5, w_bc = 5, as specified.

**IC and BCs.** All conditions are soft constraints:
- IC: mean-squared error on θ(x̃, 0).
- Dirichlet: mean-squared error on θ.
- Neumann: `∇θ·n − q̃_in`.
- Robin: `(∇θ·n + Bi(θ − θ∞)) / max(1, Bi)`.

I checked the sign conventions against Math spec §2. The outward normals are correct, including in `_eval_boundary_normal_derivs`.

**Sampling.** Sobol collocation is generated once and kept fixed for the whole run (16,384 interior points in 2D, 4,096 in 1D). There is no resampling and no residual-based adaptive refinement (RAR). This choice matters for Case-2B (F-01, F-06).

**Optimizer.** Adam with cosine decay and gradient clipping at 5.0, optionally followed by L-BFGS in float64. Case-0, 1B, 2A and 2B use L-BFGS "always". Case-1A uses "never" (see F-12).

**Held-out residuals.** These are computed on a disjoint Sobol set (seed + 10,000) with the same counts.

**Provenance.**
- For all five cases, the `fields.npz` field `checkpoint_sha256` equals the SHA-256 of `model.pt` (verified).
- All eight §3.5 metadata keys are present.
- Only Case-1A's manifest contains `init_weights_sha256`. The other four were trained before the field existed.
- Every `--reeval-only` run rewrites `manifest.json` (`run_validation_suite.py:43-44`), so training-time provenance is mutable (F-02).

### 3.2 Per-case table (verified from persisted fields and live re-evaluation)

| Case | relL2 ΔT (all t) | relL2 ΔT (t > 0) | relL2 ΔT (t ≥ 0.1 t_max) | L∞ (location) | L∞ (t ≥ 0.1 t_max) | Train vs held-out PDE MSE | εE as persisted | εE at refined Nt | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Case-0 | 0.047% | 0.048% | 0.065% | 4.8e-4 | 4.8e-4 | 1.29e-6 / 1.31e-6 | 0.015% | not re-run (smooth) | **PASS** |
| Case-1A | 0.200% | 0.080% | 0.051% | 8.47 K (t = 0, x = L) | 0.155 K | 2.26e-4 / 2.29e-4 | 0.697% | 0.697% (Nt 201), 0.719% (Nt 401) | **PASS** (see F-12) |
| Case-1B | 0.029% | 0.029% | 0.026% | 0.095 K | 0.072 K | 8.16e-6 / 8.16e-6 | 0.0018% | not re-run (smooth) | **PASS** |
| Case-2A | 0.085% | 0.087% | 0.104% | 0.234 K (t = 1000 s, corner) | 0.234 K | 3.05e-6 / 3.07e-6 | 0.028% | not re-run (smooth) | **PASS** |
| Case-2B | 0.811% | 0.585% | 0.224% | **20.03 K** (t = 0, x = 0); 10.9 K at t = 10 s; 4.9 K at t = 20 s | 0.488 K | **3.35e-4 / 6.20e-2 (185× gap)** | 1.232% post (Nt 101) | **1.664% (Nt 201), 1.686% (Nt 401), 1.687% (201 × 201 × 401)** | **FAIL** on its own conservation gate (F-01); accurate for t ≳ 100 s |

### 3.3 Where a low relative L2 hides a physically important failure

**Case-2B** (verified; F-01, F-06). A relative L2 of 0.81% looks excellent, but it hides four problems:

1. **The startup layer is not learned.** On an unseen uniform grid, the PDE-residual MSE is:

   | Time window (dimensionless) | Region | PDE-residual MSE |
   |---|---|---|
   | t̃ = 0 | everywhere | 38.2 |
   | t̃ < 0.025 (t < 25 s) | everywhere | 19.1 |
   | 0.025 ≤ t̃ ≤ 0.1 | everywhere | 1.9e-2 |
   | 0.025 ≤ t̃ ≤ 0.1 | x̃ ≤ 0.05 | 2.4e-2 |
   | 0.025 ≤ t̃ ≤ 0.1 | x̃ > 0.05 | 2.7e-4 |
   | t̃ > 0.1 | everywhere | 1.5e-4 |

   The training-set PDE MSE (3.35e-4) is 185× smaller than the held-out MSE (0.062). A fixed Sobol set does not sample the singular corner adequately, so the training loss misrepresents physics compliance.
2. **The maximum principle is violated.** The PINN predicts T_min = 291.0 K at t = 0, 9 K below the smallest temperature anywhere in the data (300 K). 348 grid points fall below 299.5 K. This is a Gibbs-like undershoot at the step.
3. **Conservation leaks past the 20 s cut-off.** At converged quadrature the post-step imbalance is 1.50% at t = 50 s and 1.12% at t = 100 s, against a peak of 1.69% at 45 s (F-01).
4. **Stored energy is nevertheless correct.** ΔU(t) from the PINN agrees with a fine CN reference (201 × 201 × 801) within 2.35% at t = 10 s, 0.28% at 20 s, 1.88% at 50 s, 0.38% at 100 s, 0.71% at 500 s and 0.45% at 1000 s.

   So the error is a local flux/residual error in the first roughly 2.5–10% of the horizon. It is not a global energy error.

**Case-1A** (verified, minor). The 8.47 K L∞ sits on the t = 0 slice at the Robin face. There, the uniform initial condition is incompatible with the Robin condition (the flux jumps). By t = 10 s the error is 0.93 K. Excluding t = 0, the relative L2 is 0.08%. This is a definitional corner effect, not a model failure.

**Case-0, 1B and 2A.** Smooth data. Training and held-out residuals are equal, so there is no overfitting. Nothing is hidden.

---

## 4. Case-2B energy-conservation investigation (Investigation A)

### 4.1 Physics, sign conventions and implementation (verified correct)

**Physics.**
- Left wall: Dirichlet 350 K, imposed on an initial field of about 300 K near x = 0 (the Gaussian contributes about 0.03 K there).
- Right wall: Robin, h = 250, T∞ = 300 K, so Bi = 2 based on L_ref = 0.4 m.
- Top and bottom: insulated.
- The incompatible initial and boundary data create a flux singularity at the left wall, q(0, t) ∝ t^-1/2. For a semi-infinite wall the cumulative heat input over the face would be 2kΔT√(t/(πα))·L_y ≈ 1.0 MJ at 20 s.

**Signs.** `Q_bdry_net = ∫ k∇T·n dS` is heat into the domain, consistent with ΔU = Q_in. On the left face, T(0) > T_interior gives ∂T/∂x < 0, so dT/dn > 0 (inflow). The PINN face totals match this: left +5.61 MJ, right −0.457 MJ (Robin cooling), top and bottom about 2 kJ each (≈ 0). The Robin target `−h(T − T∞)` in `compute_boundary_flux_mismatch` is correct.

**CN solver.**
- Ghost-node Neumann and Robin elimination is second order. I checked the stencils in `_assemble_2d_operator` and `_eval_2d_forcing`.
- Corner precedence follows the spec: Dirichlet wins, and Neumann/Robin corners eliminate both ghosts.
- Rannacher start-up applies four backward-Euler half-steps over [0, 2Δt] and is correctly gated on `is_step_discontinuous`.
- The Dirichlet column holds the initial value in `T_hist[0]` and jumps to 350 K at the first half-step. Physically this is consistent.

**Quadrature.**
- Space uses composite Simpson. Time uses `_cum_simpson_time`: Simpson on even nodes and a quadratic complement on odd nodes.
- The CN audit takes boundary fluxes from second-order one-sided finite differences. The PINN audit uses autograd normal derivatives.

I found **no implementation bug** in the physics, the signs, the corners or the solver.

### 4.2 Reproduction of the reported numbers (R-A1, verified exactly)

| CN grid | Full-interval max εE | Node where max occurs | Final εE | Post-step max (t ≥ 20 s) | ΔU(1000 s) [J] | Q_bdry(1000 s) [J] |
|---|---|---|---|---|---|---|
| nx 101, nt 101 | **0.27200** | t = 20 s (index 2) | 0.0499 | **0.00643** | 5.3191e6 | 5.0535e6 |
| nx 101, nt 201 | **0.26043** | t = 10 s (index 2) | 0.0322 | **0.00590** | 5.3192e6 | 5.1479e6 |
| nx 101, nt 401 | 0.20191 | t = 7.5 s (index 3) | 0.0200 | 0.00790 | 5.3192e6 | 5.2126e6 |
| nx 101, nt 801 | 0.14928 | t = 6.25 s (index 5) | 0.0121 | 0.00836 | 5.3192e6 | 5.2547e6 |
| nx 201, nt 201 | 0.28092 | t = 10 s (index 2) | 0.0373 | 0.00034 | 5.3189e6 | 5.1208e6 |
| nx 201, nt 801 | 0.15831 | t = 6.25 s (index 5) | 0.0160 | 0.00202 | 5.3190e6 | 5.2339e6 |
| nt 201 sliced [::2] (the PINN reference) | 0.37558 | t = 20 s | 0.0693 | 0.00747 | 5.3192e6 | 4.9507e6 |

### 4.3 Diagnosis: numerical and metric-design, plus a smaller PINN model error; not physical

1. **The stored energy is converged; the time-integrated boundary heat is not.** ΔU(1000 s) agrees to four significant figures across every resolution (5.319e6 J). Q_bdry rises monotonically with refinement (5.05 → 5.15 → 5.21 → 5.25 MJ). The full-interval deficit therefore lives in the time integration of a singular boundary flux, not in the temperature field.

2. **The Simpson error on a t^-1/2 flux is self-similar (R-A2).**
   - For the rate 1/√t, with r(0) sampled as finite (it comes from the initial condition), `_cum_simpson_time` has relative error 0.696, 0.445, 0.366 and 0.315 at nodes m = 1, 2, 3, 4.
   - These values are identical for nt = 101, 201, 401, 801 and 1601.
   - Halving Δt therefore does not reduce the error at a fixed node index. It only moves that node earlier in time.
   - At a fixed physical time the error decays only as Δt^1/2 (6.29% → 4.45% → 3.15% → 2.23% → 1.57% at t = 1000 s). CN's final imbalance tracks the same rate: 4.99%, 3.22%, 2.00%, 1.21%.

3. **The maximum is set by the denominator switch, not by the physics.** `audit_energy_conservation` normalises by E_scale (43.3 MJ) until |Q| > 0.01·E_scale (433 kJ), then switches to max(|ΔU|, |Q|) (about 0.5–0.9 MJ). The first node after the switch therefore has a numerator dominated by the singular-start quadrature error and a denominator only just above 433 kJ, and the reported maximum always lands there:
   - nt = 101 and 201: index 2.
   - nt = 401 and 801: index 3 and 5, where earlier nodes are masked because the under-integrated Q has not yet crossed the threshold.

   I found the same mechanism in Case-1A (R-A7). Its maximum sits exactly at the first active node, t = 20 s, for both the canonical and the L-BFGS model.

4. **Why nt 101 → 201 moves 27.20% to 26.04%.** The maximum stays at node index 2, where the error ratio is scale-invariant, so it barely moves. The small drop comes from the fixed spatial grid regularising the singularity differently: the penetration depth √(α·2Δt) is 4.2Δx at nt = 101 and 2.9Δx at nt = 201. The metric is not converging. It changes only when the threshold node changes (20.2% at nt = 401, 14.9% at nt = 801), and at fixed nt it gets worse with finer nx (28.1% at 201 × 201).

5. **The PINN's full-interval figure is an artifact of the evaluation grid (R-A3).** The same checkpoint scores 0.2419 at Nt = 101, 0.1344 at Nt = 201 and 0.1567 at Nt = 401. The persisted 24.19% is a property of the grid, not of the model.

6. **The post-step window is converged for the PINN, and it fails (R-A3, F-01).**

   | PINN evaluation grid | Post-step max εE | Location | Final εE |
   |---|---|---|---|
   | 101 × 101 × 101 (persisted) | 1.232% | — | 0.167% |
   | 101 × 101 × 201 | 1.664% | — | — |
   | 101 × 101 × 401 | 1.686% | — | — |
   | 201 × 201 × 201 | 1.666% | t = 45 s | — |
   | 201 × 201 × 401 | 1.687% | t = 45 s | 0.205% |

   Spatial refinement changes the third significant figure only, and Nt 201 → 401 changes it by 0.02 pp. Coarse Δt = 10 s sampling missed the peak near t ≈ 45 s.

   Because the PINN's fluxes come from smooth autograd and the quadrature is converged, the 1.69% is the PINN's own inconsistency between ∫flux and ΔU. It matches the residual MSE of 2.4e-2 near the left wall for t̃ ∈ [0.025, 0.1] (§3.3).

7. **The CN post-step number is dominated by spatial error.** It falls from 0.64% (nx = 101) to 0.034% (nx = 201, nt = 201). The one-sided finite-difference flux on a 4 mm grid cannot resolve the boundary layer at t ≈ 20 s. The comparison "PINN 1.23% against CN 0.64%" therefore pits an autograd-flux PINN against a finite-difference-limited reference. Neither number is a converged physical quantity.

8. **Classification.**
   - Full-interval imbalance: numerical (singular-flux time quadrature on uniform Simpson, plus an under-resolved early boundary layer in space) combined with metric design (the switched denominator and the maximum over time). Not physical. No implementation bug.
   - Post-step imbalance: genuine PINN model error of about 1.7%, localised to t ≈ 25–100 s near x = 0.

### 4.4 Are the existing conservation metrics suitable for judging the model?

**No, not as currently defined for step-data cases.**
- The full-interval maximum is non-convergent and depends on the grid and the threshold.
- The post-step maximum at the protocol grid (Nt = 101) under-samples the peak.
- The test `metrics["full_interval_max_energy_imbalance"] > 0.15` (`test_parallel_training_and_benchmarks.py:169`) locks in an artifact. The same PINN would fail it at Nt = 201 (0.134).

**Recommended replacements:**
- Use ΔU(t) of the PINN against a converged reference as the primary, quadrature-independent conservation check (R-A4 shows this is informative).
- Make the gate a fixed-denominator metric, for example max_t |ΔU − Q| / E_scale, or a convergence-verified windowed metric.
- Require evidence that the metric converges under (Δx, Δt) refinement before it is used as a gate.

For smooth cases (0, 1A, 1B, 2A) the current metric is adequate. Case-1A's value is stable under Nt refinement.

---

## 5. Parallel-training correctness (Investigation B)

### 5.1 Check results

| Item | Code location | Status | Evidence |
|---|---|---|---|
| Process initialisation and shutdown | `training._ddp_cpu_worker:279-344` | ✅ Verified | `init_process_group("gloo", file://<tempdir>)` with a 60 s timeout; `destroy_process_group` in `finally`; the temp directory is removed after join |
| Gradient synchronisation | DDP reducer over `_DDPLossWrapper` | ✅ Verified | DDP averages; the per-rank weight `W·N_l/N_g` makes the average equal the exact global-batch gradient. The unit test (`test_uneven_batch_sample_weighted_gradient_equivalence`) holds at 1e-12 in float64 with uneven W = 3. Live parity: max\|Δparam\| = 4.8e-7 to 8.9e-7 (Case-2B, 20 steps) and 7.0e-5 to 8.1e-5 (Case-1A, 200 steps) |
| Second-order autograd under DDP | `compute_pinn_losses` inside `forward` | ✅ Verified | `autograd.grad` is taken with respect to inputs only, which DDP tolerates; parity holds |
| Gradient clipping | `training.py:311` | ✅ Verified | Applied after the all-reduce, so every rank clips the same global gradient, exactly as the sequential run does |
| Loss aggregation (logging) | `training.py:314-321` | ⚠️ LOW (F-17) | Rank 0 logs its own shard's loss, not the global loss; the final `final_losses` is correctly computed on the full batch |
| Uneven-batch weighting | `compute_sample_weighted_pinn_loss` | ✅ Verified | Per-category weights; zero-count categories are replaced by a constant 0, avoiding the 0·NaN case |
| World-size scaling | same | ✅ Verified | The factor `world_size` cancels DDP's 1/W averaging |
| Parameter equality across ranks | — | ⚠️ LOW (F-17) | Equal initialisation is enforced (SHA set must have one element) and DDP broadcasts at construction. Final parameters are returned only from rank 0; no cross-rank final-equality assertion |
| Optimizer consistency | per-rank Adam and cosine LR | ✅ Verified | Identical gradients give identical Adam states; L-BFGS is excluded from all benchmark modes |
| Random seeds | `set_seed` per rank before construction | ✅ Verified | Initialisation SHA identical across seq, ddp4, ddp8 and gpu (asserted in the suite and in my R-B3); the training loop has no other randomness |
| Empty shards | `_w()` returns 0 | ✅ / ⚠️ LOW | Correct per category. If a rank had every category empty (W > N, which no real config reaches), `backward()` would raise and the others would wait for the 60 s Gloo timeout, which then surfaces as an error |
| Worker exceptions and timeouts | `train_ddp_cpu:400-436` | ✅ Verified | Error-queue polling, exit-code checks, terminate then kill; 1800 s parent deadline. That deadline would make a full 8000-step Case-2B DDP run borderline (F-20) |
| CPU affinity | ranks pinned to `p_core_physical_ids[r]` | ✅ Verified | The parent process (telemetry, queue polling) is unpinned |
| GPU execution | `train_cuda_gpu` | ✅ Verified | Single device; synchronisation around the timed region; finiteness checked only every `log_interval`, so there is no per-step stall |
| Numerical parity against sequential | R-B3, `training_benchmarks.csv` | ✅ Verified | Recorded max\|Δθ\| against sequential: 0.0058–0.0060 (Case-1A, 2000 steps) and 0.0026–0.020 (Case-2B, 200 steps); float32 reduction-order noise amplified by optimization; accuracy difference across modes ≤ 0.04 pp relL2 for Case-1A |

### 5.2 Equivalent work, throughput and time-to-accuracy

Because each DDP step computes the exact full-batch gradient, DDP, the GPU run and the sequential run follow the same optimization trajectory up to floating-point noise. **A given step budget is therefore the same optimization work in every mode, and per-step throughput speedup equals the speedup to an identical model.**

However:
1. No benchmark measured time to a target accuracy.
2. The benchmarked step budgets do not reach the project's acceptance gates (F-09). Case-1A at 2000 steps has εE of 1.69–1.95%, above the 1.0% gate. Case-2B at 200 steps has relL2 of about 21%, above the 3% gate.

"Time-to-accuracy acceleration" is therefore inferred, not demonstrated.

---

## 6. Benchmark integrity (Investigation C)

### 6.1 Every headline number recomputed from the raw JSON samples

All of these are arithmetically correct for the denominator each one states.

| Claim | Formula | Recomputed |
|---|---|---|
| Pred 1A GPU compute 68.73× | 0.187669 / 0.002730 | 68.73 ✅ |
| Pred 1A GPU end-to-end 47.58× | 0.187669 / 0.003944 | 47.58 ✅ |
| Pred 2B GPU compute 96.88× | 2.588242 / 0.026716 | 96.88 ✅ |
| Pred 2B GPU end-to-end 86.84× | 2.588242 / 0.029806 | 86.84 ✅ |
| Train 2B GPU 56.38× | median seq warm [367.99, 175.93] = 271.96 / 4.8234 | 56.38 ✅ |
| Train 2B GPU 36.47× | **min** seq 175.93 / **median** GPU 4.8234 | 36.47 ✅ (mixed statistics) |
| Train 2B DDP8 9.53× / 6.17× | 271.96 / 28.535; 175.93 / 28.535 | 9.531 / 6.165 ✅ |
| Train 2B DDP4 6.48× / 4.19× | 271.96 / 41.963; 175.93 / 41.963 | 6.481 / 4.193 ✅ |
| Train 1A DDP4 3.23× / "1.95× vs cold" | 191.99 / 59.49; 115.82 / 59.49 | 3.227 / 1.947 ✅ (the second mixes a cold sequential trial with a warm DDP median; cold against cold is 115.82 / 46.22 = **2.506×**) |

### 6.2 Answers to the ten questions

1. **Which calculation is mathematically correct?** All of them. Each is correct for its stated denominator.

2. **Which comparison is scientifically defensible?** None of the Case-2B training ratios is defensible as a single number.
   - The sequential baseline has n = 2 warm trials that differ 2.09× (367.99 s against 175.93 s), plus a 424.57 s cold trial. Its coefficient of variation is 50%, against ≤ 0.6% for DDP and GPU.
   - "Median against median" (9.53×) follows the spec formula but averages one degraded and one normal trial.
   - "Min against median" (6.17×) mixes statistics and is labelled "true efficiency" without justification.
   - The only honest statement from this data is a range: Case-2B DDP w8 is 6.2–14.9× against the three sequential trials, and the lower end is more credible (F-04).
   - My same-session re-measurement (R-B3, short and thermally loaded) gave DDP w8 = 4.5×, DDP w4 = 3.1×, Case-1A DDP w4 = 2.3× and Case-1A DDP w8 = 2.1×. All are below the reported figures.

3. **Are warm and cold comparable?** No, not for training. Every trial (cold, warm1, warm2) runs back to back in one subprocess (`_cli._run_training_worker:173-185`). Training has no meaningful warm-up beyond the first step, so "cold" against "warm" mostly measures thermal drift.
   - Case-1A sequential: cold 115.8 s, warm 203.6 s and 180.4 s.
   - Case-1A DDP w4: cold 46.2 s, warm 52.1 s and 66.9 s.

   Both ran faster on their first trial: the laptop warms up and throttles over the session. For prediction, the cold/warm split is meaningful (CUDA kernel loading: cold 0.113 s against warm 0.027 s).

4. **Are the repeat counts sufficient?**
   - Prediction: yes (n = 5 warm; CV 0.5–6%).
   - Training: no. There are n = 2 warm trials against a spec of n = 3, and with n = 2 the median equals the mean. That is inadequate for a baseline whose CV is 50%.

5. **Are the sequential and parallel workloads identical?** Yes. Identical initialisation SHA (asserted), identical Sobol batch, identical Adam and cosine schedule, identical step count, L-BFGS excluded, verified parity. The one asymmetry is measurement overhead (question 6).

6. **Are worker start-up costs accounted for?**
   - DDP start-up is reported separately (6.9–20.5 s) and included in the end-to-end time.
   - Multiprocessing-pool start-up (3.7–4.1 s) is reported, and its cold end-to-end includes it.
   - **CUDA context creation is in neither timed interval.** It happens at `reset_peak_memory_stats`, before `t_e2e0` (F-15).
   - **Measurement asymmetry (verified, F-07).** Only the sequential baselines run their 50 ms telemetry thread in the same process, pinned to the same single logical CPU 0. That CPU is also the interrupt-heavy one on Windows. DDP ranks and multiprocessing workers carry no telemetry thread. Measured live (R-B1): the 0.05 s polling interval costs **+11.7% (Case-1A) and +8.7% (Case-2B)** on the sequential path. That alone inflates every CPU speedup by about 10%, and it explains prediction `mp_cpu_w4` = 103.1% (about 94% corrected) and DDP w4 = 104.8% against the fastest sequential trial (about 96% corrected).

7. **Do the labels distinguish compute time from end-to-end time?** Yes in the CSV (`compute_*`, `e2e_*`, `startup_elapsed_s`). The reports mostly quote compute speedups. For short Case-2B training, DDP start-up is 20–28% of end-to-end, and the end-to-end speedups (7.42×, 5.57×) should sit next to the compute speedups.

8. **Is efficiency above 100% meaningful?**
   - 162% (DDP w4, median baseline) and 119% (DDP w8): artifacts of the degraded baseline.
   - 104.8% (DDP w4, best baseline) and 103.1% (`mp_cpu_w4`): explained within noise by the telemetry asymmetry. Cache-size effects of smaller shards could add a small genuine super-linearity (**hypothesis**).
   - The `[ANOMALY]` flag fires but is only annotated, never investigated.

9. **Does GPU timing synchronise correctly?** Yes. Every GPU interval in `predict_cuda_gpu` and `train_cuda_gpu` is bracketed by `torch.cuda.synchronize(dev)`, peak memory is reset per trial, and there is no per-step host sync. Verified.

10. **Is resource utilisation sampled reliably?** No (F-08).
    - `cpu_util_pct_mean` is `psutil.cpu_percent()` for the whole host, not per process. A single-threaded sequential prediction reports 56.9% host CPU, which is impossible for 1 of 32 threads.
    - GPU "SM util" is NVML `utilization.gpu`, which measures kernel-busy time, not SM occupancy.
    - Prediction runs last 3–30 ms against a 50 ms poll, so they get 1–2 samples.
    - `peak_ram_rss_mb` sums working sets across processes and double-counts shared DLL pages (`mp_cpu_w8` reports 5.86 GB).
    - The prediction accuracy columns (relL2, εE) are computed once on the canonical checkpoint (`benchmark.py:89`) and copied into every row. They are not measured per mode. Per-mode parity rests solely on `max_theta_diff_vs_seq`, which is measured and sufficient (≤ 1.4e-6).

### 6.3 Recommended transparent benchmark methodology (Recommendation)

1. **Control the machine state and record it.**
   - AC power and a High Performance power plan (the live plan was "Balanced").
   - Log CPU package temperature and frequency and GPU clocks and P-state for each trial.
   - Cool down to a set temperature between modes, or interleave modes in randomised ABAB order.
2. **Use enough repeats and report uncertainty.**
   - At least 5 warm trials for training, using short fixed budgets (for example 200 steps in 1D and 50 in 2D), since per-step cost is constant.
   - Report median, IQR and a bootstrap 95% CI on the speedup ratio.
   - Refuse to publish a speedup when the baseline CV exceeds 5%.
3. **Use one statistic for numerator and denominator** (median against median). Never mix min with median or cold with warm.
4. **Make ms/step the primary training metric.** Measure time to a target accuracy separately, using the acceptance gate as the target.
5. **Treat start-up consistently.** End-to-end must include every mode's one-time costs (CUDA context, pool spawn, DDP rendezvous).
6. **Take telemetry out of the timed process.** Use a separate monitor process pinned to an E-core, or no telemetry during timed trials. Use per-process-tree `cpu_times` for CPU, call NVML "GPU busy %", and time short GPU runs with CUDA events.
7. **Pin the sequential baseline to a non-zero P-core** (for example logical 2), or report both 0 and 2.
8. **Investigate efficiency above 100%; do not only annotate it.** Remeasure the baseline.
9. **Measure accuracy per mode.** Record whether every mode meets the case gate.
10. **Version the raw samples and environment metadata** (see F-02).

---

## 7. RTX 5070 assessment (Investigation D)

### 7.1 Live environment (verified)

| Item | Value |
|---|---|
| GPU | NVIDIA GeForce RTX 5070 Laptop GPU, compute capability 12.0, 36 SMs, 8150.6 MiB |
| Driver | 592.27 |
| Idle state (before diagnostics) | P8, 47 °C, 385 MiB used |
| PyTorch | 2.14.0+cu130, CUDA 13.0 |
| Python | 3.11.0 |
| CPU | 24 physical / 32 logical cores; P-core physical IDs (0, 2, …, 14) |
| RAM | 33.97 GB (31.6 GiB) |
| NumPy / SciPy | 2.4.6 / 1.17.1 |
| Power plan | Balanced |
| TF32 | `cudnn.allow_tf32` defaults to True in this build; `enforce_tf32_off()` sets it, and `matmul.allow_tf32`, to False and asserts this at runtime (verified in code; manifests record `allow_tf32: False`) |

### 7.2 Assessment

| Aspect | Finding |
|---|---|
| VRAM headroom | Largest peaks: about 1.10 GB (canonical 2D training with float64 L-BFGS), 0.56 GB allocated / 0.70 GB reserved (2D Adam), 0.56 GB (2D prediction at batch 524,288). That leaves more than 85% headroom. VRAM is not a constraint for any current workload. Warm trials show no memory growth. |
| CUDA synchronisation | Correct (§6.2, question 9). |
| Kernel-launch overhead | **1D is launch-bound.** Live: 17.6 ms/step at about 10.5% NVML busy (R-B2). Recorded: 109.5 ms/step at 3.9%, three times running. The 1D network does about 1 MFLOP per point, so the GPU sits idle most of each step. **2D is compute-meaningful:** 23.9 ms/step live, matching the recorded 24.1 ms/step, at 64% busy. |
| Recorded 1D GPU result | **Not reproducible (F-05).** Live per-step cost is 6.2× lower. Live single-core CPU is 38–43 ms/step, so the GPU is about 2.2–2.4× faster than one core in 1D, roughly on par with DDP w4, not 0.88× (slower). **Hypothesis:** the unpinned CUDA process's dispatch thread ran on a low-clock or E-core, or the GPU sat in a low P-state, under the "Balanced" plan. A launch-bound workload is very sensitive to single-thread CPU speed. |
| CPU/GPU transfer | Prediction end-to-end includes model and grid H2D and output D2H from pageable memory. Transfer is 1.2 ms of 3.9 ms (31%) in 1D and 3.1 ms of 29.8 ms (10%) in 2D. Pinned memory would reduce it modestly. Training holds the batch on the device, so it has no per-step transfer. |
| GPU utilisation metric | NVML "busy %" is mislabelled "SM util" in the reports. It is unreliable for runs shorter than the 50 ms poll (F-08). |
| Precision | Float32 with TF32 off is a correct default for second-order autograd. **Float64 L-BFGS on this consumer GPU is a poor fit:** consumer Blackwell runs FP64 at a small fraction of FP32. Case-2B's 526-iteration L-BFGS took 95 s on the GPU (Recommendation: benchmark CPU float64 L-BFGS against GPU, or use float32 L-BFGS with a tighter line search). |
| Batch sizes | Inference at 524,288 points per chunk is fine (0.56 GB). Training could use larger collocation sets or residual-based adaptive sampling (RAR) near the step at no VRAM risk, which would help F-01/F-06. |
| Does the implementation benefit from the GPU? | **2D: yes, clearly.** About 33–57× training throughput against a single core (depending on that core's state) and 87–97× inference. **1D: modest.** About 2× training against one core, parity with 4 DDP ranks, and about 48–69× for bulk inference (inference is not launch-bound at 200k points). Do not recommend the GPU for small 1D training on general grounds. Do not claim it is slower either, because the recorded measurement does not reproduce. |

---

## 8. PDF sentence-level compliance (Investigation F)

This section quotes from the project specification PDF, which I read directly. The PDF's MUST-HAVE and GOOD-TO-HAVE classes are kept as the PDF states them; I have not reinterpreted any requirement.

### 8.1 Page 1

| ID | PDF sentence (abridged) | Class | Verdict | Evidence / reason |
|---|---|---|---|---|
| HDR | Title, subtitle, domain / application / level | Info | N/A | — |
| 3.1-S1 | "Develop a PINN to predict temperature distribution and heat transfer in physical systems." | Problem statement | **PASS** | `pinn/`; 5 cases with relL2 < 1%; R-T 51/51 |
| 3.1-S2 | "The model should incorporate heat conduction equations, material properties, thermal boundary conditions and energy conservation principles to estimate temperature variations over time and space." | Problem statement | **PASS WITH CONDITION** | Conduction PDE, k/ρ/c_p (through Fo and Bi), and Dirichlet/Neumann/Robin are all in the loss. Energy conservation enters **locally** through the PDE, which is the differential first law, and through flux BCs. **Global** conservation is only audited after training (ADR-009), and for Case-2B that audit fails at converged quadrature (F-01). The claim needs restating accordingly (F-11). |
| 3.2-S1 | "Build a PINN-based software application … and visualises the predicted heat propagation." | Problem focus (no MUST/GOOD tag) | **PARTIAL** | Delivered as a library plus experiment scripts and static PNGs. The traceability doc's "Packaged CLI (`python -m thermosim.parallel._cli`)" is a private JSON-payload benchmark worker, not a user application (F-13). specification §3.4 separately lists "PINN-based application" as GOOD-TO-HAVE. That tension is in the PDF itself and is flagged, not resolved, here. |
| 3.3-MH-1 | "Physics-Informed Neural Network: … incorporates the governing heat-transfer physics." | MUST | **PASS** | `model.py`, `losses.py`; autograd tests |
| 3.3-MH-2 | "Heat conduction equations: Include the heat conduction equations in the model." | MUST | **PASS** | `losses.compute_pinn_losses` residual; MMS tests |
| 3.3-MH-3 | "Material properties and boundary conditions: Incorporate relevant material properties and thermal boundary conditions." | MUST | **PASS** | `ProblemSpec`, `sampling.py`; three BC types; Bi = 2 Robin cases; signs verified (§4.1) |
| 3.3-MH-4 | "Energy conservation: Incorporate energy conservation principles." | MUST | **PASS WITH CONDITIONS** | As for 3.1-S2. It is met in principle through the PDE. The *evidence* offered (persisted audit metrics) is non-convergent for Case-2B (F-03), and Case-2B fails its own post-step gate when evaluated converged (F-01). The dominant energy pathway, the Dirichlet left-face flux (5.6 MJ), is never cross-checked independently (F-11). |
| 3.3-MH-5 | "Temperature prediction: Estimate temperature variations over space and time." | MUST | **PASS** | `fields.npz` for all 5 cases (SHA-256 verified); Case-2B startup caveat (F-06) |
| 3.3-MH-6 | "Parallel Programming and Computation: … accelerate temperature prediction across spatial and temporal points using multiprocessing, multithreading, GPU computing …" | MUST | **PASS** | Thread, multiprocessing and CUDA prediction paths; parity ≤ 1.4e-6; stable n = 5 timings; 5.3–8.0× CPU and 69–97× GPU. CPU speedups are inflated about 10% by F-07. |
| 3.3-GH-1 | Distributed PINN through domain decomposition | GOOD | **NOT IMPLEMENTED** | DDP is *data* parallel, not domain decomposition. It must not be presented as GH-1. |
| 3.3-GH-2 | Interactive simulation inputs | GOOD | NOT STARTED | Phase 5 |
| 3.3-GH-3 | Animated heat propagation | GOOD | NOT STARTED | Only static multi-time snapshots exist |
| 3.3-GH-4 | Multiple physical configurations | GOOD | MET | 1D and 2D; Dirichlet, Neumann and Robin; 5 cases |
| 3.3-GH-5 | Prediction comparison against reference / numerical | GOOD | MET | `comparison.png`, `metrics.json` |
| 3.3-GH-6 | 2D/3D plots or profiles at selected locations | GOOD | MET (static) | `heat_propagation_profiles.png` (centreline and point probe) |

### 8.2 Page 2

| ID | PDF sentence (abridged) | Class | Verdict | Evidence / reason |
|---|---|---|---|---|
| 3.4-MH-1 | "Temperature distribution prediction: Predicted temperature distributions for the selected physical system." | MUST | **PASS WITH CONDITION** | `fields.npz` exists and is SHA-consistent, but it is **not in the audited commit** (gitignored, F-02) |
| 3.4-MH-2 | "Heat propagation visualisation: Visualisation of the predicted heat propagation." | MUST | **PASS** | `comparison.png` (5 snapshots, Ref/PINN/\|Err\|) and profiles; inspected directly. Presentation nit F-16. |
| 3.4-MH-3 | "Parallel Programming Implementation: Demonstrate a working parallel processing implementation for temperature prediction model training." | MUST | **PASS** | DDP Gloo and CUDA training work; parity reproduced independently (R-B3) |
| 3.4-MH-4a | "…Compare sequential and parallel implementations using execution time…" | MUST | **PASS (prediction) / CONDITIONAL (training)** | Prediction timings stable. The training sequential baseline is unstable (F-04). |
| 3.4-MH-4b | "…speedup…" | MUST | **PASS (prediction) / FAIL AS REPORTED (training)** | Training headline ratios are not reliable (F-04), and the 1D GPU 0.88× does not reproduce (F-05) |
| 3.4-MH-4c | "…and computational resource utilization…" | MUST | **PARTIAL** | Host-wide CPU%, mislabelled GPU metric, double-counted RSS, sparse sampling (F-08) |
| 3.4-MH-4d | "…while maintaining prediction accuracy." | MUST | **PASS (prediction) / PARTIAL (training)** | Prediction parity is measured. Training modes agree with each other, but the benchmarked models do not reach the acceptance gates (F-09). |
| 3.4-GH-1 | PINN-based application | GOOD | NOT STARTED | Phase 5 |
| 3.4-GH-2 | Interactive controls | GOOD | NOT STARTED | — |
| 3.4-GH-3 | Animated / time-dependent visualisation | GOOD | PARTIAL | Static time-dependent snapshots only |
| 3.4-GH-4 | Comparison plots against reference | GOOD | MET | `comparison.png` |
| 3.4-GH-5 | Additional material / BC configurations | GOOD | PARTIAL | PINNs exist only for carbon steel. The copper Case-1C has a reference solver but no PINN (F-19). |
| 3.5-S1 | "does not prescribe a specific dataset" | Info | N/A | — |
| 3.5-S2 | "Teams may use … public dataset or generate their own reference data" | Guidance | PASS | Analytical and CN generated |
| 3.5-S3 | "External dataset not essential … governing equation + IC/BC, reference used for validation" | Guidance | PASS | Training uses only PDE, IC and BC collocation (`sample_collocation_batch`); references are used only in evaluation |
| 3.5-B1 | Generated reference data (analytical / numerical) | Option | PASS | `reference/analytical.py`, `crank_nicolson.py`; CN reproduced (R-A1) |
| 3.5-B2 | PDEBench, only where suitable | Option | N/A (justified) | ADR-012: FitzHugh–Nagumo, not heat conduction |
| 3.5-B3 | Team-defined simulation | Option | PASS | Canonical cases |
| 3.5-S4 | "Data used should identify the governing equation, material properties or thermal diffusivity, geometry, initial temperature, boundary conditions, units and source or generation method." | Requirement on data | **PASS** | All 8 keys present in every `fields.npz` `case_manifest` (R-A6) |
| 3.5-S5 | "Any reference data should be used consistently for validation or comparison." | Requirement on data | PASS WITH NOTE | Used consistently. The Case-2B CN reference (101², Δt = 5 s, sliced) is itself under-resolved for t ≲ 20 s (penetration depth about 3Δx), so early-time accuracy claims against it are limited. |
| 3.6-R1…R5 | References | Info | N/A | DeepXDE parity adopted as Case-0 |

**Compliance summary.** No PDF MUST-HAVE is unimplemented. The MUST-HAVE "Performance Benchmarking" bullet is satisfied by prediction benchmarking and is partial for training as reported. The energy-conservation MUST-HAVE is met in principle but its Case-2B evidence fails on re-examination. GOOD-TO-HAVE items are correctly kept separate, and no Phase 5 UI work has started (verified: no frontend or API code in the tree).

---

## 9. Severity-ranked findings

Each finding gives: (1) file and function, (2) evidence, (3) explanation, (4) reproduction, (5) impact, (6) remediation, (7) tests needed.

### CRITICAL

#### F-01 — Case-2B fails its own post-step conservation gate at converged evaluation · Verified defect

1. **Location:** `src/thermosim/pinn/evaluate.py::evaluate_pinn_against_reference` (post-step window, `nt = 101` default via `run_validation_suite.py:63`); the gate is in `tests/test_pinn/test_pinn_scientific_validation.py` and `test_parallel_training_and_benchmarks.py:168`.
2. **Evidence:**

   | Evaluation grid | Post-step max εE | Location |
   |---|---|---|
   | 101 × 101 × 101 (persisted) | 1.232% | — |
   | 101 × 101 × 201 | 1.664% | — |
   | 101 × 101 × 401 | 1.686% | — |
   | 201 × 201 × 201 | 1.666% | t = 45 s |
   | 201 × 201 × 401 | 1.687% | t = 45 s |

   The gate is ≤ 1.5%.
3. **Explanation:** The post-step value is converged in both space and time at about 1.69%. Δt = 10 s sampling missed the peak near 45 s. The excess comes from the model (the residual near the left wall for t̃ ∈ [0.025, 0.1]), not from quadrature.
4. **Reproduction:** Appendix A, R-A3. Run `evaluate_pinn_against_reference(model_f64, Case-2B, nt = 201 / 401, nx = ny = 101 / 201)`.
5. **Impact:** It invalidates the scientific claim "Case-2B post-step εE 1.232% ≤ 1.5% PASS" in four reports, the traceability doc and `results_summary.json`. The protocol-grid number passes; the converged number fails, by 0.19 pp.
6. **Remediation:**
   - Do **not** pick an evaluation grid that passes.
   - Either improve the model (time-adaptive or residual-based sampling concentrated near t → 0 and x = 0; causal weighting; more collocation in t̃ < 0.1), or re-specify the gate through an ADR with a physical justification, reporting the converged value either way.
   - Add a convergence requirement to the protocol: εE must change by less than 10% relative between Nt and 2Nt.
7. **Tests:** `test_case2b_post_step_energy_converged`: evaluate at Nt = 201 and 401, assert they agree within 10%, and assert the gate on the finer one.

### HIGH

#### F-02 — Evidence not under version control; tests skip on clean checkout · Verified defect

1. **Location:** `.gitignore:16-21` (`outputs/`, `*.pt`, `*.npz`); `run_validation_suite.py:43-44`; tests at `test_pinn_scientific_validation.py:100` and `test_parallel_training_and_benchmarks.py:154`.
2. **Evidence:**
   - `git ls-files experiments` lists only configs, scripts and `results_summary.json`.
   - `git check-ignore` confirms that `model.pt`, `fields.npz` and `benchmark_results.json` are ignored.
   - The canonical-gate and `fields.npz` tests call `pytest.skip` when a file is missing.
   - Manifests for Case-0, 1B, 2A and 2B lack `init_weights_sha256`.
   - `--reeval-only` rewrites `manifest.json`.
3. **Explanation:** The audited commit does not contain the MUST-HAVE "predicted temperature distributions", the raw benchmark samples or the checkpoints. On a fresh clone the suite reports green while skipping the scientific gates.
4. **Reproduction:** `git ls-files experiments; git check-ignore -v experiments/pinn/outputs/Case-2B/model.pt`.
5. **Impact:** None of the 004F scientific or performance claims can be reproduced or audited from the commit. Provenance is mutable.
6. **Remediation:**
   - Commit the artifacts (Git LFS for `*.pt` and `*.npz`), or publish a release archive and commit a manifest of SHA-256 values.
   - Make the canonical tests **fail**, not skip, when the artifacts are absent, or put them behind an explicit marker.
   - Stop re-eval from overwriting training manifests: write a separate `eval_manifest.json`.
7. **Tests:** an artifact-manifest hash test; a CI-mode test asserting that artifacts are present.

#### F-03 — Full-interval energy metric is non-convergent and grid/threshold-dependent · Verified defect (metric design)

1. **Location:** `src/thermosim/physics/conservation.py::audit_energy_conservation` (lines 178–182: active mask and switched denominator) and `_cum_simpson_time`; `test_parallel_training_and_benchmarks.py:169` (`> 0.15`).
2. **Evidence:** §4.2 and §4.3. CN gives 27.2 / 26.0 / 20.2 / 14.9% for nt = 101 / 201 / 401 / 801 and 28.1% at 201²; the maximum always sits on the first active node. The same PINN gives 24.19 / 13.44 / 15.67% at Nt = 101 / 201 / 401. The self-similar Simpson error on t^-1/2 is 0.696 / 0.445 / … at node m for every nt. ΔU is converged to 4 significant figures while Q drifts.
3. **Explanation:** A uniform Simpson rule on a singular flux has dt-invariant relative error per node. The switched denominator selects the worst node.
4. **Reproduction:** R-A1, R-A2, R-A3.
5. **Impact:**
   - The reported "PINN 24.19% < CN 27.20%" comparison is not meaningful.
   - The `> 0.15` test enshrines an artifact and would fail if the evaluation grid were refined.
   - The same denominator switch produced Case-1A's 1.51% L-BFGS ablation spike (F-12).
6. **Remediation:**
   - Demote the full-interval maximum to an informational field with an explanatory note.
   - Add, as the primary step-case checks, ΔU(t) against a converged reference and a fixed-denominator metric (|ΔU − Q| / E_scale).
   - Verify convergence of any gated metric.
   - Delete the `> 0.15` assertion.
7. **Tests:** a metric-convergence test on CN Case-2B (the metric must converge as nt and nx refine); a ΔU(t) parity test (PINN against fine CN, ≤ 2.5% for t ≥ 10 s, as measured).

#### F-04 — Training-benchmark speedups not reliable (unstable baseline, n = 2, thermal confounding) · Verified defect

1. **Location:** `parallel/_cli.py::_run_training_worker:173-185`; `benchmark.py::run_training_benchmark_suite:276-290`; `benchmark_configs.json` (`repeats: 2`); `TASK_004F_PARALLEL_BENCHMARK_REPORT.md` §2.
2. **Evidence:**
   - Recorded Case-2B sequential trials: [424.57, 367.99, 175.93] s, CV ≈ 50%. DDP and GPU have CV ≤ 0.6%.
   - Recorded Case-1A: warm trials slower than cold in every CPU mode.
   - DDP w4 efficiency 104.8% even against the best sequential trial.
   - Live sequential Case-2B: 784–869 ms/step, then 1366–1744 ms/step about 15 minutes later in the same session (R-B1, R-B3).
   - Same-session ratios (R-B3): Case-2B DDP w4 3.1× and w8 4.5×; Case-1A w4 2.3× and w8 2.1×. All are below the reported 6.48×/4.19×, 9.53×/6.17× and 3.23×/3.02×.
3. **Explanation:** All trials run back to back in one process on a laptop under the Balanced plan, so laptop thermal and power state dominates. n = 2 cannot expose the spread.
4. **Reproduction:** read `benchmark_results.json` `warm_samples_s`; R-B1 and R-B3.
5. **Impact:** The headline training speedups (9.53×, 6.17×, 6.48×, 4.19×, 56.38×, 36.47×, 3.23×) are not defensible as point values. The §3.4 "speedup" deliverable for training is unreliable as reported.
6. **Remediation:** §6.3 protocol. Re-run, then replace the numbers in all four reports and the traceability doc.
7. **Tests:** a benchmark-QA check that rejects a run whose baseline CV exceeds 5% or whose n < 5; a unit test that the speedup formula uses the same statistic on both sides.

#### F-05 — Published 1D GPU negative result (0.88×) does not reproduce · Verified defect

1. **Location:** `training_benchmarks.csv` row `train_cuda_gpu, Case-1A`; `TASK_004F_PARALLEL_BENCHMARK_REPORT.md` §2.1 finding 2 and §3.
2. **Evidence:** Recorded: 219.7 / 220.7 / 217.3 s for 2000 steps (109.5 ms/step). Live warm: 17.6 ms/step (R-B2). The same code path gives 23.9 ms/step for Case-2B, matching the recorded value.
3. **Explanation:** A launch-bound workload is extremely sensitive to the speed of the dispatching CPU thread and to GPU clocks. The recorded session was degraded. **Hypothesis:** an unpinned dispatch thread on an E-core, or a GPU in a low P-state, under the Balanced plan.
4. **Reproduction:** R-B2: `train_cuda_gpu(Case-1A, adam_steps = 300)`, run twice, timing the second.
5. **Impact:** The conclusion "CPU parallelism outperforms RTX 5070 for 1D; GPU slower than one core" is unsupported. Live, the GPU is about 2.2–2.4× faster than one core.
6. **Remediation:** Re-measure under the controlled protocol. Record GPU clocks and P-state. Optionally pin the CUDA process to a P-core.
7. **Tests:** a benchmark-QA check that flags when 1D GPU ms/step exceeds 2D GPU ms/step (an implausible ordering).

### MEDIUM

#### F-06 — Case-2B startup layer not learned; training loss misrepresents physics; maximum principle violated · Verified defect

1. **Location:** `pinn/sampling.py` (fixed Sobol set), `pinn/trainer.py`, Case-2B checkpoint.
2. **Evidence:**
   - Held-out PDE MSE 0.062 against training 3.35e-4 (185×).
   - Uniform-grid residual MSE: 19.1 for t̃ < 0.025, 1.9e-2 for t̃ ∈ [0.025, 0.1], 1.5e-4 for t̃ > 0.1.
   - T_pinn minimum 291.0 K at t = 0 (348 points below 299.5 K).
   - L∞ of 20.0 / 10.9 / 4.9 K at t = 0 / 10 / 20 s.
3. **Explanation:** A smooth MLP fitted to a fixed collocation set cannot represent the step; the corner region is under-sampled.
4. **Reproduction:** R-A5 and R-A6.
5. **Impact:** The PINN is unreliable for the first roughly 25–100 s (2.5–10% of the horizon) near the heated wall. A 0.81% relL2 hides this.
6. **Remediation:**
   - Residual-based adaptive sampling (RAR) or time-graded sampling.
   - Report windowed metrics (relL2, L∞ and residual for t < 0.1 t_max and t ≥ 0.1 t_max).
   - Add a maximum-principle check.
   - Optionally, a documented smooth BC ramp, if declared as a modelling choice.
7. **Tests:** windowed held-out residual assertions; `T_min ≥ min(IC, BC) − tol` for t > 0.

#### F-07 — Telemetry thread co-located with the pinned sequential baseline · Verified defect

1. **Location:** `parallel/training.py::train_seq_cpu:183-203`; `prediction.py::predict_seq_cpu:128-139`; `telemetry.TelemetryMonitor._sample_once` (psutil process-tree enumeration every 50 ms).
2. **Evidence:** R-B1 alternated runs. Case-1A took 6.39 s against 5.72 / 5.69 s (+11.7%); Case-2B took 13.04 / 12.79 s against 11.98 / 11.77 s (+8.7%). Process-wide affinity to logical CPU 0 forces the telemetry thread onto the same core.
3. **Explanation:** The overhead hits only the sequential baselines, so every CPU speedup is inflated.
4. **Reproduction:** R-B1.
5. **Impact:** About a 10% bias across all CPU speedups. It accounts for the 103.1% and 104.8% "anomalies".
6. **Remediation:** Move telemetry out of process, or disable it during timed regions. Pin to logical CPU 2 rather than 0.
7. **Tests:** a micro-benchmark asserting that telemetry overhead is under 2%.

#### F-08 — Resource-utilisation telemetry not fit for purpose · Verified defect

1. **Location:** `telemetry.py:93-110`; `benchmark.py:86-89` and `:187-197` (accuracy copied into rows); report wording ("SM util").
2. **Evidence:**
   - Host-wide `psutil.cpu_percent`: 56.9% for single-thread sequential prediction.
   - NVML `utilization.gpu` is kernel-busy time.
   - 3–30 ms runs get 1–2 samples.
   - RSS summed across processes (5.86 GB for `mp_cpu_w8`).
   - Identical relL2 (0.001998476749342302) in every prediction row.
3. **Explanation:** These metrics do not measure what the labels say.
4. **Reproduction:** read the CSV and the code.
5. **Impact:** The §3.4 "computational resource utilization" deliverable is only partially valid.
6. **Remediation:**
   - Per-process-tree CPU time divided by wall time.
   - Label GPU "busy %".
   - Unique set size (USS) or private bytes for memory.
   - Minimum sample count, or CUDA events for short runs.
   - Per-mode accuracy computed from each mode's own output.
7. **Tests:** telemetry tests on a synthetic single-thread load that expect about 100% of one core per process.

#### F-09 — Training benchmarks do not demonstrate accuracy at the acceptance level; spec deviations · Verified defect

1. **Location:** `experiments/benchmarks/benchmark_configs.json`; `PARALLEL_BENCHMARK_SPECIFICATION.md` §§1.2, 2, 3, 4.2.
2. **Evidence:**
   - Case-1A εE is 1.689 / 1.769 / 1.842 / 1.954% in every mode, against a 1.0% gate.
   - Case-2B relL2 is 20.5–21.3%, against a 3.0% gate.
   - Deviations from spec: repeats 2 (spec 3); 1A steps 2000 (spec 5000); 2B steps 200 (spec 8000); `thread_cpu` training replaced by DDP; thread counts {8, 16} (spec {8, 24}).
3. **Explanation:** The parity gate in spec §4.2 ("all modes must pass the case acceptance threshold") is not met. The deviations are partly disclosed but not ADR-approved.
4. **Reproduction:** read the CSV and the spec.
5. **Impact:** "While maintaining prediction accuracy" is shown as agreement between modes, not as acceptable accuracy.
6. **Remediation:** Either (a) one time-to-gate run per mode, or (b) an ADR that amends the spec to "throughput at fixed steps plus parity". Report both explicitly.
7. **Tests:** a spec-conformance test of `benchmark_configs.json` against the approved ADR.

#### F-10 — Case-specific relaxed held-out PDE cap · Verified (threshold tailoring)

1. **Location:** `tests/test_pinn/test_pinn_scientific_validation.py:112`: `pde_cap = 0.15 if (dimension == 2 and is_step_discontinuous) else 0.01`. Introduced in `abe8864`.
2. **Evidence:** Case-2B's held-out MSE is 0.062 and passes only the relaxed cap. Neither spec defines it.
3. **Explanation:** A threshold was set at a level the result could meet, without a specification basis.
4. **Reproduction:** `git log -L` on that line.
5. **Impact:** Weakens the test as a scientific gate.
6. **Remediation:** Justify the cap in an ADR with a windowed definition (for example t̃ ≥ 0.1, where the MSE is 1.5e-4 and would pass 0.01), or remove it. I did not change it.
7. **Tests:** a windowed held-out residual test.

#### F-11 — "Energy conservation incorporated" rests on a post-hoc audit; the dominant Dirichlet flux is never cross-checked · Verified (scope/claim)

1. **Location:** `conservation.compute_boundary_flux_mismatch` skips Dirichlet faces (`:209-210`); ADR-009; traceability `REQ-3.3-MH-04`.
2. **Evidence:** Case-2B `boundary_flux_rmse` covers only right, bottom and top. The left face carries 5.6 MJ of the 5.3 MJ net.
3. **Explanation:** The heat pathway that matters most is validated only self-consistently.
4. **Reproduction:** `metrics.json`.
5. **Impact:** Weak evidence for MUST-HAVE 3.3-MH-4.
6. **Remediation:** Compare the left-face heat Q_left(t) against a converged CN for t ≥ t_cut. Restate the compliance claim: local conservation through the PDE, plus a verified global audit.
7. **Tests:** a Dirichlet-face flux parity test against fine CN.

#### F-12 — Canonical Case-1A optimizer chosen by an unstable metric · Verified (selection bias, disclosed)

1. **Location:** `experiments/pinn/configs.json` (Case-1A `lbfgs_mode: "never"`); ADR-017.
2. **Evidence:** The L-BFGS model has better accuracy (relL2 0.089% against 0.200%) but εE of 1.51%. Both maxima sit at the first active node, t = 20 s (R-A7). At Nt = 201 / 401 the L-BFGS model gives 1.49 / 1.65%.
3. **Explanation:** The rejection does reflect a real early-time Robin-flux difference (a 13.3 kJ numerator against 5.9 kJ), but it is amplified by the switched-denominator design (F-03).
4. **Reproduction:** R-A7.
5. **Impact:** The more accurate model is labelled non-canonical.
6. **Remediation:** Re-decide after F-03, using a converged metric. Report both models.
7. **Tests:** see F-03.

#### F-13 — "Packaged CLI" evidence for the application requirement is overstated · Verified (documentation)

1. **Location:** `REQUIREMENTS_TRACEABILITY.md` `REQ-3.2-01`; `parallel/_cli.py`.
2. **Evidence:** `_cli` needs a JSON payload file and is a private worker.
3. **Explanation:** It is not a user-facing application.
4. **Reproduction:** read the code.
5. **Impact:** Over-claims specification §3.2.
6. **Remediation:** Re-word the claim, or add a minimal user CLI (choose case → predict → plot).
7. **Tests:** a CLI smoke test.

### LOW

- **F-14 · Mixed statistics in reports (Verified).** "6.17× true efficiency" divides a min by a median. "1.95× vs cold" divides a cold sequential trial by a warm DDP median. *Fix:* use the same statistic on both sides and show ranges.
- **F-15 · Asymmetric start-up accounting (Verified).** CUDA context creation is in no timed interval (`prediction.py:349-353`, `training.py:488-503`), while multiprocessing spawn and DDP rendezvous are counted. Prediction H2D comes from pageable memory. *Fix:* measure the context in a fresh process; pinned memory is optional.
- **F-16 · Visualisation (Verified).** The shared 0–20 K error colour bar is saturated by the t = 0 artifact, which hides later errors (≤ 0.5 K). Snapshots at 0 / 250 / … s skip the 0–250 s start-up where all the dynamics and errors sit. *Fix:* a per-panel or log error scale, plus a snapshot at t ≈ 20–50 s.
- **F-17 · DDP bookkeeping (Verified).** Rank 0 logs its shard's loss as if it were global. There is no final cross-rank parameter-equality assertion. *Fix:* all-reduce the logged losses; assert parameter hashes are equal on all ranks at exit.
- **F-18 · Environment metadata incomplete (Verified).** No power plan, CPU/GPU temperatures or clocks, or AC/battery state in `environment`. *Fix:* record them per trial.
- **F-19 · Case-1C PINN not trained (Verified).** The spec'd 1D step-Dirichlet benchmark, the case designed to isolate exactly the start-up singularity that troubles Case-2B, has no PINN. *Fix:* train it; it is cheap in 1D and would validate the F-01/F-06 remediation.
- **F-20 · DDP deadlines (Verified).** A 1800 s parent deadline and a 1800 s subprocess timeout make full-length Case-2B DDP training (8000 steps, about 1700 s or more at w4) borderline. *Fix:* make them configurable.
- **F-21 · Timing variance across sessions (Verified, informational).** The test suite took 143.7 s live against the reported 80.5–81.0 s, consistent with F-04's machine-state variance.

*(F-21 is informational and not counted in the severity table.)*

### Hypotheses (not verified)

- H-1: the recorded degraded session (F-04, F-05) was caused by thermal throttling and/or "Balanced" power-plan core parking and E-core placement.
- H-2: part of DDP w4's near-100% efficiency on Case-2B is genuine cache super-linearity from smaller per-rank activation footprints.
- H-3: float32 L-BFGS (or CPU float64) would match GPU float64 L-BFGS accuracy on Case-2B at lower cost.

---

## 10. What was verified and found sound (no action needed)

- **Reference solvers.** The CN reference reproduced to every reported digit (R-A1). Ghost-node BCs, corner precedence and Rannacher start-up are implemented as specified. ΔU is converged across resolutions.
- **Sign conventions.** Correct throughout Math spec §2, `conservation.py` and `evaluate.py`.
- **DDP correctness.** Correct in every respect listed in §5.1, with parity reproduced independently.
- **Parallel prediction.**
  - Partition coverage is verified at run time.
  - Affinity is restored in `finally`.
  - Shared memory is used for the multiprocessing pool, and pool terminate/join runs on error.
  - Parity is ≤ 1.4e-6 in θ.
  - n = 5 timings are stable.
- **CUDA timing and TF32.**
  - CUDA synchronisation brackets every timed region.
  - Peak VRAM is reset per trial.
  - TF32 is disabled and asserted at run time.
  - The float32 benchmark copy of the float64 checkpoint changes relL2 by 3e-9.
- **Provenance.** `fields.npz` SHA-256 matches `model.pt` for all 5 cases. The §3.5 metadata is complete.
- **Canonical accuracy.** Case-0, 1A, 1B and 2A are accurate, generalise (held-out residual equals training residual), and conserve energy robustly. Case-1A's conservation is stable under Nt refinement.
- **Tests.** 51 of 51 pass live.
- **Scope discipline.** No Phase 5 UI code exists.

---

## 11. Remediation sequence

### Blocking (close before Phase 5)

1. **F-02:** version the evidence (Git LFS or a hashed release manifest); make canonical tests fail rather than skip; stop re-eval from rewriting training manifests.
2. **F-03 then F-01:** fix the conservation metric definition and add the convergence requirement. Then re-evaluate Case-2B at converged resolution. Either remediate the model (RAR or time-graded sampling near t → 0, x = 0, plus a maximum-principle check, which also addresses F-06) or record a justified ADR for the gate. Update every report, `results_summary.json` and the traceability doc with the converged numbers.
3. **F-04, F-05, F-07:** re-run the training benchmarks (and, cheaply, the prediction benchmarks) under the §6.3 protocol with telemetry out of process. Retract or replace 9.53×/6.17×, 6.48×/4.19×, 56.38×/36.47×, 3.23× and 0.88×.

### Non-blocking (can run alongside Phase 5)

4. F-08 telemetry fixes; F-09 ADR on benchmark scope, or time-to-gate runs.
5. F-10 justify or remove the relaxed cap; F-11 Dirichlet-flux cross-check; F-12 re-decide Case-1A once F-03 is fixed.
6. F-13 to F-20: documentation, visualisation and bookkeeping fixes; train Case-1C.

---

## 12. Phase 5 readiness verdict

**NOT READY: FAIL — REMEDIATION REQUIRED.** Phase 5 should start once blocking items 1–3 of §11 are closed.

Rationale: Phase 5 is GOOD-TO-HAVE and technically depends only on the engine and on `fields.npz`, both of which work. However, a UI built now would present a Case-2B conservation pass that fails on converged evaluation, unreliable training speedups, and evidence that does not exist in the repository.

The blocking work is bounded:
- Artifact versioning: hours.
- Metric redefinition and Case-2B re-evaluation: about a day.
- Case-2B model remediation, if chosen: one or more GPU retraining runs of about 7 minutes each.
- A controlled benchmark re-run: about 1–2 hours of machine time.

**Uncertainty disclosed:**
- F-01's exceedance is small (1.69% against 1.5%). A justified, ADR-recorded re-specification is a legitimate alternative to retraining.
- My timing diagnostics are short and were taken on a thermally variable laptop, so they establish *unreliability*, not replacement values.
- I did not re-train any canonical model, so training reproducibility from seed is unverified here.

---

## Appendix A — Reproduction snippets

All snippets ran from a temporary directory outside the repo with `.venv\Scripts\python.exe` and `PYTHONDONTWRITEBYTECODE=1`. None writes to the project.

```python
# R-A1: CN Case-2B conservation vs resolution
from thermosim.physics import get_canonical_case
from thermosim.physics.conservation import audit_energy_conservation
from thermosim.reference.crank_nicolson import solve_2d_crank_nicolson
import numpy as np
p = get_canonical_case("Case-2B")
for nx, nt in [(101,101),(101,201),(101,401),(101,801),(201,201),(201,801)]:
    s = solve_2d_crank_nicolson(p, nx=nx, ny=nx, nt=nt)
    eb = audit_energy_conservation(p, s.x, s.t, s.T, y=s.y)
    k = int(np.searchsorted(s.t, 20.0)); k += (len(s.t) - k) % 2 == 0   # odd post window
    ebp = audit_energy_conservation(p, s.x, s.t[k:], s.T[k:], y=s.y)
    print(nx, nt, eb.max_imbalance, s.t[np.argmax(eb.imbalance_ratio)], ebp.max_imbalance,
          eb.delta_U[-1], eb.Q_bdry_net[-1])
```

```python
# R-A2: self-similar Simpson error on a t^-1/2 rate
from thermosim.physics.conservation import _cum_simpson_time
import numpy as np
for nt in (101, 201, 401, 801, 1601):
    t = np.linspace(0, 1000, nt); r = np.zeros(nt); r[1:] = t[1:] ** -0.5
    rel = abs(_cum_simpson_time(t, r)[1:] - 2*np.sqrt(t[1:])) / (2*np.sqrt(t[1:]))
    print(nt, rel[:4], rel[-1])
```

```python
# R-A3: PINN Case-2B conservation at refined evaluation grids (float64 checkpoint, CPU)
import json, torch
from pathlib import Path
from thermosim.physics import get_canonical_case
from thermosim.pinn import HeatPINN, PINNConfig
from thermosim.pinn.evaluate import evaluate_pinn_against_reference
d = Path("experiments/pinn/outputs/Case-2B"); p = get_canonical_case("Case-2B")
cfg = PINNConfig(**json.loads((d/"manifest.json").read_text())["pinn_config"]).model_copy(update={"device": "cpu"})
m = HeatPINN(2, cfg.hidden_layers); m.load_state_dict(torch.load(d/"model.pt", weights_only=True)); m = m.double()
for nx, nt in [(101,101),(101,201),(101,401),(201,201),(201,401)]:
    ev = evaluate_pinn_against_reference(m, p, config=cfg, nx=nx, ny=nx, nt=nt)
    print(nx, nt, ev.post_step_energy_balance.max_imbalance, ev.full_interval_max_energy_imbalance)
```

**R-A4 / R-A5** use the same model:
- ΔU(t) from `audit_energy_conservation` on PINN fields, compared with CN at 201 × 201 × 801.
- The residual is `compute_spatial_grad_and_laplacian` on a uniform 41 × 41 × 31 grid in (t̃, x̃, ỹ), with r = ∂θ/∂t̃ − Fo_max ∇²θ, binned by t̃ and x̃.

```python
# R-B1: telemetry overhead on the pinned sequential baseline (run with OMP_NUM_THREADS=1 set before torch import)
from thermosim.physics import get_canonical_case
from thermosim.pinn.config import PINNConfig
from thermosim.parallel.training import train_seq_cpu
p = get_canonical_case("Case-1A")
cfg = PINNConfig.for_problem(p, adam_steps=150, lbfgs_mode="never", log_interval=10**6, device="cpu")
for tel in (0.05, 3600.0, 0.05, 3600.0):
    print(tel, train_seq_cpu(p, cfg, telemetry_interval_s=tel).train_elapsed_s)
```

**R-B2 / R-B3:**
- `train_cuda_gpu(p, cfg)` called twice, timing the second call, for Case-1A at 300 steps and Case-2B at 100 steps.
- `train_seq_cpu`, then `train_ddp_cpu(world_size=4/8)`, then `train_cuda_gpu`, then `train_seq_cpu` again, in one session.
- Parameter parity is `max|Δ|` over `state_dict` against the sequential model.
- In R-B3 the GPU timing includes first-use kernel loading, so it was disregarded in favour of the warm R-B2 numbers.

## Appendix B — Raw measurement log (this audit)

| Probe | Result |
|---|---|
| CN Case-2B full / post (nx, nt) | (101, 101) 0.27200 / 0.00643; (101, 201) 0.26043 / 0.00590; (101, 401) 0.20191 / 0.00790; (101, 801) 0.14928 / 0.00836; (201, 201) 0.28092 / 0.00034; (201, 801) 0.15831 / 0.00202 |
| PINN Case-2B full (Nt) | 101: 0.24190; 201: 0.13444; 401: 0.15668 |
| PINN Case-2B post (grid) | 101³: 0.01232; 101² × 201: 0.01664; 101² × 401: 0.01686; 201² × 201: 0.01666; 201² × 401: 0.01687 (t = 45 s) |
| PINN ΔU vs CN-fine, relative | t = 10 s: 2.35%; 20 s: 0.28%; 50 s: 1.88%; 100 s: 0.38%; 500 s: 0.71%; 1000 s: 0.45% |
| Case-1A εE (Nt) | canonical: 0.00697 / 0.00697 / 0.00719; L-BFGS ablation: 0.01511 / 0.01493 / 0.01652 (max always at t = 20 s, the first active node) |
| Live GPU ms/step | Case-1A 17.6 (busy 10.5%, 103 MB); Case-2B 23.9 (busy 64.4%, 562 MB) |
| Live sequential ms/step (telemetry on / off) | Case-1A 43 / 38; Case-2B 869–853 / 799–784; later in the same session, 1366–1744 |
| Same-session DDP | Case-1A w4 2.27× (57%), w8 2.09× (26%); Case-2B w4 3.11× (78%), w8 4.54× (57%); parameter parity 4.8e-7 to 8.1e-5; initialisation SHA identical |
| pytest | 51 passed in 143.72 s |
