# TASK 004F.5 — Remediation of Blocking Audit Findings

**Scope:** the three blocking items in §11 of `reports/CLAUDE_TASK_004F_INDEPENDENT_AUDIT.md`:
1. Version the evidence (F-02).
2. Fix the conservation metric and re-check Case-2B (F-03, then F-01).
3. Re-run the training benchmarks under a controlled protocol (F-04, F-05, F-07).

**Base commit:** `ce98ffb`. **Decisions:** ADR-020 to ADR-023 in `DECISIONS.md`. **Thresholds:** unchanged, apart from removing the Case-2B-only held-out PDE relaxation (now 0.01 for every case).

**Status:** all three items are closed. The project owner chose option A on 2026-12-15, so the p = 1.5 model is now the canonical Case-2B checkpoint (ADR-023). Its 1.8% stored-energy shortfall is disclosed, not hidden (§2.4).

---

## 1. Evidence under version control (F-02, ADR-022)

| Change | File |
|---|---|
| `.gitignore` re-includes `experiments/pinn/outputs/**` and `experiments/benchmarks/outputs/**` (~28 MB). There is no git remote, so this uses plain git, not LFS | `.gitignore` |
| A missing checkpoint or `fields.npz` now **fails** the canonical tests (it used to skip them) | `tests/test_pinn/test_pinn_scientific_validation.py`, `tests/test_parallel/test_parallel_training_and_benchmarks.py` |
| `--reeval-only` writes `eval_manifest.json` (case manifest, checkpoint SHA-256, UTC time) and no longer rewrites the training `manifest.json` | `experiments/pinn/run_validation_suite.py` |
| Task 004F benchmark outputs archived unchanged before the re-run | `experiments/benchmarks/outputs/archive_task004F/` |

**Not fixed:**
- The Case-0, 1B and 2A manifests still lack `init_weights_sha256`. Those runs predate the field, and inventing a value would be fabrication. Retraining those cases would add it.

## 2. Conservation metric and Case-2B (F-03, F-01; ADR-020)

### 2.1 Metric changes (`src/thermosim/pinn/evaluate.py`)
- `audit_pinn_energy_convergence(model, problem, nt_levels)` computes the gated max εE at each Nt level:
  - Window: post-step for step-Dirichlet cases, full interval otherwise.
  - Fluxes: autograd.
  - Gated value: the finest level.
  - It counts only if the last two levels agree within max(10% relative, 0.1 pp).
- The 0.1 pp absolute floor stops tiny values failing on relative noise. Example: Case-2A moves 0.036% → 0.040%, against a 1% gate.
- Two quadrature-robust diagnostics are now on `PINNEvaluationResult` and in `metrics.json`:
  - `energy_imbalance_fixed_scale_max` = max |ΔU − Q| / E_scale.
  - `delta_u_vs_ref_max_rel` = max |ΔU_PINN − ΔU_ref| / |ΔU_ref|, over nodes with |ΔU_ref| > 1% E_scale.
- For step data, the full-interval maximum is still computed, but is labelled informational and is not gated.
- Grid, prediction and window logic were factored into `_validation_axes`, `_predict_T_grid` and `_energy_window_start`. The persisted Nt = 101 metrics are reproduced exactly (verified on all five checkpoints).

### 2.2 Gates
- The canonical-checkpoint test now gates εE on the converged evaluation (Nt = 201 and 401).
- The `full_interval_max_energy_imbalance > 0.15` assertion is removed.
- `metrics.json` must contain `energy_convergence` with Nt = 401 converged.
- The Math Spec §5.3 amendment records all of this.

### 2.3 Converged values for the canonical checkpoints

| Case | εE at Nt 101 / 201 / 401 | Converged | Gate | Result |
|---|---|---|---|---|
| Case-0 | 0.015 / 0.017 / 0.017% | yes | 1.0% | PASS |
| Case-1A | 0.697 / 0.697 / 0.719% | yes | 1.0% | PASS |
| Case-1B | 0.002 / 0.002 / 0.002% | yes | 0.5% | PASS |
| Case-2A | 0.028 / 0.036 / 0.040% | yes (abs floor) | 1.0% | PASS |
| Case-2B (p = 1.5, canonical since ADR-023) | 0.627 / 0.657 / **0.660%** | yes | 1.5% | PASS |
| Case-2B (previous p = 1 model, archived) | 1.232 / 1.664 / 1.686% | yes | 1.5% | FAIL |

### 2.4 Case-2B model remediation: decision taken (option A, ADR-023)

I added an optional time-graded collocation sampler: `PINNConfig.t_sample_power = p`, with interior and boundary times drawn as t̃ = u^p.
- p = 1 reproduces the original sampling exactly.
- Held-out residuals stay on uniform Sobol points, so they measure the model rather than the training distribution.
- Two retrains used the canonical Case-2B config with only p changed. Both are kept in `experiments/pinn/outputs/candidates_task004F5/`.

| Metric (gate) | Current (p = 1) | p = 1.5 | p = 2 |
|---|---|---|---|
| Converged εE, Nt = 401 (≤ 1.5%) | **1.686% ✗** | 0.660% ✓ | 0.768% ✓ |
| relL2 ΔT (≤ 3%) | 0.81% | 1.38% | 1.79% |
| relL2 ΔT, excluding t = 0 | 0.585% | 0.457% | 0.499% |
| Held-out PDE MSE (uniform Sobol) | 6.2e-2 | 4.3e-4 | 4.0e-4 |
| min T (data minimum 300 K) | 291.0 K | 295.8 K | 295.0 K |
| L∞ at t = 0 / at t = 10 s | 20.0 / 10.9 K | 34.1 / 3.2 K | 39.5 / 3.5 K |
| L∞ for t ≥ 100 s | 0.49 K | 0.80 K | 0.70 K |
| ΔU vs reference at t = 10 s / 1000 s | 0.4% / 0.46% | 8.8% / **1.8%** | 14.5% / **2.4%** |

**Interpretation:**
- **The current model** gets stored energy right by breaking the heat equation during start-up: the held-out residual near t → 0 is about 150× larger.
- **The graded models** obey the heat equation almost everywhere, and pass every defined gate. But a smooth MLP cannot carry the singular 1/√t wall flux in the first ~10 s. So they absorb about 60–100 kJ too little heat early and stay 1.8–2.4% low in stored energy for the rest of the run.
- The post-step gate cannot see this, because those models are self-consistent after 20 s. The new ΔU-vs-reference diagnostic does see it.
- Neither model resolves the start-up layer. They fail in different places.

**Options that were put to the project owner:**
- **A.** Adopt p = 1.5 as canonical. It passes all gates. Disclose the 1.8% stored-energy deficit (an ungated diagnostic) and the worse t = 0 L∞.
- **B.** Keep the current model. It fails the converged 1.5% gate, so it needs an ADR that re-specifies the Case-2B gate. That is a threshold change, which I have not made.
- **C.** Further model work before deciding. Examples: spatial grading toward x = 0, causal or time-marching training, a smoothed but documented Dirichlet ramp.

**Decision (2026-12-15): A.** What was done:
- `experiments/pinn/outputs/Case-2B/` now holds the p = 1.5 checkpoint (`model.pt` SHA-256 `61c57249…`), and `configs.json` sets `t_sample_power: 1.5`.
- The previous model is archived in `candidates_task004F5/Case-2B_p1_previous_canonical/`.
- Re-evaluating the canonical checkpoint reproduces the candidate exactly:
  - εE 0.627 / 0.657 / 0.660% (Nt 101 / 201 / 401).
  - relL2 1.377%, held-out PDE MSE 4.34e-4.
  - Informational full-interval maximum: 5.88% (previously 24.19%).
- **Disclosed limitation (ungated):** stored energy runs 1.8% below the reference at 1000 s (8.8% at 10 s), and L∞ at t = 0 is 34.1 K. Both come from under-delivering the singular start-up wall flux in the first ~10 s.
- The ΔU-vs-reference diagnostic (`delta_u_vs_ref_max_rel` = 0.088) is persisted in `metrics.json` so this stays visible.
- Because the held-out residual is now 4.3e-4, the Case-2B-only held-out PDE relaxation (0.15 instead of 0.01, audit F-10) was removed. All five cases now meet the same 0.01 cap.

## 3. Controlled benchmarks (F-04, F-05, F-07; ADR-021)

### 3.1 Code changes

| Change | File |
|---|---|
| Telemetry runs in its own OS process (`_telemetry_proc.py`, no torch import), pinned to the last E-core (logical 31). CPU % = process-tree CPU time ÷ wall (100 = one core). GPU % = NVML busy %. It also records GPU temperature at start and peak, and mean SM clock | `src/thermosim/parallel/telemetry.py`, `_telemetry_proc.py` |
| Sequential baselines are pinned to the second P-core (logical 2) instead of CPU 0 | `training.py`, `prediction.py` |
| GPU training pins its dispatching process to the P-cores on hybrid CPUs, and restores affinity afterwards | `training.py` (`train_cuda_gpu`) |
| Training worker: one cold run then always ≥ 1 warm run (the old `repeats=1` case reused the cold run) | `_cli.py` |
| Training suite: 5 interleaved rounds, a fresh subprocess per mode per round, order rotated each round, 5 s cooldown | `benchmark.py` (`run_training_benchmark_suite`) |
| Statistics: median/median speedup with a bootstrap 95% CI; IQR and CV on every timing; `UNRELIABLE` flag when the baseline CV > 5%; power plan and AC state per workload; GPU temperature and clock per trial | `results.py`, `benchmark.py` |
| Step budgets: 1A 500 Adam steps, 2B 50 (per-step cost is constant) | `experiments/benchmarks/benchmark_configs.json` |

### 3.2 Results

Source: `experiments/benchmarks/outputs/benchmark_results.json`.

**Run conditions:**
- AC power, Windows **Balanced** plan (recorded; not changed, because that is a system setting).
- GPU 58–65 °C at trial start, SM clock about 2.4–2.6 GHz.

**Training: 5 interleaved rounds, median of 5 warm runs, speedup = median/median.**

| Case | Mode | ms/step | CV | Speedup | 95% CI | Efficiency | E2E speedup (incl. start-up) |
|---|---|---|---|---|---|---|---|
| 2B (50 steps) | seq (CPU 2) | 784.7 | 1.1% | 1.00 | — | — | 1.00 |
| 2B | DDP w4 | 206.8 | 0.8% | **3.79x** | [3.73, 3.84] | 95% | 2.10x (start-up 8.4 s) |
| 2B | DDP w8 | 147.9 | 1.3% | **5.30x** | [5.23, 5.45] | 66% | 2.23x (start-up 10.4 s) |
| 2B | CUDA GPU | 21.5 | 3.0% | **36.6x** | [35.0, 37.8] | — | 36.3x |
| 1A (500 steps) | seq (CPU 2) | 36.4 | **11.7%** ⚠ | 1.00 | — | — | 1.00 |
| 1A | DDP w4 | 14.7 | 1.6% | 2.48x | [2.40, 3.15] | 62% | 1.17x |
| 1A | DDP w8 | 14.8 | 1.0% | 2.45x | [2.41, 3.11] | 31% | 1.04x |
| 1A | CUDA GPU | 15.4 | 5.8% | 2.36x | [2.15, 3.00] | — | 2.36x |

⚠ The Case-1A baseline CV is above the 5% limit because of one outlier trial (23.1 s against about 18.1 s for the other four). Every Case-1A training speedup therefore carries the `UNRELIABLE` flag. The rule was not loosened after seeing the data. The medians are robust and the CIs show the spread.

**Prediction (n = 5 warm in one subprocess per mode; run 4, on the adopted Case-2B checkpoint, see §3.3).**

| Case | Mode | Compute (s) | CV | Speedup | 95% CI | E2E speedup |
|---|---|---|---|---|---|---|
| 1A (200k pts) | seq (CPU 2) | 0.1734 | 1.8% | 1.00 | — | 1.00 |
| 1A | thread w8 (P-cores) | 0.0359 | 6.0% | 4.82x | [4.65, 5.44] | 4.82x |
| 1A | thread w16 | 0.0310 | 5.9% | 5.59x | [5.03, 5.88] | 5.59x |
| 1A | mp w4 | 0.0564 | 8.2% | 3.07x | [2.78, 3.47] | 3.05x |
| 1A | mp w8 | 0.0348 | 11.0% | 4.98x | [4.46, 5.93] | 4.92x |
| 1A | CUDA GPU | 0.0027 | 0.7% | **63.3x** | [62.4, 65.2] | 43.2x |
| 2B (1M pts) | seq (CPU 2) | 2.2884 | 0.8% | 1.00 | — | 1.00 |
| 2B | thread w8 (P-cores) | 0.3641 | 4.3% | 6.29x | [5.86, 6.45] | 6.29x |
| 2B | thread w16 | 0.2923 | 2.5% | 7.83x | [7.47, 7.97] | 7.83x |
| 2B | mp w4 | 0.6281 | 1.1% | 3.64x | [3.61, 3.72] | 3.63x |
| 2B | mp w8 | 0.3741 | 0.5% | 6.12x | [6.07, 6.20] | 6.08x |
| 2B | CUDA GPU | 0.0267 | 0.2% | **85.7x** | [85.2, 86.8] | 75.6x |

Prediction parity against `seq_cpu`: max |Δθ| = 0 for CPU modes, 7.2e-7 (1A GPU) and 1.2e-6 (2B GPU).

Case-1A CPU-parallel prediction calls take 30–60 ms, and their speedups moved 10–15% between runs 3 and 4 (e.g. mp w8 5.92x → 4.98x) even though the baseline was stable. Treat them as about ±15%. Case-2B and all GPU figures agreed within 2% across runs.

**Comparison with the retracted Task 004F figures:**

| Claim | Task 004F | Now | Comment |
|---|---|---|---|
| 2B DDP w8 training | 9.53x / 6.17x | **5.30x** [5.23, 5.45] | The old baseline included a degraded 368 s trial |
| 2B DDP w4 training | 6.48x / 4.19x (>100% eff.) | **3.79x** (95%) | Efficiency now ≤ 100% |
| 2B GPU training | 56.38x / 36.47x | **36.6x** [35.0, 37.8] | GPU ms/step unchanged (24.1 → 21.5); the old median baseline was inflated |
| 1A GPU training | 0.88x (slower than one core) | **2.36x** (flagged baseline) | 109.5 → 15.4 ms/step. The 0.88x was a degraded session (audit F-05) |
| 1A DDP w4 training | 3.23x / "1.95x vs cold" | 2.48x (flagged baseline) | |
| 1A GPU prediction | 68.73x | 63.3x | The old baseline ran about 10% slow (telemetry thread on CPU 0) and was then pinned there |
| 2B GPU prediction | 96.88x | 85.7x | Same cause |

**Interpretation:**
- **2D Case-2B:** the RTX 5070 is clearly worthwhile: 36.6x training, 86x inference.
- **1D Case-1A:** the GPU is launch-bound. It is about 2.4x faster than one core and about equal to 4 DDP ranks; it is not slower.
- **DDP scaling:** 1D does not scale past 4 ranks (w4 ≈ w8). 2D reaches 95% efficiency at 4 ranks and 66% at 8.
- **Start-up cost:** DDP start-up (8–10 s) dominates end-to-end time at these short budgets. Its share shrinks at full step counts.
- **Accuracy columns:** training-row accuracy (e.g. Case-2B relL2 23.9% after 50 steps) is a parity check across modes, not an acceptance result (ADR-021). Every mode produced identical Case-2B accuracy.

### 3.3 Run log and re-measurement (for transparency)

**Run 1** (all workloads) is archived in `experiments/benchmarks/outputs/archive_task004F5_run1/`.
- Its Case-1A sequential *prediction* baseline was bimodal: four samples at about 0.40 s, one at 0.19 s (CV 27%, flagged).
- A standalone check found no harness cause: 24 runs on CPU 2, with and without a 0.5 s pre-spin, all fell at 0.171–0.181 s.
- So the slow samples were a passing machine-state effect.

**Re-measurement:**
- As the flag requires, prediction was re-measured. Run 2 gave a stable baseline (0.1735 s, CV 0.5%).
- That run showed NVML reading 0% GPU busy for 3–30 ms runs, an artifact of NVML's averaging window. GPU busy% is now marked unavailable for runs under 1 s.
- Run 3 repeated prediction with that fix. It agrees with run 2 within 2–4% on every speedup except Case-1A `thread_cpu_w8_pcore` (4.16x → 5.37x, CV about 10–13%; noisy at 32–42 ms per call).

Run 4 (the table above) re-measured prediction after the p = 1.5 Case-2B checkpoint was adopted, so the records reference the canonical checkpoint.

**Training rows:** these come from run 1 (5 interleaved rounds). Training was not re-run. That means the GPU busy % in the training rows was recorded before the < 1 s rule, but all training runs are ≥ 1 s, so the rule would not have changed them.

### 3.4 Not done / limits
- Benchmarks ran on the Balanced power plan, as found. Rerunning under High Performance needs your OK to change a system setting.
- CPU package temperature isn't available through psutil on Windows, so only GPU temperature and clock are recorded.
- Time to target accuracy was not measured. That is ADR-021 scope: per-step throughput with identical optimization work.
- Memory is still the summed RSS of the process tree (audit F-08: USS/private bytes; non-blocking).

## 5. Test status
- Full suite after adopting the p = 1.5 Case-2B checkpoint: **52 passed, 0 failed**.
- Since the previous run this includes the new test for graded sampling and the bootstrap CI, and the held-out PDE cap is tightened from 0.15 to 0.01 for Case-2B.
- With the previous p = 1 model, the two Case-2B converged-conservation tests failed (1.686% > 1.5%). That model is archived and is no longer canonical.

## 4. Corrections to earlier reports
A correction notice was added at the top of five reports. Their bodies are unchanged as the historical record:
- `TASK_004F_PARALLEL_BENCHMARK_REPORT.md`
- `TASK_004F_SCIENTIFIC_VALIDATION_REPORT.md`
- `TASK_004F_INDEPENDENT_REVIEW.md`
- `TASK_004F_COMPLIANCE_CLOSURE_REPORT.md`
- `TASK_004F_IMPLEMENTATION_REPORT.md`
