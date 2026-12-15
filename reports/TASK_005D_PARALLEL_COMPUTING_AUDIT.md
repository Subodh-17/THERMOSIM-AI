# TASK 005D — Parallel Computing & Benchmark Audit

**Date:** 2026-12-15  
**Source Modules Audited:** `src/thermosim/parallel/{prediction,training,benchmark,telemetry,config,results,_cli,_telemetry_proc}.py`  
**Verified Artifact Files:** `experiments/benchmarks/outputs/{prediction_benchmarks.csv,training_benchmarks.csv,benchmark_results.json}` (timestamps `2026-12-15 02:51 AM`, generated on promoted `67861bf81e55...` + `19023c61bb93...` checkpoints; earlier Task 004F/004F.5 runs preserved in `archive_task004F/` & `archive_task004F5_run1/`).

---

## 1. Audited Execution Modes

### A. Parallel Prediction (`src/thermosim/parallel/prediction.py`)
1. **`seq_cpu`**: Single-thread (`torch.set_num_threads(1)`), pinned on physical P-core `#2` (affinity restored cleanly afterward).
2. **`thread_cpu`**: `ThreadPoolExecutor` over contiguous disjoint slices (`_partition_ranges` verified by `verify_partition_coverage` with zero gaps/overlaps); forces `torch.set_num_threads(1)` + interop=1 to avoid thread oversubscription (`thread_cpu_w8_pcore` pinned to P-cores `[0,2,4,6,8,10,12,14]`; `thread_cpu_w16` unpinned).
3. **`mp_cpu`**: Windows `spawn` pool (`MPPredictionPool`) copying weights into shared memory (`share_memory_()`) once in `_mp_worker_init` instead of pickling tensors per task batch.
4. **`cuda_gpu`**: Batched GPU tensor evaluation (`cuda_gpu`) with strict `allow_tf32=False` and synchronized CUDA event timing.

*Live Spot Parity Verification (`Case-2B`, `54,621` pts executed in this session):* `seq_cpu=0.1358s`, `thread_cpu(w8)=0.0282s` (`max |dtheta| = 4.77e-7`), `mp_cpu(w4) compute=0.0898s` / `e2e=4.5723s` (`3.58e-7`), `cuda_gpu cold=0.1998s` (`8.05e-7`).

### B. Parallel Training (`src/thermosim/parallel/training.py`)
1. **`train_seq_cpu`**: P-core pinned sequential Adam cosine decay baseline (`float32`, `allow_tf32=False`).
2. **`train_ddp_cpu`**: Real `torch.distributed` Gloo multi-process DDP training over `mp.spawn` with exact sample-count loss weighting (`world_size * N_local / N_global`) on disjoint Sobol collocation partitions (`partition_collocation_batch`). Verified bit-identical initial weights (`init_weights_sha256` match) and identical gradients on uneven splits (`test_uneven_batch_sample_weighted_gradient_equivalence`).
3. **`train_cuda_gpu`**: Single-GPU CUDA SIMT parallel training on RTX 5070 with identical seeded CPU weight initialization (`clone`/transfer parity).

*Equivalent Workload Rule:* Per `benchmark_configs.json` (ADR-021), training speedups compare identical architectures, identical `adam_steps` (`500` for `Case-1A`, `50` for `Case-2B`), and `lbfgs_mode="never"` so sequential CPU vs DDP vs CUDA train strictly equivalent optimization graphs without incompatible L-BFGS serial divergence.

---

## 2. Benchmark Results (`experiments/benchmarks/outputs/`, ADR-021 Protocol)

**Methodology:** Isolated OS subprocesses (`_cli.py`), rotated 5-round interleaved ordering, warm-up + 5 warm repeats, `5.0 s` cooldown, out-of-process `50 ms` `psutil` + Win32 `nvml.dll` telemetry (`_telemetry_proc.py`), `n_boot=4000` 95% confidence intervals, `BASELINE_CV_LIMIT_PCT = 5.0%`.

### Prediction Speedups & Accuracy Parity

| Case (`model_type`) | Workload | Mode | Compute Median [s] | Warm CV [%] | Compute Speedup [95% CI] | E2E Median [s] | Max $\|\Delta\theta\|$ vs Seq | Peak RAM / VRAM Alloc [MB] |
|---|---|---|---:|---:|---|---:|---:|---:|
| `Case-1A` (`mlp`) | `200,000` pts | `seq_cpu` | `0.1774` | `0.83%` | `1.00x` `[0.99, 1.01]` | `0.1774` | `0.00e+00` | `612.3` / — |
| `Case-1A` (`mlp`) | `200,000` pts | `thread_cpu_w8_pcore` | `0.0361` | `7.58%` | `4.91x` `[4.82, 5.65]` | `0.0361` | `0.00e+00` | `675.7` / — |
| `Case-1A` (`mlp`) | `200,000` pts | `thread_cpu_w16` | `0.0374` | `8.31%` | `4.75x` `[4.20, 5.25]` | `0.0374` | `0.00e+00` | `631.8` / — |
| `Case-1A` (`mlp`) | `200,000` pts | `mp_cpu_w4` | `0.0523` | `1.53%` | `3.39x` `[3.34, 3.47]` | `0.0527` | `0.00e+00` | `2949.5` / — |
| `Case-1A` (`mlp`) | `200,000` pts | `mp_cpu_w8` | `0.0382` | `7.94%` | `4.65x` `[4.35, 5.28]` | `0.0388` | `0.00e+00` | `5211.8` / — |
| `Case-1A` (`mlp`) | `200,000` pts | `cuda_gpu` | `0.0027` | `0.67%` | **`64.89x`** `[63.95, 65.54]` | `0.0041` | `7.15e-07` | `870.6` / `132.0` |
| `Case-2B` (`step_lifted`) | `1,000,000` pts | `seq_cpu` | `2.3357` | `0.36%` | `1.00x` `[0.99, 1.01]` | `2.3357` | `0.00e+00` | `700.1` / — |
| `Case-2B` (`step_lifted`) | `1,000,000` pts | `thread_cpu_w8_pcore` | `0.3833` | `6.74%` | `6.09x` `[5.44, 6.44]` | `0.3833` | `0.00e+00` | `1463.0` / — |
| `Case-2B` (`step_lifted`) | `1,000,000` pts | `thread_cpu_w16` | `0.3167` | `1.73%` | **`7.38x`** `[7.30, 7.59]` | `0.3167` | `0.00e+00` | `1902.1` / — |
| `Case-2B` (`step_lifted`) | `1,000,000` pts | `mp_cpu_w4` | `0.6425` | `1.61%` | `3.64x` `[3.60, 3.74]` | `0.6446` | `0.00e+00` | `3313.7` / — |
| `Case-2B` (`step_lifted`) | `1,000,000` pts | `mp_cpu_w8` | `0.4233` | `4.75%` | `5.52x` `[5.28, 5.95]` | `0.4256` | `0.00e+00` | `5812.0` / — |
| `Case-2B` (`step_lifted`) | `1,000,000` pts | `cuda_gpu` | `0.0278` | `0.79%` | **`84.06x`** `[83.85, 85.58]` | `0.0321` | `1.01e-06` | `1061.2` / `568.0` |

### Training Speedups & Accuracy Parity

| Case (`model_type`) | Workload | Mode | Compute Median [s] | Warm CV [%] | Compute Speedup [95% CI] | E2E Median [s] | Max $\|\Delta\theta\|$ vs Seq | Peak RAM / VRAM Alloc [MB] |
|---|---|---|---:|---:|---|---:|---:|---:|
| `Case-1A` (`mlp`) | `4,864` pts, `500` steps | `train_seq_cpu` | `19.3019` | `0.80%` | `1.00x` `[0.99, 1.01]` | `19.3019` | `0.00e+00` | `811.9` / — |
| `Case-1A` (`mlp`) | `4,864` pts, `500` steps | `train_ddp_cpu_w4` | `8.4782` | `1.91%` | `2.28x` `[2.23, 2.36]` | `15.3551` | `1.67e-03` | `3721.7` / — |
| `Case-1A` (`mlp`) | `4,864` pts, `500` steps | `train_ddp_cpu_w8` | `9.7614` | `1.98%` | `1.98x` `[1.91, 2.01]` | `18.4640` | `8.00e-03` | `6805.5` / — |
| `Case-1A` (`mlp`) | `4,864` pts, `500` steps | `train_cuda_gpu` | `8.0809` | `0.88%` | `2.39x` `[2.35, 2.43]` | `8.0841` | `1.39e-03` | `1561.2` / `103.5` |
| `Case-2B` (`step_lifted`) | `19,456` pts, `50` steps | `train_seq_cpu` | `40.3164` | `0.91%` | `1.00x` `[0.99, 1.01]` | `40.3164` | `0.00e+00` | `1293.1` / — |
| `Case-2B` (`step_lifted`) | `19,456` pts, `50` steps | `train_ddp_cpu_w4` | `11.7537` | `0.67%` | **`3.43x`** `[3.37, 3.48]` | `18.7872` | `8.34e-07` | `4200.1` / — |
| `Case-2B` (`step_lifted`) | `19,456` pts, `50` steps | `train_ddp_cpu_w8` | `7.7811` | `1.31%` | **`5.18x`** `[5.05, 5.25]` | `16.5059` | `8.05e-07` | `7274.0` / — |
| `Case-2B` (`step_lifted`) | `19,456` pts, `50` steps | `train_cuda_gpu` | `2.0555` | `2.24%` | **`19.61x`** `[18.98, 20.15]` | `2.0620` | `1.07e-06` | `1597.7` / `566.0` |

---

## 3. Methodology Strengths & Disclosed Limitations
1. **Baseline Stability:** All 4 sequential baselines achieve warm CV `0.36%..0.91%` (`<< 5%` threshold), with zero `[UNRELIABLE]` flags.
2. **Process Spawn Cost:** Windows `spawn` overhead adds `~3.7–4.1 s` to `mp_cpu` E2E startup and `~7.0–8.7 s` to Gloo DDP startup (`e2e_median_s` excludes first-round process spawn via pooled persistent workers, whereas `e2e_cold_s` captures spawn latency transparently).
3. **Small-Workload Communication Bound:** On small 1D `Case-1A` (`4,864` pts), `ddp_w8` drops behind `ddp_w4` (`1.98x` vs `2.28x`) due to Gloo all-reduce latency exceeding per-step compute, and 500 Adam steps accumulate `<= 8.00e-3` `float32` parameter divergence while keeping `rel_l2` at `1.20%` vs `1.11%`. On 2D `Case-2B` (`19,456` pts), DDP scales cleanly (`3.43x` / `5.18x`) with `<= 1.07e-6` parity.
4. **Hardware Coupling:** Full CUDA speedups require an NVIDIA GPU (`RTX 5070` tested); `predict_seq_cpu` / `thread_cpu` / `mp_cpu` / `train_ddp_cpu` remain portable across standard multi-core CPUs.
