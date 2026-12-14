# TASK 004.5 — Requirement Gap Register & Next-Milestone Recommendation

**Authority:** [`WCE_Hackathon_2027_PS3.pdf`](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) vs Repository State at Commit `abe8864`  
**Audit Date:** 2026-12-14  
**Source Audit Matrix:** [TASK_004_5_PDF_SENTENCE_LEVEL_AUDIT.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_004_5_PDF_SENTENCE_LEVEL_AUDIT.md)

---

## 1. Unresolved MUST-HAVE Gaps (Blockers to Hackathon PS3 Compliance)

| Gap ID | Audit ID | Severity | Exact Uncovered / Incomplete Obligation | Current State | Exact Remediation Required |
|---|---|---|---|---|---|
| `GAP-MH-01` | `PS3-3.3-MH-06a`, `PS3-3.3-MH-06b` | **Blocker** | Accelerate spatiotemporal temperature **prediction** via parallel programming (`multiprocessing`, `multithreading`, GPU computing). | CUDA GPU execution works in single-process `evaluate.py`; zero `seq_cpu`, `thread_cpu`, or `mp_cpu` parallel prediction runners or speedups exist. | Build `src/thermosim/parallel/runner.py` & `inference_bench.py` (`seq_cpu`, P-core pinned `thread_cpu`, `share_memory_()` `mp_cpu`, `cuda_gpu`). |
| `GAP-MH-02` | `PS3-3.4-MH-03` | **Blocker** | Demonstrate a working parallel processing implementation for **model training**. | Single-process CUDA training only (`trainer.py`); zero CPU parallel training benchmarks exist. | Build `src/thermosim/parallel/training_bench.py` comparing `seq_cpu`, `thread_cpu` ($P=8$ pinned, $P=24$), and `cuda_gpu` on Workloads 1 & 2. |
| `GAP-MH-03` | `PS3-3.4-MH-04a`, `PS3-3.4-MH-04b`, `PS3-3.4-MH-04c`, `PS3-3.4-MH-04d` | **Blocker** | Benchmark sequential vs parallel **execution time**, **speedup**, **resource utilization** (CPU%, RAM RSS, GPU VRAM/util), and **preserved accuracy** (including multi-seed training parity). | Only CUDA GPU times (`69–423s`) and peak VRAM exist (`103–1102 MB`), plus CPU/GPU inference parity ($\le 10^{-5}$). Missing `seq_cpu` baseline, speedup, CPU/RAM/GPU telemetry, and training accuracy parity. | Implement isolated subprocess multi-trial benchmark harness with `torch.cuda.synchronize()`, out-of-band `pynvml`+`psutil` polling, speedup tables/plots, and relative accuracy + $\theta$ parity assertions. |
| `GAP-MH-04` | `PS3-3.4-MH-02` | **Major** | Visualize predicted **heat propagation** over space and time. | 1D `comparison.png` shows 4 timestamps; **2D `comparison.png` shows only a single snapshot (`t=500s`)** with overlapping colorbar/`y [m]` text. | Upgrade 2D plotting to show multi-timestamp heat propagation panels ($t = 0, 100, 250, 500, 1000\,\text{s}$) with clean layout spacing, plus optional propagation GIF. |
| `GAP-MH-05` | `PS3-3.4-MH-01` | **Major** | Deliver **predicted temperature distributions** for selected systems cleanly as persisted artifacts. | Computed live in `PINNEvaluationResult.T_pinn` and summarized in `metrics.json`, but no spatial-temporal field arrays (`.npz` / CSV) are saved under `experiments/pinn/outputs/`. | Export compressed `fields.npz` (`x`, `y`, `t`, `T_pinn`, `T_ref`) in `run_validation_suite.py` alongside `metrics.json`. |
| `GAP-MH-06` | `PS3-3.5-S4` | **Major** | Identify all 8 §3.5 metadata items, including **initial temperature**, across provenance manifests and standalone reference outputs. | `ProblemSpec.case_manifest()` omits `initial_temperature` (`ic_description` / range); `test_canonical_cases_manifests_and_scaling` checks only 3 keys; `ReferenceSolution.metadata` omits physics summary. | Add `initial_temperature` metadata to `ProblemSpec.case_manifest()`, assert all 8 §3.5 fields in `tests/test_environment_and_specs.py`, and persist `full_interval_max_energy_imbalance` across all saved `metrics.json`. |
| `GAP-MH-07` | `PS3-3.1-S2`, `PS3-3.3-MH-04` | **Moderate / Design Audit** | Incorporate **energy conservation principles** transparently without boundary-flux blind spots or metric discontinuities. | Integral Simpson balance passes post-hoc across all 5 canonical cases (`0.0018%–1.232%`), but: (a) $\mathcal{L}_{\text{cons}}$ is absent from training loss (`ADR-009`), (b) `Case-1A` L-BFGS ablation hits `1.511%` across the `0.01*E_scale` cliff (`MR-18`), (c) `Case-2B` full-interval (`24.19%`) is unpersisted in `metrics.json`, and (d) `boundary_flux_rmse` is gated only on `Case-1B`. | Re-save `Case-2B` `metrics.json` with `full_interval_max_energy_imbalance`, add explicit boundary-flux sanity/documentation across `Case-1A` & `Case-2B`, and decide (with owner approval) whether to evaluate optional `max(|dU|, |Q|, 0.01*E_scale)` smooth denominator in `conservation.py` (`Claude D1`). |
| `GAP-MH-08` | `PS3-3.2-S1` | **Moderate** | Deliver a "PINN-based software application" (overlapping core MUST-HAVE focus and GOOD-TO-HAVE `3.4-GH-01`). | Core Python library & experiment script exist, without packaged CLI entrypoint or web UI. | Provide clean Python CLI entrypoint for core workflows in Task 004F, then full interactive software app in Phase 5. |

---

## 2. Unresolved GOOD-TO-HAVE Backlog (Optional — Clearly Separated)

| Gap ID | Audit ID | Status | Optional Feature Description | Target Milestone |
|---|---|---|---|---|
| `GAP-GH-01` | `PS3-3.3-GH-01` | **PENDING** | Distributed XPINN / subdomain decomposition training (`seq_subdomain` vs `mp_cpu_subdomain`). | **Task 004F** (Objective B2, optional after MUST-HAVE benchmarks pass) |
| `GAP-GH-02` | `PS3-3.4-GH-05` | **PARTIAL** | Additional material PINN runs (`Case-1C` Copper not yet PINN-trained; physical PINN runs used Steel only). | **Task 004F** (alongside `Case-2B` Adam-only baseline) |
| `GAP-GH-03` | `PS3-3.3-GH-06` | **PARTIAL** | 3D surface temperature plots and selected point-probe $T(x_0, y_0, t)$ profiles. | **Task 004F / Phase 5** |
| `GAP-GH-04` | `PS3-3.3-GH-02`, `PS3-3.4-GH-02` | **PENDING** | Interactive controls for material properties, initial temperatures, and BCs. | **Phase 5** (FastAPI + React UI) |
| `GAP-GH-05` | `PS3-3.3-GH-03`, `PS3-3.4-GH-03` | **PENDING** | Animated heat propagation playback (`t` scrubber / Play-Pause). | **Phase 5** |
| `GAP-GH-06` | `PS3-3.4-GH-01` | **PENDING** | Full-stack software application (`THERMOSIM AI` FastAPI + React/Plotly). | **Phase 5** |

---

## 3. Clear Recommendation for Next Implementation Task

**Recommended Next Task (Pending Project-Owner Approval): `TASK 004F — Parallel Computing, Benchmarking & MUST-HAVE Compliance Closure`** *(BEFORE any Phase 5 Web UI work)*:

1. **Close MUST-HAVE Parallel Computing & Benchmarking (`GAP-MH-01/02/03`):** Implement `src/thermosim/parallel/` (`runner.py`, `inference_bench.py`, `training_bench.py`, `telemetry.py`) covering `seq_cpu`, P-core affinity-pinned `thread_cpu` ($P=8$ & $P=24$), `share_memory_()` `mp_cpu` ($W \in \{4, 8\}$), and `cuda_gpu` on Workloads 1 (`Case-1A`) & 2 (`Case-2B` Adam-only), with out-of-band `pynvml`/`psutil` utilization, verified speedup, and relative accuracy + $\theta$-parity gates.
2. **Close Remaining MUST-HAVE Audit Gaps (`GAP-MH-04/05/06/07`, plus `GAP-GH-02/03`):**
   - Add `initial_temperature` provenance to `ProblemSpec.case_manifest()` and verify all 8 §3.5 keys in `pytest`.
   - Export predicted `fields.npz` arrays and upgrade 2D visualization to multi-timestamp heat-propagation filmstrips (+ 3D surface / point-probe profiles and layout spacing fixes).
   - Run & log `Case-1C` (Copper) and `Case-2B` (Adam-only) baselines alongside `full_interval_max_energy_imbalance` in saved `metrics.json`.
   - Separately decide if `conservation.py` should adopt continuous `max(|dU|, |Q|, 0.01*E_scale)` normalization (`Claude Pro D1` / `MR-18`).
3. **Only After Task 004F Achieves Full MUST-HAVE PASS:** Proceed to **Task 005 (Phase 5 Web Application)** for interactive simulation inputs, animated Plotly playback, and user-facing software delivery (`GOOD-TO-HAVE`).

> **STOP GATE:** No implementation code or features are started under Task 004.5. Present all unresolved gaps above and await project-owner approval before proceeding to Task 004F.
