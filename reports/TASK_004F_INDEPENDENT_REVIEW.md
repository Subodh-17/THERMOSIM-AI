# TASK 004F Independent Phase K Audit & Remediation Record

> **Correction notice (Task 004F.5, 2026-12-14).** The independent audit (`reports/CLAUDE_TASK_004F_INDEPENDENT_AUDIT.md`) found that some figures in this report do not hold, and `reports/TASK_004F5_REMEDIATION_REPORT.md` gives the corrected values. The text below is kept unchanged as the historical record. In particular:
> - Case-2B post-step $\varepsilon_E$ of `1.232%` was measured on a coarse $N_t=101$ grid. Converged at $N_t=401$ it is `1.686%`, above the 1.5% gate (ADR-020). The checkpoint described here was replaced on 2026-12-15 by the time-graded p = 1.5 model (ADR-023): converged `0.660%`, relL2 `1.38%`, stored energy `1.8%` below the reference at 1000 s (disclosed, not gated).
> - The full-interval maxima (`24.19%` PINN, `27.20%`/`26.04%` CN) are non-convergent quadrature artifacts. They are informational only.
> - All Task 004F **training** speedups (`9.53x`, `6.17x`, `6.48x`, `4.19x`, `56.38x`, `36.47x`, `3.23x`, `1.95x`) and the 1D GPU `0.88x` are retracted (ADR-021). Prediction speedups are unaffected apart from about a 10% bias from the in-process telemetry thread on the sequential baseline.


**Date:** 2026-12-14  
**Scope:** Multi-Reviewer Independent Mathematical, Systems & Compliance Audit (`Gemini Fresh-Context`, `EGM Design Critic`, `EGM Codebase & Math Auditor`, `Claude Code Pro`) and Verified Fixes.

---

## 1. Reviewer Lineup & Independence Context

Four separate read-only audits were conducted on `src/thermosim/parallel/`, `src/thermosim/physics/problem.py`, `src/thermosim/pinn/evaluate.py`, `tests/test_parallel/`, `experiments/benchmarks/outputs/`, and `experiments/pinn/results_summary.json` against the project specification PDF with explicit hardware context (`RTX 5070 Laptop GPU 8 GB VRAM`, `Intel i9-14900HX 24C/32T`, `32 GB RAM`, `Python 3.11`, `PyTorch 2.14.0+cu130`, TF32 disabled):

| Reviewer | Role | Conversation / Task ID | Verdict Prior to Remediation |
|---|---|---|---|
| **Gemini Fresh-Context** | Independent Peer Review | `a9a52186-12c6-424f-83ae-6ad5aa1bf041` | Found affinity leak, DDP hang hazard, empty-slice `NaN` edge case, topology zero-size guard. |
| **EGM Design Critic** | Systems & Scaling Architecture | `1d8a95e2-793f-4184-9870-6bc2faf7209e` | Flagged unpinned `train_seq_cpu` warm degradation (`76.4s -> 356.9s`, `138.5%` efficiency), affinity leak, `Case-2B` CSV window omission. |
| **EGM Codebase & Math Auditor** | Code/Math Fidelity & Provenance | `d67a6f3b-8f10-4cdf-b060-7ca793659143` | Flagged unpinned `train_seq_cpu` anomaly, late `OMP_NUM_THREADS` import in `_cli.py`, dropped `full_interval_max_energy_imbalance`, NVML thread locking, `0.0%` sample bias. |
| **Claude Code Pro** | External Independent Deep Audit | `task-995` (`0`-edit read-only mode) | Issued 2 Blockers (`B1` unpinned sequential training baseline; `B2` 200-step `Case-2B` training benchmark accuracy), 5 Majors (`M1–M5`), 7 Minors (`m1–m7`), plus 10 Passed checks. |

---

## 2. Consolidated Findings & Concrete Remediations Applied

| Severity | Issue Identified Across Reviewers | Root Cause Confirmed | Fix Implemented in Task 004F Remediation |
|---|---|---|---|
| **Blocker (B1)** | Claimed `train_ddp_cpu_w4` `5.54x` (`138.5%` efficiency) vs unpinned `train_seq_cpu` (`76.39s` cold -> `356.86s` warm) | `train_seq_cpu` and `predict_seq_cpu` had empty `affinity_ids=[]`, allowing Windows hybrid scheduling onto E-cores/throttled queues while DDP workers were pinned to P-cores `[0, 2, 4, 6]`. | Pinned both `train_seq_cpu` and `predict_seq_cpu` to `topo.p_core_physical_ids[0]` with `restore_cpu_affinity()` in `finally:`; added automatic `[ANOMALY: efficiency > 100%]` flagging in `benchmark.py`; re-ran training benchmarks. |
| **Blocker (B2)** | `Case-2B` 200-step training benchmark achieved `relL2 = 0.21` rather than canonical `0.00811` | `200` Adam steps vs canonical `8000` Adam + L-BFGS steps (full CPU sequential `8000` steps requires `> 3 hours`). | Explicitly classified `Case-1A (2000 steps)` as full-accuracy convergence + scaling (`relL2 < 0.4%`) and `Case-2B (200 steps)` strictly as fixed-step per-iteration throughput scaling, referencing canonical GPU checkpoint for full convergence. |
| **Major (M1)** | Unstable CUDA Case-1A training timing (`[176.18s, 64.00s]`, `std=79.3s`) | `if not torch.isfinite(loss)` inside every iteration forced 2,000 synchronous GPU->CPU roundtrips on a tiny 1D network. | Moved `torch.isfinite(loss)` check cleanly to `(step == 1 or step % cfg.log_interval == 0 or step == cfg.adam_steps)` inside `train_cuda_gpu`. |
| **Major (M2)** | `_preconfigure_env(1)` in `_cli.py` ran after `thermosim/parallel/__init__.py` had already imported `torch` | `python -m thermosim.parallel._cli` executed package `__init__.py` eagerly before `_cli.py`, leaving `torch.get_num_threads() == 24` on CUDA rows. | Replaced eager imports in `src/thermosim/parallel/__init__.py` with lazy `__getattr__` + added safe `torch.set_num_interop_threads(1)` calls across CPU/worker paths; verified `cpu_threads == 1` via CLI test. |
| **Major (M3)** | `full_interval_max_energy_imbalance` (`0.2419` on `Case-2B`) omitted from `BenchmarkRecord` & CSVs | `_cli.py` emitted it, `benchmark.py` and `results.py` dropped it. | Added `full_interval_max_energy_imbalance`, `energy_window_note`, and `checkpoint_sha256` to `BenchmarkRecord` and both CSV schemas. |
| **Major (M4)** | `Case-2B` `24.19%` full-interval imbalance needed Crank-Nicolson cross-check | Needed distinction between Simpson time-quadrature over `t^{-1/2}` step singularity vs PINN error. | Documented verified Phase A Crank-Nicolson conservation results (`nt=101: full=0.27200, post=0.00643`; `nt=201: full=0.26043, post=0.00590`) directly in `TASK_004F_SCIENTIFIC_VALIDATION_REPORT.md`. |
| **Major (M5)** | `checkpoint_sha256` missing from benchmark records & CLI worker results | Benchmark orchestrator did not record the SHA-256 of tested checkpoints. | Added SHA-256 hashing in `_cli.py`, `BenchmarkRecord`, and CSV exports. |
| **Major / Minor** | Process CPU affinity leak in `predict_thread_cpu` | `apply_process_cpu_affinity()` mutated process affinity permanently inside shared processes/tests. | Saved and restored original affinity in `finally:` for both `predict_seq_cpu`, `predict_thread_cpu`, and `train_seq_cpu`, backed by unit test `test_cpu_affinity_restoration_and_telemetry_cleanup`. |
| **Minor** | DDP 1800s hang on worker failure, empty shard `0 * NaN`, `TelemetryMonitor` `0.0%` initial CPU sample, NVML lock, `0`-size Win32 guard, `nx=0` falsy check, `fields.npz` `y` finiteness, `t={tv:.0f}s` formatting on `Case-0`, subprocess timeout | Edge-case defenses identified across reviews. | Fixed all: fail-fast `out_q` polling + `p.kill()` escalation + `timedelta(seconds=60)` Gloo timeout; skip zero-weight empty terms in `compute_sample_weighted_pinn_loss`; `threading.Lock` on `_NvmlReader`; `interval_s=0.05` & drop initial unprimed CPU `0.0%`; `size == 0` topology guard; explicit `nx is not None`; `np.all(np.isfinite(out["y"]))` + shape check; `t={tv:.3g}` formatting; `subprocess.run(..., timeout=1800)`. |

---

## 3. Verified Non-Overclaimed Passed Areas (Auditors Agreed)

All 4 reviewers independently confirmed:
- Sample-weighted DDP gradient math (`weight = world_size * N_local / N_global`) equals global single-process batch gradients to machine precision (`atol=1e-12, rtol=1e-12` on `float64` uneven splits) and runs cleanly through PyTorch `autograd.grad(create_graph=True)` + `DistributedDataParallel` on `gloo` (`file:///` Windows rendezvous).
- Spatiotemporal partitioning covers `[0, N)` without gaps or overlaps across all worker counts; `mp_cpu` shared-memory arrays and `thread_cpu` agree to `0.0` / `<= 1e-6` vs `seq_cpu`.
- CUDA timing brackets every interval cleanly with `torch.cuda.synchronize(dev)`, resets peak VRAM stats, enforces TF32-off, and agrees with CPU within `1.4e-6`.
- `fields.npz` bundles preserve Section 3.5 metadata cleanly across round-trip reload checks.
