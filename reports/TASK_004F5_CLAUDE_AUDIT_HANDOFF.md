# TASK 004F.5 — Independent Claude Pro Read-Only Audit Handoff

**Assignment Mode:** STRICTLY READ-ONLY AUDIT (Do NOT modify source files, tests, thresholds, benchmark outputs, Git history, or start Phase 5 UI).  
**Project & Repository Identity:** THERMOSIM AI — WCE Hackathon 2027 PS3 (`F:\wce 2027 thermosim AI\`)  
**Audited Commit:** `ce98ffbcadf2ffb91eb8095bd00d1014a994dcd0` (`ce98ffb`, branch `master`; clean working tree prior to `TASK_004F5_*.md` audit prep files in `reports/`)  
**Controlling Authority:** `WCE_Hackathon_2027_PS3.pdf` (`69,179` bytes, SHA-256 `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` — verified unchanged)

---

> **Mandatory Hardware & Precision Warning for Reviewer:**  
> **The project runs on an NVIDIA GeForce RTX 5070 Laptop GPU with approximately 8 GB VRAM, Intel i9-14900HX CPU and approximately 32 GB RAM. Verify the live environment. Evaluate GPU workloads with VRAM constraints, CUDA synchronisation, kernel-launch overhead, CPU/GPU transfer overhead and numerical precision in mind.**

---

## 1. Verified Live Environment & Constraints

| Component | Live Verified Value |
|---|---|
| OS / Python | Windows 11 (`Windows-10-10.0.26300-SP0`), Python `3.11.0` (`.venv\Scripts\python.exe`) |
| CPU Topology | Intel Core i9-14900HX (`24` physical / `32` logical cores): Win32 P-cores `(0, 2, 4, 6, 8, 10, 12, 14)`, E-cores `(16..31)` |
| System RAM | `31.64 GB` |
| GPU / CUDA | `NVIDIA GeForce RTX 5070 Laptop GPU` (`8150.6 MB` VRAM), PyTorch `2.14.0+cu130`, CUDA `13.0` |
| Precision Policy | TF32 explicitly disabled (`allow_tf32=False`, `float32_matmul_precision="highest"`), checked at runtime |
| Reproduced Test Suite | `.venv\Scripts\python.exe -m pytest -v` -> **`51 passed in 80.98s (0:01:20)`** (`0` failed, `0` skipped) |

---

## 2. Relevant Source, Test, Benchmark & Scientific Artifact Paths

- **Controlling Docs & Specs:** `WCE_Hackathon_2027_PS3.pdf`, `PROJECT_CONTEXT.md`, `PROGRESS.md`, `DECISIONS.md` (`ADR-001`..`ADR-019`), `TASK_PROMPT.md`, `docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md`, `docs/validation/{MATHEMATICAL_SPECIFICATION,REFERENCE_SOLVER_SPECIFICATION,PINN_TRAINING_SPECIFICATION,PARALLEL_BENCHMARK_SPECIFICATION}.md`, `research/MATHEMATICAL_RISK_REGISTER.md`
- **Task 004.5 & 004F Reports:**
  - `reports/TASK_004_5_PDF_SENTENCE_LEVEL_AUDIT.md`, `reports/TASK_004_5_REQUIREMENT_GAP_REGISTER.md`
  - `reports/TASK_004F_IMPLEMENTATION_REPORT.md`, `reports/TASK_004F_PARALLEL_BENCHMARK_REPORT.md`, `reports/TASK_004F_SCIENTIFIC_VALIDATION_REPORT.md`, `reports/TASK_004F_INDEPENDENT_REVIEW.md`, `reports/TASK_004F_COMPLIANCE_CLOSURE_REPORT.md`
- **Source Modules:**
  - `src/thermosim/parallel/` (`__init__.py`, `config.py`, `prediction.py`, `training.py`, `telemetry.py`, `benchmark.py`, `results.py`, `_cli.py`)
  - `src/thermosim/pinn/` (`__init__.py`, `config.py`, `model.py`, `sampling.py`, `losses.py`, `trainer.py`, `evaluate.py`)
  - `src/thermosim/physics/` (`problem.py`, `cases.py`, `conservation.py`, `scaling.py`)
  - `src/thermosim/reference/` (`analytical.py`, `crank_nicolson.py`)
- **Tests:** `tests/test_parallel/` (`test_parallel_prediction.py`, `test_parallel_training_and_benchmarks.py`), `tests/test_pinn/`, `tests/test_environment_and_specs.py`, `tests/test_energy_conservation.py`, `tests/test_analytical_and_crank_nicolson.py`, `tests/test_mms_and_convergence.py`
- **Benchmarks:** `experiments/benchmarks/benchmark_configs.json`, `experiments/benchmarks/run_parallel_benchmarks.py`, `experiments/benchmarks/outputs/{prediction_benchmarks.csv,training_benchmarks.csv,benchmark_results.json,prediction_benchmark_charts.png,training_benchmark_charts.png}`
- **Canonical Scientific Outputs:** `experiments/pinn/results_summary.json`, `experiments/pinn/configs.json`, and `experiments/pinn/outputs/{Case-0,Case-1A,Case-1B,Case-2A,Case-2B}/` (`model.pt`, `fields.npz`, `metrics.json`, `manifest.json`, `comparison.png`, `heat_propagation_profiles.png`, `loss_history.png`)

---

## 3. Specific Technical Concerns & Discrepancies Requiring Claude's Independent Audit

### 3.1 `Case-2B` Conservation Window Split (Do Not Assume PINN-Only Error)
- Persisted PINN conservation metrics (`experiments/pinn/outputs/Case-2B/metrics.json`):
  - **Full interval (`t in [0, 1000] s`):** `full_interval_max_energy_imbalance = 0.24190` (`24.19%`), `final = 0.02625`
  - **Post-step window (`t >= 20.0 s`, odd `Nt = 99`):** `post_step_max_energy_imbalance = 0.01232` (`1.232% <= 1.5%`), `final = 0.00167`
- Independently verified Crank-Nicolson reference conservation on the identical `101 x 101` grid:
  - `CN nt = 101`: `full_max = 0.27200` (`27.20%`), `post_max (t >= 20 s) = 0.00643` (`0.643%`)
  - `CN nt = 201`: `full_max = 0.26043` (`26.04%`), `post_max (t >= 20 s) = 0.00590` (`0.590%`)
- **Questions for Claude:** Audit whether splitting `t >= 20s` alongside full-interval persistence satisfies PS3 energy conservation honestly given the $t^{-1/2}$ step-Dirichlet startup singularity vs PINN's `0.06200` held-out PDE MSE and `boundary_flux_rmse = {right: 36.69, bottom: 120.71, top: 36.01} W/m^2`. Verify whether `Case-2B` `0.01 * E_scale` denominator switching affects any window (`Case-1A` L-BFGS ablation `0.01511` remains preserved in `results_summary.json`).

### 3.2 Benchmark Methodology, `Case-2B` `6.17x` vs `9.53x` Denominator & Spec Deviations
Verify every raw calculation directly in `prediction_benchmarks.csv`, `training_benchmarks.csv`, and `benchmark_results.json`:
1. **`Case-2B` DDP `w8` `6.17x` vs `9.53x` Discrepancy Flagged in Pre-Audit:**
   - `training_benchmarks.csv` / `benchmark_results.json` report `train_ddp_cpu_w8` compute speedup as **`9.5306x`** (`119.13%` efficiency, auto-flagged `[ANOMALY]`) using `train_seq_cpu` **warm median (`271.9604s`, computed as median of `[367.9935s, 175.9274s]`)** divided by `28.5354s`. (`train_seq_cpu` cold trial was `424.5670s`, giving `std = 135.81s` bimodal laptop thermal/boost spread.)
   - `reports/TASK_004F_PARALLEL_BENCHMARK_REPORT.md` (§2.2) quotes **`6.17x` (`77.1%` eff)** as the conservative speedup: that uses `train_seq_cpu`'s **fastest single-core warm trial `min_s = 175.9274s`** (`175.9274 / 28.5354 = 6.1652x`). Similarly, `w4` shifts from `6.4810x` (`162.03%` eff) to `4.1925x` (`104.8%`), and RTX 5070 `train_cuda_gpu` shifts from `56.3835x` to `36.4737x` (`4.8234s`).
2. **`Case-1A` Training Sequential Baseline (`cold < warm`):**
   - `train_seq_cpu` cold took `115.8239s` while warm trials `[203.6017s, 180.3883s]` yielded median `191.9950s`. Thus `train_ddp_cpu_w4` (`59.4897s` warm median, `46.2195s` cold) is `3.2274x` vs warm median (`80.68%` eff) vs `2.5060x` cold-vs-cold (`1.947x` warm vs cold `115.82s`).
3. **`Case-1A` GPU Training Negative Result (`0.88x`):**
   - RTX 5070 `train_cuda_gpu` (`218.9859s`, `3.91%` SM util, `103.58 MB` alloc VRAM) is slower than CPU on the small 1D `[2,64,64,64,64,1]` network over 2,000 steps because Python/CUDA kernel-launch overhead dominates. Verify transfer, precision, and sync handling.
4. **Prediction Anomalies & Startup Amortization:**
   - `Case-2B` `mp_cpu_w4` achieves `4.1224x` (`103.06%` eff, auto-flagged `[ANOMALY]`); cold E2E includes `3.69–4.14s` Windows `spawn` startup (`warm_e2e_s` excludes one-time pool startup).
5. **Spec Deviations vs `PARALLEL_BENCHMARK_SPECIFICATION.md` Rev 2 & `TASK_PROMPT.md`:**
   - Actual configs (`benchmark_configs.json`) benchmark `thread_cpu` `{8, 16}` (vs spec `{8, 24}`), `train_ddp_cpu` `{4, 8}` (vs spec `train_thread_cpu`), `repeats=2` (`1 cold + 2 warm` per `_cli.py`, vs spec `n=3`), and **`Case-2B` training `adam_steps=200`** (throughput scaling only at `relL2 = 0.205–0.213` vs canonical `8000` steps `relL2 = 0.00811`).
   - Also check: `Case-1C` Copper PINN training (`TASK_PROMPT.md` #2 / `GAP-GH-02`) and optional Objective B2 XPINN (`GAP-GH-01`) remain unimplemented/deferred; verify whether MUST-HAVE scope is still cleanly satisfied.

### 3.3 Parallel Implementation Scrutiny (`src/thermosim/parallel/`)
- Verify lazy `__getattr__` in `__init__.py` sets `OMP_NUM_THREADS=1` prior to PyTorch load across `_cli.py` (check `cpu_threads == 1` even for CUDA rows).
- Audit `predict_seq_cpu` & `predict_thread_cpu` P-core affinity detection, non-oversubscription (`torch.set_num_threads(1)`), and `restore_cpu_affinity()` cleanup.
- Audit `_partition_ranges` / `verify_partition_coverage` and `MPPredictionPool` shared-memory lifecycle (`share_memory_()`, `terminate()` cleanup).
- Audit `compute_sample_weighted_pinn_loss` (`world_size * N_local / N_global`, empty-shard `0*NaN` guard), `DistributedDataParallel(..., backend="gloo")` gradient equivalence across second-order spatial derivatives (`create_graph=True`), worker failure polling & `p.kill()` cleanup, and RTX 5070 CUDA synchronization (`predict_cuda_gpu` / `train_cuda_gpu` periodic `isfinite` check).

### 3.4 Mandatory PDF Requirements Checklist for Claude
Verify every PS3 MUST-HAVE clause (`WCE_Hackathon_2027_PS3.pdf` §3.1–§3.5):
- `REQ-3.1-01/02`, `REQ-3.2-01` (Core PINN + CLI focus)
- `REQ-3.3-MH-01..06` (PINN, Heat Conduction PDE, Material Properties & BCs, Energy Conservation, Temperature Prediction, Parallel Prediction)
- `REQ-3.4-MH-01..04` (`fields.npz` Distributions, Multi-Time 1D/2D Heat Propagation Visuals, Parallel Training, Performance Benchmarking & Accuracy Parity)
- `REQ-3.5-02` (All 8 dataset metadata items including `initial_temperature`, units, sources)
- Confirm GOOD-TO-HAVE Web UI (`REQ-3.3-GH-01..03`, `REQ-3.4-GH-01..05`) remains strictly untouched (`NOT STARTED`).
