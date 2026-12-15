# Parallel Computing & Benchmark Specification — THERMOSIM AI (Rev 2)

**Status:** Phase 2 Specification (Remediated after EGM & Claude Pro Audits)  
**Authority:** [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) — **MUST-HAVE** Sections 3.3 & 3.4

> **Symbol & Integrity Rules:**
> - Wall-clock execution time is denoted $\tau_{\text{wall}}$ (with $\tau_{\text{seq}}, \tau_{\text{par}}, \tau_{\text{train}}, \tau_{\text{infer}}$) so it never collides with temperature $T$.
> - No speedup number may be claimed without synchronized measurements on identical workloads and verified accuracy parity.

---

## 1. Dual Organizer Objectives & Clean Mode Matrix

To satisfy PDF Sections 3.3 and 3.4 without combinatorial benchmark bloat (`egm-zoom-out`), benchmark **3 primary execution modes** across **2 standardized single-domain workloads** (plus 1 optional decomposed XPINN comparison):

### 1.1 Objective A — Parallel Spatial-Temporal Prediction (Inference)
Evaluate **identical trained weights** (`float32`, TF32 disabled) over dense space-time grids:
1. `seq_cpu`: Single OS subprocess with `torch.set_num_threads(1)`, `torch.set_num_interop_threads(1)`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`.
2. `thread_cpu` & `mp_cpu`:
   - `thread_cpu`: Single subprocess with intra-op threads $P \in \{8, 24\}$ (`P=8` isolates Performance cores on `i9-14900HX`; `P=24` tests full hybrid P+E cores).
   - `mp_cpu`: Persistent `spawn` worker pool of $W \in \{4, 8\}$ processes (`torch.set_num_threads(1)` per worker) reading coordinate chunks from **shared memory** (`torch.Tensor.share_memory_()`) to eliminate Windows pickling overhead.
3. `cuda_gpu`: Batched evaluation on `NVIDIA GeForce RTX 5070 Laptop GPU` (`batch_size = 131072` coordinates per chunk to keep peak VRAM well under `1 GiB` of `8151 MiB`). Report **both**:
   - $\tau_{\text{infer,compute}}$ (GPU-resident tensor evaluation)
   - $\tau_{\text{infer,e2e}}$ (including CPU$\to$GPU H2D copy + GPU$\to$CPU D2H copy).

### 1.2 Objective B — Parallel Model Training
Train **identical initial CPU-seeded `state_dict` and identical Sobol collocation points** (`PINN_TRAINING_SPECIFICATION.md` §4.4):
1. `seq_cpu`: Single-thread CPU baseline (`threads=1, interop=1`).
2. `thread_cpu`: Multi-threaded CPU (`P=8` P-core run and `P=24` full-core run).
3. `cuda_gpu`: Batched autograd training on `RTX 5070 Laptop GPU`.
4. **Optional Objective B2 — Subdomain Decomposed Training (GOOD-TO-HAVE `REQ-3.3-GH-01`):**
   - Compare `seq_subdomain` vs `mp_cpu_subdomain` on the **exact same 2- or 4-subdomain frozen-interface Schwarz algorithm** (splitting `Case-2B` along $x$ into $K=2$ or $K=4$ strips, each MLP `[3, 64, 64, 64, 1]`, $N_{\text{if}} = 256$ per interface, syncing detached boundary values & normal derivatives $\text{sg}(\theta^{(m)}, \nabla\theta^{(m)}\cdot\mathbf{n})$ via shared memory/IPC every $E_{\text{sync}} = 50$ Adam epochs for $2{,}000$ total epochs). *(Single-process `cuda_stream_subdomain` is excluded due to Python GIL autograd serialization.)*

---

## 2. Synchronized Timing, Isolation & Warm-Up Protocol **[Engineering Proposal]**

1. **Subprocess Isolation Per Mode:** Execute each mode in a **fresh Python subprocess** so `torch.set_num_interop_threads(1)` and environment variables (`OMP_NUM_THREADS`) take effect cleanly without `RuntimeError`.
2. **Mandatory CUDA Synchronization:**
   ```python
   torch.cuda.synchronize()
   t0 = time.perf_counter()
   # ... GPU training or inference ...
   torch.cuda.synchronize()
   t1 = time.perf_counter()
   ```
3. **Peak Memory Reset Before Every Trial:**
   Call `torch.cuda.reset_peak_memory_stats()` immediately before each timed GPU trial so `max_memory_allocated()` reflects that single trial rather than process-lifetime cumulative peaks.
4. **Warm-Up vs Cold-Start Reporting:**
   - **Cold-Start Run (Trial 0):** Timed separately (includes CUDA context init or Windows `spawn` pool startup).
   - **Warm Steady-State Runs:** Inference runs **$n = 5$** repeated trials after 1 warm-up pass; Training runs **$n = 3$** repeated trials (with 1 brief 10-step warm-up pass prior to timing so CUDA kernels are cached, while initial weights are reloaded identically for each timed trial). Report **median, mean, std, min, max**.
   - **Speedup Formula:**
     $$\text{Speedup} = \frac{\tau_{\text{seq,median}}}{\tau_{\text{par,median}}}, \qquad \text{Efficiency} = \frac{\text{Speedup}}{P} \times 100\%$$
     *(Report Speedup for both Warm Compute Time and Cold-Start End-to-End Time transparently.)*

---

## 3. Standardized Benchmark Workloads **[Engineering Proposal]**

| Workload | Case & Network | Training Budget | Inference Grid |
|---|---|---|---|
| **Workload 1 (1D Baseline)** | `Case-1A`, MLP `[2, 64, 64, 64, 64, 1]` | $N_r=4{,}096, N_{\text{ic}}=256, N_{\text{bc}}=512$; $5{,}000$ Adam steps | $N_{\text{pts}} = 200{,}000$ ($2{,}000 \times 100$) |
| **Workload 2 (2D Primary)** | `Case-2B`, MLP `[3, 128, 128, 128, 128, 1]` | $N_r=16{,}384, N_{\text{ic}}=1{,}024, N_{\text{bc}}=2{,}048$; $8{,}000$ Adam steps | $N_{\text{pts}} = 1{,}000{,}000$ ($100 \times 100 \times 100$) |

*(Note: If `seq_cpu` training of Workload 2 at $8{,}000$ steps exceeds a practical single-run wall-clock budget, log exact per-1{,}000-step throughput across full $8{,}000$ steps or measure full `seq_cpu` once with $n=3$ repeats if under ~15 minutes; never extrapolate fake speedup without stating exact measured scope!)*

---

### 3.1 Amendment — Controlled Training Protocol (ADR-021, Task 004F.5 audit F-04/F-05/F-07/F-09)
Supersedes the training repeat count and step budgets above for **throughput** benchmarking:
- Fixed step budgets: `Case-1A` 500 Adam steps, `Case-2B` 50 Adam steps (per-step cost is constant, so speedup at a fixed budget equals speedup at the full budget for identical optimization work).
- 5 interleaved rounds; each round runs every mode once in a fresh subprocess (one cold + one warm run, warm timed), mode order rotated each round, 5 s cooldown between subprocesses.
- Speedup = median(seq warm) / median(mode warm), same statistic on both sides, with a percentile-bootstrap 95% CI. A sequential-baseline CV above 5% marks every speedup of that workload `UNRELIABLE`.
- The sequential baseline is pinned to the second P-core (logical CPU 2), not CPU 0; GPU training pins its dispatching process to the P-cores.
- Training-row accuracy columns are a cross-mode parity check only. Reaching the case acceptance gates is shown by the canonical checkpoints, not by throughput runs (the §4 "all modes must pass the case acceptance threshold" clause is replaced by parity agreement).
- The power plan and AC state are recorded per workload, and GPU temperature and SM clock per trial.

---

## 4. Resource Telemetry & Accuracy Parity Gates **[Engineering Proposal]**

> **Amended (ADR-021):** telemetry runs in a separate OS process pinned to the last E-core, never inside the timed process. CPU % = process-tree CPU time / wall (100 = one logical core). GPU % is NVML busy time, labelled "GPU busy %", not SM utilization.


1. **Telemetry Collected (50 ms polling thread via `psutil` / NVML `pynvml` or `nvidia-smi`):**
   - CPU utilization (%) and summed process-tree RSS RAM (MiB) across all worker PIDs.
   - GPU utilization (%) and Peak CUDA Allocated / Reserved VRAM (MiB).
2. **Prediction & Training Accuracy Parity Gates (Mandatory):**
   - **Inference Parity (Identical Weights):** On dimensionless $\theta$ (eliminating Kelvin-offset `float32` ULP failure `B1`):
     $$\max_i |\theta_{\text{cpu}, i} - \theta_{\text{gpu}, i}| \le 10^{-5} \quad \Longleftrightarrow \quad \max_i |T_{\text{cpu}, i} - T_{\text{gpu}, i}| \le 10^{-5}\,\Delta T_{\text{ref}}$$
   - **Training Parity (Across `seq_cpu`, `thread_cpu`, `cuda_gpu` over $n=3$ seeds):**
     - All modes must pass the case acceptance threshold ($e_{L_2,\Delta T} \le 2.0\%$ / $3.0\%$ and $\varepsilon_E \le 1.0\%$ / $1.5\%$).
     - Mean accuracy difference across modes: $|\bar{e}_{L_2,\Delta T}^{\text{par}} - \bar{e}_{L_2,\Delta T}^{\text{seq}}| \le 0.5\%$ absolute, with zero NaN/Inf runs.
