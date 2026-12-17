# TASK 022 — Reproducible Parallel Computing Benchmark Report

**Evidence Source:** [`reports/task022_evidence/scientific_and_parallel_verification.json`](file:///f:/wce%202027%20thermosim%20AI/reports/task022_evidence/scientific_and_parallel_verification.json)  
**Benchmark Case & Volume:** `Case-2A` (`HeatPINN`, `101×101×101 = 1,030,301` spatiotemporal query points, `float32`, `repeats=3`)  
**Environment Conditions:** `power_plan=Balanced`, `on_ac_power=true`, `allow_tf32=false`, `NVIDIA GeForce RTX 5070 Laptop GPU`, `PyTorch 2.14.0+cu130` (`24P / 32T` CPU).

---

## 1. Multi-Repeat Inference Benchmark (`1,030,301` Points)

| Backend | Workers / Config | Compute Median [s] | CV | E2E Median [s] | Transfer [s] | Compute Speedup (95% CI) | Efficiency | CPU Mean / Max [%] | Peak RAM [MiB] | Peak VRAM Alloc / Res [MiB] | Numerical Parity vs `seq_cpu` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`seq_cpu`** | `1` thread, core `[2]` | `2.4702 s` | `1.09%` | `2.4702 s` | `—` | `1.00×` (baseline) | `100.0%` | `94.78%` / `113.04%` | `707.00` | `0 / 0` | Baseline (`Rel L2 = 0.0008521`) |
| **`thread_cpu_w8_pcore`** | `8` workers, P-cores `[0,2,4,6,8,10,12,14]` | `0.3839 s` | `0.85%` | `0.3839 s` | `—` | **`6.43×`** (`[6.32, 6.57]`) | `80.44%` | `671.13%` / `774.51%` | `1427.29` | `0 / 0` | `max |Δθ| = 1.639e-7` |
| **`cuda_gpu`** | `RTX 5070 Laptop GPU`, batch `524,288` | `0.02765 s` | `0.32%` | `0.03126 s` | `0.00368 s` | **`89.32×`** (`[88.14, 90.65]`), E2E **`79.02×`** | `—` | `58.89%` / `—` | `915.05` | `560.12` / `578.00` | `max |Δθ| = 9.835e-7` |

> [!NOTE]
> `gpu_util_pct` during the CUDA inference run is recorded as `N/A` because compute duration (`27.65 ms`) is shorter than the `50 ms` NVML polling interval; GPU execution is independently confirmed by peak CUDA memory allocation (`560.12 MiB`), reserved (`578.00 MiB`), and host-device transfer timing (`3.68 ms`).

---

## 2. Parallel Computing Scope & Honest Boundary

1. **PS3 §3.4 Parallel Training Backends Verified in Codebase:**
   - `train_seq_cpu` (single-core sequential CPU training baseline)
   - `train_ddp_cpu` (PyTorch DistributedDataParallel sample-parallel CPU training across collocation batches via `gloo`)
   - `train_cuda_gpu` (GPU training with TF32 disabled)
2. **UI Benchmarks Tab vs 1M-Point Benchmark Distinction:**
   - The interactive `Benchmarks` tab in the UI runs one cold-start live execution per backend at interactive web grid size (e.g., `101×101 = 10,201` pts for `Case-1A`, where fixed CUDA kernel launch and H2D transfer overheads can keep 1D interactive runs below `1×`).
   - [`BenchmarkLab.tsx`](file:///f:/wce%202027%20thermosim%20AI/frontend/src/components/BenchmarkLab.tsx) explicitly distinguishes those interactive cold-start measurements from the large `1,000,000+`-point offline GPU benchmark (`89.32×` compute / `79.02×` E2E on `Case-2A` verified in TASK 022; historical `84.06×` on `Case-2B`).
3. **Architecture Boundary (No XPINN/cPINN Misrepresentation):**
   - `train_ddp_cpu` and `thread_cpu` parallelize collocation samples / query chunks across cores/ranks; they do **not** implement spatial/temporal subdomain decomposition with interface flux constraints (XPINN / cPINN Distributed PINN).
