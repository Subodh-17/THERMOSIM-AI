# TASK 009 — Parallel Performance & Accuracy Preservation Audit

**Audit Date:** 2026-12-16  
**Audited Revision:** `97b2db5a78bf946031c79d0fd7e682f846c284e2` (`master`)  
**Primary Evidence Files:** [`experiments/benchmarks/outputs/benchmark_results.json`](file:///F:/wce%202027%20thermosim%20AI/experiments/benchmarks/outputs/benchmark_results.json), [`prediction_benchmarks.csv`](file:///F:/wce%202027%20thermosim%20AI/experiments/benchmarks/outputs/prediction_benchmarks.csv), [`training_benchmarks.csv`](file:///F:/wce%202027%20thermosim%20AI/experiments/benchmarks/outputs/training_benchmarks.csv), [`benchmark_configs.json`](file:///F:/wce%202027%20thermosim%20AI/experiments/benchmarks/benchmark_configs.json)  
**Fresh Live Test Confirmation (`97b2db5`):** `tests/test_parallel/` and `tests/test_pinn/test_step_lifted_integration.py` passed inside the `216`-test full suite (`216 passed in 1281.16s`). *(Formal multi-round subprocess CSV timings below were recorded at benchmark generation time `2026-12-15` on unchanged `67861bf81e55...` / `19023c61bb93...` checkpoints and `src/thermosim/parallel/`, whose code was untouched in Packages 4–8.)*

---

## 1. Benchmark Methodology & Comparability Rules

1. **Subprocess Isolation & Telemetry:** Benchmarks run in fresh OS subprocesses (`src/thermosim/parallel/_cli.py`) over `5` interleaved rotated rounds (`warmup + 5` prediction repeats, `1` warm training run per round, `5.0 s` cooldown), with `50 ms` out-of-process `psutil` + Win32 `nvml.dll` telemetry (`_telemetry_proc.py`) and `n_boot=4000` bootstrap `95%` confidence intervals (`BASELINE_CV_LIMIT_PCT = 5.0%`).
2. **Compute-Only vs End-to-End Separation:** `compute_median_s` excludes one-time Windows `spawn` pool/DDP initialization (`startup_elapsed_s`) and cold CUDA context initialization; `e2e_cold_s` includes process startup + cold compute, while `e2e_median_s` includes host-device transfer/collection across warm invocations. **These columns are reported separately below and never conflated.**
3. **Training Equivalence Constraint:** `training_benchmarks.csv` benchmarks equivalent Adam optimization (`500` steps on `Case-1A`, `50` steps on `Case-2B`, `lbfgs_mode="never"`) so sequential CPU, Gloo CPU DDP (`world_size * N_local / N_global` sample-count weighting), and single-GPU CUDA optimize identical computational graphs. Production L-BFGS fine-tuning remains sequential single-device and is outside DDP acceleration.

---

## 2. Prediction Benchmarks (`prediction_benchmarks.csv`)

### A. 1D `Case-1A` (`HeatPINN`, `200,000` points)

| Mode | Workers | Startup [s] | Compute Median [s] | E2E Median [s] | E2E Cold [s] | Warm CV | Compute Speedup [95% CI] | E2E Median Speedup | Peak RAM / VRAM [MB] | Max $\|\Delta\theta\|$ vs Seq |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| `seq_cpu` (P-core 2) | 1 | `0.000` | `0.1774` | `0.1774` | `0.1792` | `0.83%` | `1.00x` `[0.99, 1.01]` | `1.00x` | `612.3` / `—` | `0.00e+00` |
| `thread_cpu_w8_pcore` | 8 | `0.000` | `0.0361` | `0.0361` | `0.0418` | `7.58%` | `4.91x` `[4.82, 5.65]` | `4.91x` | `675.7` / `—` | `0.00e+00` |
| `thread_cpu_w16` | 16 | `0.000` | `0.0374` | `0.0374` | `0.0379` | `8.31%` | `4.75x` `[4.20, 5.25]` | `4.75x` | `631.8` / `—` | `0.00e+00` |
| `mp_cpu_w4` | 4 | `3.746` | `0.0523` | `0.0527` | `3.8021` | `1.53%` | `3.39x` `[3.34, 3.47]` | `3.37x` | `2,949.5` / `—` | `0.00e+00` |
| `mp_cpu_w8` | 8 | `4.132` | `0.0382` | `0.0388` | `4.1643` | `7.94%` | `4.65x` `[4.35, 5.28]` | `4.57x` | `5,211.8` / `—` | `0.00e+00` |
| `cuda_gpu` (RTX 5070) | 1 | `0.000` | `0.0027` | `0.0041` | `0.0987` | `0.67%` | **`64.89x`** `[63.95, 65.54]` | **`43.64x`** | `870.6` / `132.0` | `7.15e-07` |

### B. 2D `Case-2B` (`StepLiftedHeatPINN`, `1,000,000` points)

| Mode | Workers | Startup [s] | Compute Median [s] | E2E Median [s] | E2E Cold [s] | Warm CV | Compute Speedup [95% CI] | E2E Median Speedup | Peak RAM / VRAM [MB] | Max $\|\Delta\theta\|$ vs Seq |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| `seq_cpu` (P-core 2) | 1 | `0.000` | `2.3357` | `2.3357` | `2.3448` | `0.36%` | `1.00x` `[0.99, 1.01]` | `1.00x` | `700.1` / `—` | `0.00e+00` |
| `thread_cpu_w8_pcore` | 8 | `0.000` | `0.3833` | `0.3833` | `0.3951` | `6.74%` | `6.09x` `[5.44, 6.44]` | `6.09x` | `1,463.0` / `—` | `0.00e+00` |
| `thread_cpu_w16` | 16 | `0.000` | `0.3167` | `0.3167` | `0.3229` | `1.73%` | **`7.38x`** `[7.30, 7.59]` | **`7.38x`** | `1,902.1` / `—` | `0.00e+00` |
| `mp_cpu_w4` | 4 | `3.789` | `0.6425` | `0.6446` | `4.4814` | `1.61%` | `3.64x` `[3.60, 3.74]` | `3.62x` | `3,313.7` / `—` | `0.00e+00` |
| `mp_cpu_w8` | 8 | `4.123` | `0.4233` | `0.4256` | `4.7583` | `4.75%` | `5.52x` `[5.28, 5.95]` | `5.49x` | `5,812.0` / `—` | `0.00e+00` |
| `cuda_gpu` (RTX 5070) | 1 | `0.000` | `0.0278` | `0.0321` | `0.2278` | `0.79%` | **`84.06x`** `[83.85, 85.58]` | **`72.83x`** | `1,061.2` / `568.0` | `1.01e-06` |

*(Accuracy parity across all `Case-1A` modes: `rel_L2(dT) = 0.1998%`, `eps_E = 0.6969%`; across all `Case-2B` modes: `rel_L2(dT) = 0.3052%`, post-step `eps_E = 0.3984%`.)*

---

## 3. Training Benchmarks (`training_benchmarks.csv`, Adam Stage Only)

| Case (Collocation Pts, Steps) | Mode | Spawn Startup [s] | Compute Median [s] | E2E Median [s] | E2E Cold [s] | Warm CV | Compute Speedup [95% CI] | E2E Median Speedup | Peak RAM / VRAM [MB] | Mean CPU / GPU Util | Max $\|\Delta\theta\|$ vs Seq | Rel $L_2(\Delta T)$ |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `Case-1A` (`4,864`, `500`) | `train_seq_cpu` | `0.000` | `19.3019` | `19.3019` | `19.5604` | `0.80%` | `1.00x` `[0.99, 1.01]` | `1.00x` | `811.9` / `—` | `97.2%` / `—` | `0.00e+00` | `1.109%` |
| `Case-1A` (`4,864`, `500`) | `train_ddp_cpu_w4` | `6.877` | `8.4782` | `15.3551` | `15.2071` | `1.91%` | `2.28x` `[2.23, 2.36]` | `1.26x` | `3,721.7` / `—` | `329.0%` / `—` | `1.67e-03` | `1.129%` |
| `Case-1A` (`4,864`, `500`) | `train_ddp_cpu_w8` | `8.627` | `9.7614` | `18.4640` | `18.4550` | `1.98%` | `1.98x` `[1.91, 2.01]` | `1.05x` | `6,805.5` / `—` | `530.2%` / `—` | `8.00e-03` | `1.201%` |
| `Case-1A` (`4,864`, `500`) | `train_cuda_gpu` | `0.003` | `8.0809` | `8.0841` | `10.3836` | `0.88%` | **`2.39x`** `[2.35, 2.43]` | **`2.39x`** | `1,561.2` / `103.5` | `97.9%` / `11.9%` | `1.39e-03` | `1.125%` |
| `Case-2B` (`19,456`, `50`) | `train_seq_cpu` | `0.000` | `40.3164` | `40.3164` | `40.8127` | `0.91%` | `1.00x` `[0.99, 1.01]` | `1.00x` | `1,293.1` / `—` | `96.3%` / `—` | `0.00e+00` | `21.054%` *(50 steps)* |
| `Case-2B` (`19,456`, `50`) | `train_ddp_cpu_w4` | `7.030` | `11.7537` | `18.7872` | `18.9615` | `0.67%` | **`3.43x`** `[3.37, 3.48]` | `2.15x` | `4,200.1` / `—` | `344.7%` / `—` | `8.34e-07` | `21.054%` *(50 steps)* |
| `Case-2B` (`19,456`, `50`) | `train_ddp_cpu_w8` | `8.725` | `7.7811` | `16.5059` | `16.4348` | `1.31%` | **`5.18x`** `[5.05, 5.25]` | `2.44x` | `7,274.0` / `—` | `588.5%` / `—` | `8.05e-07` | `21.054%` *(50 steps)* |
| `Case-2B` (`19,456`, `50`) | `train_cuda_gpu` | `0.006` | `2.0555` | `2.0620` | `4.1981` | `2.24%` | **`19.61x`** `[18.98, 20.15]` | **`19.55x`** | `1,597.7` / `566.0` | `96.0%` / `32.9%` | `1.07e-06` | `21.054%` *(50 steps)* |

---

## 4. Key Analytical Observations & Disclosed Limitations

1. **Warm vs Cold Startup Distinction:** For short inference workloads (`Case-1A`, `Case-2B`), Windows `mp_cpu` process spawning (`3.75–4.13 s`) makes single-shot cold E2E `mp_cpu` **slower** than `seq_cpu` (`4.76 s` vs `2.34 s` on `Case-2B`). Pooled warm reuse recovers `3.62x–5.49x` E2E speedup, while `thread_cpu` and `cuda_gpu` avoid multi-process spawn overhead completely.
2. **Communication & Kernel-Launch Scaling Bounds:** On small 1D `Case-1A` (`4,864` pts), Gloo DDP `w8` degrades relative to `w4` (`1.98x` vs `2.28x`) and consumes `6.81 GB` RAM, while CUDA training reaches only `2.39x` (`11.9%` GPU utilization) due to small-batch kernel launch overhead. On larger 2D `Case-2B` (`19,456` pts), both Gloo DDP (`3.43x` / `5.18x`) and CUDA (`19.61x`) scale substantially.
3. **Interactive UI `BenchmarkLab` vs Offline Subprocess Benchmarks:** The frontend `BenchmarkLab` tab executes live in-backend prediction benchmarks across `seq_cpu`, `thread_cpu`, and `cuda_gpu` cleanly, while multi-worker `mp_cpu` and multi-process Gloo DDP training benchmarks remain CLI-only (`run_parallel_benchmarks.py`) so web request threads never spawn nested PyTorch distributed process groups.
4. **Domain Decomposition Not Implemented:** Parallel training uses sample-level Gloo DDP, not subdomain-split multi-PINN XPINN/cPINN (`PS3-3.3-GH-01`).
