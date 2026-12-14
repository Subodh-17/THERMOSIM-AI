# TASK PROMPT & NEXT-MILESTONE CHARTER — THERMOSIM AI

## Completed: TASK 003 — Repository, Environment and Reference Solver Foundation

**Status:** Complete (`16 passed in 10.28s` inside project-local Python 3.11 `.venv`)  
**Summary:** Initialized Git, created Python 3.11 `.venv` with verified CUDA `torch 2.14.0+cu130` on `NVIDIA GeForce RTX 5070 Laptop GPU`, implemented `thermosim.physics` and `thermosim.reference`, verified $O(\Delta x^2 + \Delta t^2)$ MMS convergence (`1.95`–`2.04`) and First-Law Simpson energy conservation.

## Completed: TASK 003.5 — Independent Scientific and Reproducibility Audit

**Status:** Complete (**PASS**, `20 passed in 11.35s`; `19 passed` portable `-m "not hardware"`; clean-venv lockfile `33` packages resolved in `1.47s`)  
**Reports:** `reports/TASK_003_5_INDEPENDENT_AUDIT.md`, `reports/TASK_003_5_SCIENTIFIC_VERIFICATION.md`, `reports/TASK_003_5_REPRODUCIBILITY_REPORT.md`

---

## Completed: TASK 004 — Core PyTorch PINN Scientific Engine

**Status:** Complete (**`33 passed in 61.03s`**, RTX 5070 CUDA + CPU verified, 4 Phase G independent reviews remediated)  
**Reports:** `reports/TASK_004_IMPLEMENTATION_REPORT.md`, `reports/CUDA_VERIFICATION_REPORT.md`, `reports/PINN_TRAINING_AND_COMPARISON_REPORT.md`

---

## Next Task (Pending Separate Project-Owner Approval): TASK 004F — Parallel Computing & Benchmark Suite

**Objectives for TASK 004F:**
1. Implement `src/thermosim/parallel/` (`runner.py`, `inference_bench.py`, `training_bench.py`, `telemetry.py`) in isolated subprocesses covering `seq_cpu`, P-core pinned `thread_cpu` ($P=8$ vs $P=24$), shared-memory `mp_cpu` (`share_memory_()`), and `cuda_gpu` for **Objective A** (spatiotemporal inference) and **Objective B** (training), plus optional **Objective B2** Jacobi subdomain comparison.
2. Add `Case-1C` and `Case-2B` Adam-only baseline PINN runs cleanly into `experiments/pinn/`.
3. Collect out-of-band `pynvml` + `psutil` telemetry, enforce dimensionless parity $\max|\theta_{\text{cpu}}-\theta_{\text{gpu}}|\le 10^{-5}$ and relative parallel training parity, and generate synchronized speedup & utilization deliverables satisfying `REQ-3.3-MH-06`, `REQ-3.4-MH-03`, and `REQ-3.4-MH-04` prior to Phase 5 web UI work.
