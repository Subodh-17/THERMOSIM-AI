# TASK PROMPT & NEXT-MILESTONE CHARTER — THERMOSIM AI

## Completed: TASK 003 — Repository, Environment and Reference Solver Foundation

**Status:** Complete (`16 passed in 10.28s` inside project-local Python 3.11 `.venv`)  
**Summary:** Initialized Git, created Python 3.11 `.venv` with verified CUDA `torch 2.14.0+cu130` on `NVIDIA GeForce RTX 5070 Laptop GPU`, implemented `thermosim.physics` and `thermosim.reference`, verified $O(\Delta x^2 + \Delta t^2)$ MMS convergence (`1.95`–`2.04`) and First-Law Simpson energy conservation.

## Completed: TASK 003.5 — Independent Scientific and Reproducibility Audit

**Status:** Complete (**PASS**, `20 passed in 11.35s`; `19 passed` portable `-m "not hardware"`; clean-venv lockfile `33` packages resolved in `1.47s`)  
**Reports:** `reports/TASK_003_5_INDEPENDENT_AUDIT.md`, `reports/TASK_003_5_SCIENTIFIC_VERIFICATION.md`, `reports/TASK_003_5_REPRODUCIBILITY_REPORT.md`

---

## Next Task (Pending Separate Project-Owner Approval): TASK 004 — Core PyTorch PINN & Parallel Benchmarking

**Objectives for TASK 004:**
1. Implement `src/thermosim/pinn/` (dimensionless `tanh` MLP, Sobol sampler, autograd PDE/IC/BC losses, TF32 runtime-off assertion, Adam + optional `float64` L-BFGS, CPU-seeded shared initialization).
2. Validate PINN predictions against TASK 003 reference solvers (`e_L2_dT` and First-Law Simpson `audit_energy_conservation` within Rev 2 tolerances).
3. Implement `src/thermosim/parallel/` and isolated-subprocess benchmark runner (`seq_cpu`, `thread_cpu` $P \in \{8, 24\}$, shared-memory `mp_cpu`, `cuda_gpu`) covering both **Objective A** (spatiotemporal inference) and **Objective B** (model training) with `torch.cuda.synchronize()`, `reset_peak_memory_stats()`, telemetry, and accuracy-parity assertions.
4. Generate `matplotlib` heat propagation visuals and benchmark plots satisfying MUST-HAVE deliverables prior to any optional Phase 5 web UI work.
