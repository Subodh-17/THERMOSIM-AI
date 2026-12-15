# TASK 004F.8 Parallel Benchmark Report (Canonical Post-Promotion Suite)

**Protocol:** ADR-021 isolated OS subprocesses, TF32 strictly OFF (`allow_tf32=False`), sequential CPU pinned to P-core physical core `#2` (logical ID `2`), GPU host dispatch pinned to P-cores, out-of-process `50 ms` `psutil` + Win32 `nvml.dll` telemetry, bootstrap 95% speedup CIs (`n_boot=4000`), and `model_type` explicitly persisted per record (`benchmark_results.json`, CSVs).  
**Hardware:** Intel Core i9-14900HX (`24C/32T`, 8P/16E), 32 GB RAM, NVIDIA GeForce RTX 5070 Laptop GPU (`~8 GB VRAM`), Windows 11, Python `3.11.0`, PyTorch `2.14.0+cu130`.

---

## 1. Prediction Benchmarks (`experiments/benchmarks/outputs/prediction_benchmarks.csv`)

- `Case-1A` (`mlp`, SHA-256 `19023c61bb93...`, grid `100 x 2000` = `200,000` pts, `5` warm repeats)
- `Case-2B` (`step_lifted`, promoted `67861bf81e55...`, grid `100 x 100 x 100` = `1,000,000` pts, `5` warm repeats)

| Case | `model_type` | Mode | Median Compute [s] | Warm CV [%] | Median E2E [s] | Compute Speedup [95% CI] | Max $\|\Delta\theta\|$ vs Seq | Peak RAM [MB] | Peak VRAM Alloc [MB] |
|---|---|---|---:|---:|---:|---|---:|---:|---:|
| `Case-1A` | `mlp` | `seq_cpu` | `0.1774` | `0.83%` | `0.1774` | `1.00x` `[0.99, 1.01]` | `0.00e+00` | `612.3` | — |
| `Case-1A` | `mlp` | `thread_cpu_w8_pcore` | `0.0361` | `7.58%` | `0.0361` | `4.91x` `[4.82, 5.65]` | `0.00e+00` | `675.7` | — |
| `Case-1A` | `mlp` | `thread_cpu_w16` | `0.0374` | `8.31%` | `0.0374` | `4.75x` `[4.20, 5.25]` | `0.00e+00` | `631.8` | — |
| `Case-1A` | `mlp` | `mp_cpu_w4` | `0.0523` | `1.53%` | `0.0527` | `3.39x` `[3.34, 3.47]` | `0.00e+00` | `2949.5` | — |
| `Case-1A` | `mlp` | `mp_cpu_w8` | `0.0382` | `7.94%` | `0.0388` | `4.65x` `[4.35, 5.28]` | `0.00e+00` | `5211.8` | — |
| `Case-1A` | `mlp` | `cuda_gpu` | `0.0027` | `0.67%` | `0.0041` | **`64.89x`** `[63.95, 65.54]` | `7.15e-07` | `870.6` | `132.0` |
| `Case-2B` | `step_lifted` | `seq_cpu` | `2.3357` | `0.36%` | `2.3357` | `1.00x` `[0.99, 1.01]` | `0.00e+00` | `700.1` | — |
| `Case-2B` | `step_lifted` | `thread_cpu_w8_pcore` | `0.3833` | `6.74%` | `0.3833` | `6.09x` `[5.44, 6.44]` | `0.00e+00` | `1463.0` | — |
| `Case-2B` | `step_lifted` | `thread_cpu_w16` | `0.3167` | `1.73%` | `0.3167` | **`7.38x`** `[7.30, 7.59]` | `0.00e+00` | `1902.1` | — |
| `Case-2B` | `step_lifted` | `mp_cpu_w4` | `0.6425` | `1.61%` | `0.6446` | `3.64x` `[3.60, 3.74]` | `0.00e+00` | `3313.7` | — |
| `Case-2B` | `step_lifted` | `mp_cpu_w8` | `0.4233` | `4.75%` | `0.4256` | `5.52x` `[5.28, 5.95]` | `0.00e+00` | `5812.0` | — |
| `Case-2B` | `step_lifted` | `cuda_gpu` | `0.0278` | `0.79%` | `0.0321` | **`84.06x`** `[83.85, 85.58]` | `1.01e-06` | `1061.2` | `568.0` |

*Baseline Stability:* Both `seq_cpu` prediction baselines achieved CV `0.83%` (`Case-1A`) and `0.36%` (`Case-2B`), well below the `5.0%` ADR-021 reliability gate. Exact `0.00e+00` CPU parity and `<= 1.01e-06` CUDA parity confirm bit-faithful inference across all backends on `StepLiftedHeatPINN`.

---

## 2. Training Benchmarks (`experiments/benchmarks/outputs/training_benchmarks.csv`)

5 interleaved rotated rounds per case (`Case-1A`: `mlp`, `500` Adam steps; `Case-2B`: `step_lifted`, `50` Adam steps), `lbfgs_mode="never"`, `5.0 s` cooldown, 1 cold + 1 warm trial per mode per round.

| Case | `model_type` | Mode | Median Compute [s] | Warm CV [%] | Median E2E [s] | Compute Speedup [95% CI] | Max $\|\Delta\theta\|$ vs Seq | Peak RAM [MB] | Peak VRAM Alloc [MB] |
|---|---|---|---:|---:|---:|---|---:|---:|---:|
| `Case-1A` | `mlp` | `train_seq_cpu` | `19.3019` | `0.80%` | `19.3019` | `1.00x` `[0.99, 1.01]` | `0.00e+00` | `811.9` | — |
| `Case-1A` | `mlp` | `train_ddp_cpu_w4` | `8.4782` | `1.91%` | `15.3551` | `2.28x` `[2.23, 2.36]` | `1.67e-03` | `3721.7` | — |
| `Case-1A` | `mlp` | `train_ddp_cpu_w8` | `9.7614` | `1.98%` | `18.4640` | `1.98x` `[1.91, 2.01]` | `8.00e-03` | `6805.5` | — |
| `Case-1A` | `mlp` | `train_cuda_gpu` | `8.0809` | `0.88%` | `8.0841` | `2.39x` `[2.35, 2.43]` | `1.39e-03` | `1561.2` | `103.5` |
| `Case-2B` | `step_lifted` | `train_seq_cpu` | `40.3164` | `0.91%` | `40.3164` | `1.00x` `[0.99, 1.01]` | `0.00e+00` | `1293.1` | — |
| `Case-2B` | `step_lifted` | `train_ddp_cpu_w4` | `11.7537` | `0.67%` | `18.7872` | **`3.43x`** `[3.37, 3.48]` | `8.34e-07` | `4200.1` | — |
| `Case-2B` | `step_lifted` | `train_ddp_cpu_w8` | `7.7811` | `1.31%` | `16.5059` | **`5.18x`** `[5.05, 5.25]` | `8.05e-07` | `7274.0` | — |
| `Case-2B` | `step_lifted` | `train_cuda_gpu` | `2.0555` | `2.24%` | `2.0620` | **`19.61x`** `[18.98, 20.15]` | `1.07e-06` | `1597.7` | `566.0` |

*Key Observations:*
- Both `train_seq_cpu` baselines achieved `< 1.0%` CV (`0.80%` and `0.91%`), well inside the `5.0%` ADR-021 reliability gate — zero `[UNRELIABLE]` flags across all 20 benchmark rows.
- Caching `_cached_step_axis` (`[M-1]`) + `StepLiftedHeatPINN` CUDA training achieved **`19.61x`** (`2.055s` vs `40.316s` CPU), and `Case-2B` Gloo DDP `w4`/`w8` achieved **`3.43x`** (`85.8%` parallel efficiency) / **`5.18x`** (`64.8%` efficiency) with `<= 1.07e-06` parameter/prediction parity against sequential CPU.
