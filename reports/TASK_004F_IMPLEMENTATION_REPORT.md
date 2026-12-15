# TASK 004F Parallel Computing & Compliance Closure Implementation Report

> **Correction notice (Task 004F.5, 2026-12-14).** The independent audit (`reports/CLAUDE_TASK_004F_INDEPENDENT_AUDIT.md`) found that some figures in this report do not hold, and `reports/TASK_004F5_REMEDIATION_REPORT.md` gives the corrected values. The text below is kept unchanged as the historical record. In particular:
> - Case-2B post-step $\varepsilon_E$ of `1.232%` was measured on a coarse $N_t=101$ grid. Converged at $N_t=401$ it is `1.686%`, above the 1.5% gate (ADR-020). The checkpoint described here was replaced on 2026-12-15 by the time-graded p = 1.5 model (ADR-023): converged `0.660%`, relL2 `1.38%`, stored energy `1.8%` below the reference at 1000 s (disclosed, not gated).
> - The full-interval maxima (`24.19%` PINN, `27.20%`/`26.04%` CN) are non-convergent quadrature artifacts. They are informational only.
> - All Task 004F **training** speedups (`9.53x`, `6.17x`, `6.48x`, `4.19x`, `56.38x`, `36.47x`, `3.23x`, `1.95x`) and the 1D GPU `0.88x` are retracted (ADR-021). Prediction speedups are unaffected apart from about a 10% bias from the in-process telemetry thread on the sequential baseline.


**Date:** 2026-12-14  
**Repository:** `F:\wce 2027 thermosim AI`  
**Verification Suite:** `.venv\Scripts\python.exe -m pytest -v` -> **`51 passed in 80.48s (0:01:20)`** (zero skipped, zero failures)

---

## 1. Delivered Architecture (`src/thermosim/parallel/` & Core Upgrades)

1. **`src/thermosim/parallel/__init__.py` & `config.py`:**
   - Implemented lazy `__getattr__` exports in `__init__.py` so isolated benchmark workers (`python -m thermosim.parallel._cli`) configure `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, and `NUMEXPR_NUM_THREADS` **before** PyTorch loads.
   - Added Win32 hybrid CPU topology detection (`GetLogicalProcessorInformationEx` with zero-size & uniform-CPU fallback) separating the 8 Intel i9-14900HX physical P-cores `[0, 2, 4, 6, 8, 10, 12, 14]` from hyperthreads and E-cores `[16..31]`, plus `get_process_cpu_affinity()` / `restore_cpu_affinity()`.
2. **`src/thermosim/parallel/telemetry.py`:**
   - Implemented `TelemetryMonitor` (`interval_s = 0.05`) polling process-tree RSS (`psutil`), primed host CPU%, and `ctypes`-bound Windows `C:\Windows\System32\nvml.dll` GPU SM utilization protected by `threading.Lock`, combined with `torch.cuda.max_memory_*` peak VRAM tracking.
3. **`src/thermosim/parallel/prediction.py`:**
   - Implemented four parity-verified inference paths: single-P-core pinned `predict_seq_cpu`, multi-threaded P-core pinned `predict_thread_cpu` (eliminating MKL/ThreadPool oversubscription via `torch.set_num_threads(1)` + `restore_cpu_affinity`), persistent Windows `spawn` shared-memory `MPPredictionPool` / `predict_mp_cpu` (`_partition_ranges` checked via `verify_partition_coverage`), and synchronized batched RTX 5070 `predict_cuda_gpu` (model+data H2D transfer timed explicitly inside `e2e_elapsed_s`).
4. **`src/thermosim/parallel/training.py`:**
   - Implemented `partition_collocation_batch`, `compute_sample_weighted_pinn_loss` (`weight = world_size * N_local / N_global`, guarded against `0 * NaN` on empty local shards), single-P-core pinned `train_seq_cpu`, Windows `file:///` Gloo `train_ddp_cpu` (with `timedelta(seconds=60)` timeout, non-blocking worker liveness/error queue polling, and `p.kill()` escalation), and `train_cuda_gpu` (TF32 off, periodic finiteness check at `log_interval` to avoid per-step GPU->CPU stall).
5. **`src/thermosim/parallel/results.py`, `_cli.py`, `benchmark.py`:**
   - Enforced fresh OS subprocess execution per mode with cold vs warm repeated-trial statistics, model equality checks (`max_theta_diff_vs_seq`), checkpoint SHA-256 tracking (`checkpoint_sha256`), dual-window energy persistence (`max_energy_imbalance` and `full_interval_max_energy_imbalance`), and automatic `[ANOMALY: efficiency > 100%]` flagging.
6. **Core Compliance Extensions (`problem.py`, `evaluate.py`, `run_validation_suite.py`):**
   - Added complete Section 3.5 `case_manifest()` provenance (`initial_temperature`, SI units per field, `source_terms`).
   - Added `save_prediction_fields_npz` / `load_prediction_fields_npz` with `thermosim.fields.v1` JSON metadata and `checkpoint_sha256` integrity hash.
   - Upgraded 2D `plot_pinn_diagnostics` to 5-snapshot `Ref / PINN / |Err|` propagation grids (`comparison.png`, `aspect="equal"`) plus centerline & temporal probe plots (`heat_propagation_profiles.png`), and persisted both `full_interval_max_energy_imbalance` and `post_step_max_energy_imbalance`.

---

## 2. Verification Summary

- **Full Test Suite:** `51 passed in 80.48s (0:01:20)` across analytical parity, 1D/2D MMS spatial/temporal convergence, First-Law energy conservation, environment/TF32/manifest contracts, parallel partition coverage, P-core affinity restoration, empty-shard no-`NaN` loss math, uneven-split float64 gradient equivalence (`1e-12`), real Gloo DDP weight parity (`<= 1e-5`), isolated CLI `cpu_threads=1` verification, `fields.npz` roundtrip, and canonical PINN scientific validation gates.
- **Preserved Constraints:** Phase 5 React/FastAPI UI remains intentionally untouched (`NOT STARTED`); numerical validation thresholds, reference solvers, `WCE_Hackathon_2027_PS3.pdf` (`69,179` bytes), and existing historical reports were preserved intact.
