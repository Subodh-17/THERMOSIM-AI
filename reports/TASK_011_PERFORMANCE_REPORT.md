# TASK 011 — Performance Report

Two kinds of numbers are kept strictly apart:
- **Historical:** the rotated, subprocess-isolated benchmark suite (ADR-021), committed in `experiments/benchmarks/outputs/` at `a181693` (2026-12-15). Not re-run in TASK 011, because re-running would overwrite protected baselines.
- **Fresh (2026-12-16):** small, in-process probes run for this task. Different method, so they are **not comparable** with the historical speedups.

## 1. Fresh measurements

Environment: Windows 11, Python 3.11.0, torch 2.14.0+cu130 (TF32 off), RTX 5070 Laptop GPU; FastAPI in-process `TestClient`; Case-2A pretrained PINN at the canonical 101×101×101 grid (1,030,301 points), `wait_for_completion=True`; 4 runs per device, run 1 cold (excluded).
Script and raw output: `reports/task011_evidence/scientific_and_performance/perf_fresh.{py,json}`.

| Measurement | CPU | CUDA |
|---|---:|---:|
| Backend-reported job time, median of 3 warm runs (predict + energy audit + 8-axis validation + store) | 0.822 s | 0.487 s |
| Client wall time incl. HTTP round-trip, median warm | 0.883 s | 0.566 s |

| Results payload (Case-2A, auto-downsampled preview) | Bytes | Time to serve |
|---|---:|---:|
| JSON | 2,455,255 | 0.026 s |
| TSIM v1 binary float32 | 544,084 (**−77.8 %**) | 0.004 s |
| TSIM v1 binary float64 | 1,074,688 (−56.2 %) | 0.005 s |
| TSIM v1 binary float32, full resolution (not downsampled) | 4,135,772 | 0.012 s |

The −77.8 % float32 reduction reproduces the historical Package 6 figure exactly.

Frontend build (fresh): initial JS 334.64 kB (97.71 kB gzip), CSS 22.61 kB; Plotly 4.84 MB loaded lazily only with Results or Benchmarks; build 17.36 s. See `TASK_011_FRONTEND_QUALITY_REPORT.md` §4.

Canonical re-evaluation of all five checkpoints, including converged energy audits: 12.6 s wall in total (`TASK_011_SCIENTIFIC_INTEGRITY_REPORT.md`).

## 2. Historical benchmark summary (not re-measured)

Source: `experiments/benchmarks/outputs/{prediction,training}_benchmarks.csv` @ `a181693`. Median of 5 rotated rounds, bootstrap 95 % CI, out-of-process telemetry.

| Workload | Mode | Compute speedup (95 % CI) | End-to-end | Accuracy parity |
|---|---|---:|---:|---|
| Prediction, Case-2B, 1,000,000 pts | `cuda_gpu` | 84.06× (83.85–85.58) | 72.83× | max \|Δθ\| 1.01e-6 |
| | `thread_cpu_w16` | 7.38× (7.30–7.59) | 7.38× | exact |
| | `mp_cpu_w8` | 5.52× (5.28–5.95) | 5.49× (+4.12 s pool start-up, cold) | exact |
| Prediction, Case-1A, 200,000 pts | `cuda_gpu` | 64.89× | 43.64× | 7.2e-7 |
| Training, Case-2B (50 steps, 19,456 pts) | `train_cuda_gpu` | 19.61× (18.98–20.15) | 19.55× | — |
| | `train_ddp_cpu_w8` | 5.18× (5.05–5.25) | 2.44× | — |
| Training, Case-1A (500 steps, 4,864 pts) | `train_ddp_cpu_w8` | 1.98× (slower than w4 = 2.28×; Gloo overhead on a small problem) | 1.05× | — |

The training benchmarks use fixed short step budgets to measure throughput. The models from those runs are not the accurate canonical checkpoints.

## 3. Performance changes made in TASK 011

None to compute paths. The UI changes add 2.3 kB to the initial bundle. No regression was measured: the final full pytest duration is in the final acceptance report.
