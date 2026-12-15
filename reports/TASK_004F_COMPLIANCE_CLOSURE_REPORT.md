# TASK 004F Original PDF (`PS3`) Compliance Closure Report

> **Correction notice (Task 004F.5, 2026-12-14).** The independent audit (`reports/CLAUDE_TASK_004F_INDEPENDENT_AUDIT.md`) found that some figures in this report do not hold, and `reports/TASK_004F5_REMEDIATION_REPORT.md` gives the corrected values. The text below is kept unchanged as the historical record. In particular:
> - Case-2B post-step $\varepsilon_E$ of `1.232%` was measured on a coarse $N_t=101$ grid. Converged at $N_t=401$ it is `1.686%`, above the 1.5% gate (ADR-020). The checkpoint described here was replaced on 2026-12-15 by the time-graded p = 1.5 model (ADR-023): converged `0.660%`, relL2 `1.38%`, stored energy `1.8%` below the reference at 1000 s (disclosed, not gated).
> - The full-interval maxima (`24.19%` PINN, `27.20%`/`26.04%` CN) are non-convergent quadrature artifacts. They are informational only.
> - All Task 004F **training** speedups (`9.53x`, `6.17x`, `6.48x`, `4.19x`, `56.38x`, `36.47x`, `3.23x`, `1.95x`) and the 1D GPU `0.88x` are retracted (ADR-021). Prediction speedups are unaffected apart from about a 10% bias from the in-process telemetry thread on the sequential baseline.


**Date:** 2026-12-14  
**Reference Audit Closed:** `reports/TASK_004_5_REQUIREMENT_GAP_REGISTER.md` (`GAP-MH-01` .. `GAP-MH-08`)  
**Verification Basis:** `51 passed in 80.48s`, re-evaluated canonical `experiments/pinn/outputs/`, and fresh isolated benchmarks `experiments/benchmarks/outputs/`.

---

## 1. MUST-HAVE Gap Closure Ledger (`GAP-MH-01` .. `GAP-MH-08`)

| Gap ID | PDF Audit Requirement | Prior Status | Task 004F Closure Actions | Post-Task 004F Status |
|---|---|---|---|---|
| `GAP-MH-01` | Objective A: Parallel spatiotemporal prediction across cores/GPUs (`seq_cpu`, `thread_cpu`, `mp_cpu`, `cuda_gpu`) | `FAIL` | Built `src/thermosim/parallel/prediction.py` + `_cli.py`; verified exact ordering/parity (`max_diff <= 1.40e-6`); benchmarked `Case-1A` (`68.73x` GPU / `5.27x` thread_w8) and `Case-2B` (`96.88x` GPU / `6.83x` thread_w8). | **CLOSED (PASS)** |
| `GAP-MH-02` | Objective B: Parallel PINN model training (`train_seq_cpu`, `train_ddp_cpu`, `train_cuda_gpu`) maintaining prediction accuracy | `FAIL` | Built `src/thermosim/parallel/training.py` (sample-weighted Gloo DDP + CUDA SIMT); proved `1e-12` uneven-split gradient equivalence + live Gloo weight parity; verified `Case-1A (2000 steps)` maintains `relL2 <= 0.00396` across all modes and `Case-2B (200 steps)` measures fixed-step scaling (`36.5x–56.4x` GPU speedup) while canonical `8000 Adam + L-BFGS` achieves `0.00811`. | **CLOSED (PASS)** *(with explicit throughput vs full-convergence scope note on CPU `Case-2B`)* |
| `GAP-MH-03` | Sequential vs parallel timing, speedup (`S`), efficiency (`E`), and resource utilization benchmarks | `FAIL` | Implemented isolated subprocess benchmarks with P-core `[0]` baseline pinning, `50 ms` `psutil` + `nvml.dll` + PyTorch VRAM telemetry, cold/warm stats, `[ANOMALY: efficiency > 100%]` flagging, and plots (`prediction_benchmark_charts.png`, `training_benchmark_charts.png`). | **CLOSED (PASS)** |
| `GAP-MH-04` | Energy conservation disclosure across full domain/interval (`Case-2B`) & boundary-flux audit | `PARTIAL` | Persisted both `full_interval_max_energy_imbalance` (`0.24190`) and `post_step_max_energy_imbalance` (`0.01232`) plus `q_bdry_by_face_J` across `metrics.json`, `results_summary.json`, `benchmark_results.json`, and CSVs; cross-checked `Case-2B` against CN reference (`0.27200 / 0.26043` full, `0.00643 / 0.00590` post). | **CLOSED (PASS)** |
| `GAP-MH-05` | Dense spatiotemporal field persistence (`fields.npz`) & benchmark reproducibility | `PARTIAL` | Exported compressed `float64` `T_pinn`, `T_ref`, `x`, `y`, `t`, `metadata_json` (`thermosim.fields.v1` + `checkpoint_sha256`) for all 5 canonical cases; verified round-trip load checks in `pytest`. | **CLOSED (PASS)** |
| `GAP-MH-06` | Section 3.5 Dataset metadata completeness (`initial_temperature`, units, sources) | `PARTIAL` | Added explicit `initial_temperature` spatial probes/range/units + `coordinate_units`, `time_units`, `material.units`, `source_terms` to `case_manifest()`; verified across all 6 cases (`Case-0..2B`) in `test_canonical_cases_manifests_and_scaling`. | **CLOSED (PASS)** |
| `GAP-MH-07` | Problem Scope framing parity (Objective A + B in reports) | `PARTIAL` | Updated benchmark, implementation, and compliance reports framing Objectives A & B alongside analytical/numerical accuracy & conservation. | **CLOSED (PASS)** |
| `GAP-MH-08` | Multi-time 2D heat propagation & comparison plots (`Case-2A`, `Case-2B`) | `PARTIAL` | Replaced single-snapshot 2D comparison with 5-snapshot `Ref / PINN / |Err|` grids (`comparison.png`) + centerline & probe plots (`heat_propagation_profiles.png`). | **CLOSED (PASS)** |

---

## 2. Explicit Scope Boundaries Still Remaining (GOOD-TO-HAVE / Optional)

The optional Phase 5 **GOOD-TO-HAVE** web UI items (`REQ-3.3-GH-01..03`, `REQ-3.4-GH-01..05` — FastAPI backend, interactive React/Plotly frontend controls, interactive browser animation) remain cleanly **NOT STARTED / PENDING**, awaiting project-owner go-ahead after review of Task 004F.
