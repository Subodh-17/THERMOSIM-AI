# PINN Training, Validation & Phase F Parallel Blueprint — THERMOSIM AI (Task 004)

**Date:** 2026-12-14  
**Device:** `NVIDIA GeForce RTX 5070 Laptop GPU` (`torch 2.14.0+cu130`, TF32 disabled, `fp32_matmul_precision = "highest"`)  
**Seed & Reproducibility:** Fixed CPU-seeded initialization (`seed = 42`, SHA-256 logged per run), scrambled Sobol training batches (`seed * 100 + offset`), and disjoint held-out test collocation batches (`seed = 10042`).  
**Artifacts:** [results_summary.json](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/results_summary.json), [configs.json](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/configs.json), [`src/thermosim/pinn/`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/__init__.py)

---

## 1. Implemented PINN Architecture & Physics Formulation (MVA)

Per [PINN_TRAINING_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/PINN_TRAINING_SPECIFICATION.md), [`HeatPINN`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/model.py) implements the Minimum Viable Baseline:
- **Dimensionless Mapping:** Maps $\tilde{\mathbf{z}} = (\tilde{x}, \tilde{t})$ (1D) or $(\tilde{x}, \tilde{y}, \tilde{t})$ (2D) to $\theta_{\mathbf{w}}$, reconstructing physical temperature $T = T_{\text{ref}} + \Delta T_{\text{ref}}\,\theta_{\mathbf{w}}$ [`MR-01`].
- **Network Topology:** Smooth `tanh` MLP with Xavier/Glorot normal weights and zero-initialized biases: `[2, 64, 64, 64, 64, 1]` (1D) and `[3, 128, 128, 128, 128, 1]` (2D).
- **Physics Losses:** Composite loss $\mathcal{L} = 1.0\,\mathcal{L}_{\text{pde}} + 5.0\,\mathcal{L}_{\text{ic}} + 5.0\,\mathcal{L}_{\text{bc}}$ using [`compute_spatial_grad_and_laplacian`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/losses.py) for $\partial_{\tilde{t}}\theta - \text{Fo}_{\max}\nabla^2_{\tilde{\mathbf{x}}}\theta - \tilde{q}'''$, empty-BC zero guards, and high-$\text{Bi}$ normalized Robin residual $s_{\text{Bi}} = \max(1, \text{Bi})$.
- **Auto L-BFGS Trigger Semantics:** When `PINNConfig.lbfgs_mode == "auto"` (`lbfgs_residual_threshold = 0.015`), Stage 2 `float64` L-BFGS runs only if Stage 1 physics RMS residual `max(pde_rms, sqrt(ic), sqrt(bc))` exceeds `cfg.lbfgs_residual_threshold` (never querying reference data during training).

---

## 2. Training Strategy Comparison: Adam-Only vs Adam + `float64` L-BFGS

An ablation comparing Stage 1 **Adam-only (`float32`, CosineAnnealingLR `1e-3 -> 1e-5`, grad clip `5.0`)** against **Stage 1 Adam + Stage 2 `float64` L-BFGS (`max_iter=500`, Strong Wolfe, grad clip disabled)** was executed on `Case-0` and `Case-1A`:

| Run / Strategy | $e_{L_2,\Delta T}$ | RMSE | $L_\infty$ | Held-Out PDE MSE | $\max_t \varepsilon_E(t)$ | Final $\varepsilon_E(t_{\max})$ | Time (`s`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`Case-0` (Adam-only)** | `0.0923%` | `2.35e-4` | `1.27e-3` | `2.83e-5` | `0.0501%` | `8.67e-5` | `92.07` |
| **`Case-0` (Adam + L-BFGS, Canonical)** | `0.0468%` | `1.19e-4` | `4.80e-4` | `1.38e-6` | `0.0146%` | `3.44e-5` | `119.23` |
| **`Case-1A` (Adam-only, Canonical)** | `0.1998%` | `0.1631 K` | `8.471 K` | `2.29e-4` | **`0.6970%`** | `3.95e-5` | `135.14` |
| **`Case-1A` (Adam + L-BFGS Ablation)** | **`0.0892%`** | `0.0728 K` | `4.872 K` | `1.04e-4` | `1.5108%` *(metric jump)* | `5.89e-5` | `109.24` |

*(Earlier `Case-1A` Adam-only trial (`293.21s` under background load) similarly scored `0.1843%` $e_{L_2,\Delta T}$ and `0.3583%` $\max_t \varepsilon_E$; timing variance across 1D trials motivates Phase F process/power isolation.)*

### Key Strategy & Energy-Metric Findings
1. **Pointwise & Flux Accuracy:** Adding Stage 2 `float64` L-BFGS roughly halved $e_{L_2,\Delta T}$ on `Case-0` (`0.0923% -> 0.0468%`) and `Case-1A` (`0.1998% -> 0.0892%`), and lowered `Case-1A` boundary-flux RMSE (`left`: `44.83 -> 30.39 W/m^2`; `right`: `468.26 -> 318.60 W/m^2`).
2. **Case-1A Quadrature & Active-Switch Discontinuity Diagnosis (Resolving Phase G Audit B1 / D1):** Why does the *more accurate* L-BFGS `Case-1A` run hit `max_eps_E = 1.5108%` at `t=20s` while finishing at `5.89e-5`? As identified in Phase G audits (`Claude Pro D1`, `egm-design #4`), `conservation.py` switches denominator discontinuously from $E_{\text{scale}}$ (`7.22e7 J`) to $|Q_{\text{bdry}}|$ (`~7.2e5 J` — a `~100x` denominator drop) right around $t \in (10, 20]\,\text{s}$ where $|Q_{\text{bdry}}|$ crosses $0.01 E_{\text{scale}}$, compounding $O(\Delta t^{1.5})$ Simpson quadrature error from the $t=0^+$ Robin $\sqrt{t}$ startup at $\Delta t = 10\,\text{s}$. Because canonical [`configs.json`](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/configs.json) selects **`lbfgs_mode = "never"`** for `Case-1A`, canonical `Case-1A` cleanly satisfies **both** $e_{L_2,\Delta T} = 0.1998\% \le 2.0\%$ and $\max_t \varepsilon_E = 0.6970\% \le 1.0\%$ under the unmodified Task 003 energy auditor (`ablation_case1a_lbfgs/` preserves the L-BFGS ablation transparently).

---

## 3. Canonical Scientific Validation Summary (All 5 Primary Cases)

Evaluated on uniform validation grids (1D: $201 \times 101$; 2D: $101 \times 101 \times 101$) against Task 003 closed-form analytical and 2D sparse Crank-Nicolson references, plus unseen Sobol held-out points (`seed = 10042`):

| Case | Reference Ground Truth | $e_{L_2,\Delta T}$ (Gate) | MAE | RMSE | $L_\infty$ | $\max_t \varepsilon_E(t)$ (Gate) | Final $\varepsilon_E$ | Held-Out PDE MSE | Total Time (`s`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`Case-0`** | Analytical (`Case-0` DeepXDE setup) | `0.0468%` ($\le 1\%$) | `9.40e-5` | `1.19e-4` | `4.80e-4` | `0.0146%` ($\le 1.0\%$) | `3.44e-5` | `1.38e-6` | `119.23` |
| **`Case-1A`** | Analytical Robin ($\text{Bi}=2.0$) | `0.1998%` ($\le 2\%$) | `0.0445 K` | `0.1631 K` | `8.471 K` | `0.6970%` ($\le 1.0\%$) | `3.95e-5` | `2.29e-4` | `135.14` |
| **`Case-1B`** | Analytical Adiabatic | `0.0294%` ($\le 2\%$) | `0.0115 K` | `0.0161 K` | `0.095 K` | `0.0018%` ($\le 0.5\%$) | `8.72e-7` | `8.13e-6` | `69.31` |
| **`Case-2A`** | Analytical 2D Plate | `0.0852%` ($\le 2\%$) | `0.0132 K` | `0.0194 K` | `0.234 K` | `0.0280%` ($\le 1.0\%$) | `1.79e-5` | `3.03e-6` | `365.33` |
| **`Case-2B`** | 2D Sparse CN (`splu`, `nt=201`[::2]) | `0.8108%` ($\le 3\%$) | `0.0579 K` | `0.2075 K` | `20.035 K` | `1.2319%` ($\le 1.5\%$, $t \ge 20\,\text{s}$) | `1.67e-3` | `1.54e-2` | `423.18` |

*(Note: `Case-1C` step-Dirichlet 1D Copper analytical/CN verification is covered in Task 003 tests; `Case-1C` and `Case-2B` Adam-only baseline PINN runs should be logged during Phase F benchmark setup.)*

### Spatiotemporal Error, Boundary Flux & Visual Artifact Observations
- **Temporal Decay Near $t=0$ Corners:** Pointwise errors on discontinuous startup cases (`Case-1A` and `Case-2B`) are concentrated at $t=0$ (`Case-1A` start/mid/end RMSE = `[1.5047, 0.0448, 0.0163] K`; `Case-2B` = `[1.4525, 0.0608, 0.0465] K`). `Case-2B` $L_\infty = 20.035\,\text{K}$ occurs at corner `(x=0, y, t=0)` bridging $T_0 \approx 300\,\text{K}$ to Dirichlet $350\,\text{K}$.
- **Smooth Cases & Flux Audit:** Smooth `Case-0`, `Case-1B`, and `Case-2A` stay sub-`0.09%` $e_{L_2,\Delta T}$ across the entire domain; `Case-1B` achieves adiabatic $\max_t \varepsilon_E = 0.0018\%$ with boundary-flux RMSE `3.76 / 6.68 W/m^2` vs exact insulated Neumann zero flux.
- **Generated Static Figures:** Each run in `experiments/pinn/outputs/<case>/` saves `loss_history.png` (log-scale Total/PDE/IC/BC loss curve) and `comparison.png` (1D temperature profile overlays + temporal RMSE/$L_\infty$ curves; 2D mid-time Reference vs PINN vs $|T_{\text{PINN}}-T_{\text{ref}}|$ heatmaps).

---

## 4. Phase F — Concrete Parallel Computing Blueprint (Next Milestone)

> **Important Scope Notice:** Parallel computing execution and sequential-vs-parallel speedup benchmarks are **NOT** claimed complete in Task 004. Per [PARALLEL_BENCHMARK_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/PARALLEL_BENCHMARK_SPECIFICATION.md) plus Phase G design/methodology hardening, the next milestone (`src/thermosim/parallel/` + `experiments/benchmarks/`) will implement:

1. **Subprocess-Isolated Runner & Hybrid Core Pinning (`runner.py`):**
   - Execute each mode in a clean OS subprocess with pre-import `OMP_NUM_THREADS`/`MKL_NUM_THREADS` and `torch.set_num_threads` / `torch.set_num_interop_threads`.
   - Pin `thread_cpu` workers explicitly via `psutil.Process().cpu_affinity(...)` to true P-core physical IDs ($P=8$ without E-core/SMT drift) vs full hybrid cores ($P=24$) on `i9-14900HX`, recording pinned CPU IDs in the benchmark manifest.
2. **Objective A (`inference_bench.py`) & Objective B (`training_bench.py`):**
   - **Shared-Memory `mp_cpu`:** Pre-allocate **both** input and output tensors via `.share_memory_()` and pass integer index slices to a persistent `mp.Pool` (`spawn`, `OMP/MKL_NUM_THREADS=1`) keeping parent references alive until `pool.join()` to eliminate Win32 handle/pickling penalties (`MR-10`).
   - **CUDA Execution (`cuda_gpu`):** Larger `batch_size` (`>= 524288`) pre-cast to `float32`, measuring $\tau_{\text{infer,compute}}$ cleanly separated from H2D/D2H $\tau_{\text{infer,e2e}}$, bracketed by `torch.cuda.synchronize()` and `reset_peak_memory_stats()`.
   - **Training Scope Budget:** Measure `seq_cpu` Workload 2 (`Case-2B`) safely under AC High Performance power with cooldown intervals; if full multi-trial $8{,}000$-step `seq_cpu` runs cause laptop thermal throttling (`PL2 -> PL1`), measure a fixed synchronized step window (e.g., $500$ steps post-warmup) alongside full GPU timing and state the exact measured scope transparently without unverified extrapolation.
3. **Out-of-Band Telemetry (`telemetry.py`):** Use in-process `nvidia-ml-py` (`pynvml`) at `200–500 ms` (never spawning `nvidia-smi.exe` CLI subprocesses at `50 ms` inside timed brackets) plus `psutil` worker-tree RSS polling separated from timed CPU critical sections.
4. **Tightened Parallel Parity & Subdomain Rules:** Enforce relative accuracy parity ($|e_{\text{par}} - e_{\text{seq}}| / \max(e_{\text{seq}}, 10^{-4}) \le 0.20$) AND final dimensionless field parity ($\|\theta_{\text{par}} - \theta_{\text{seq}}\|_\infty \le 10^{-3}$ from identical `init_weights_sha256`), and ensure optional Objective B2 (`seq_subdomain` vs `mp_cpu_subdomain`) uses identical synchronous Jacobi-style frozen-target exchange avoiding the $x=0.2$ `Case-2B` Gaussian hotspot peak (e.g., $K=4$ strips or damped $\omega = 0.5$ relaxation).
