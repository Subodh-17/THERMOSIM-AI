# TASK 004F — Pre-Implementation Audit & Preflight Report

**Date:** 2026-12-14  
**Workspace:** `F:\wce 2027 thermosim AI\`  
**Authority:** [`WCE_Hackathon_2027_PS3.pdf`](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) (`69,179` bytes, verified intact)  

---

## 1. Git Baseline & Repository Integrity Check

- **Branch:** `master`
- **HEAD Commit:** `abe8864` (`feat(pinn): complete Task 004 dimensionless PINN core, CUDA validation, and Phase G audit fixes`), preceded by `8e7c51a` (Task 003.5) and `3fb6790` (Tasks 001–003).
- **Working Tree State at Preflight Start:** Contained strictly the 5 completed **Task 004.5** PDF compliance audit deliverables (`DECISIONS.md`, `PROGRESS.md`, `docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md`, `reports/TASK_004_5_PDF_SENTENCE_LEVEL_AUDIT.md`, `reports/TASK_004_5_REQUIREMENT_GAP_REGISTER.md`) and zero unexplained code changes. Zero reference solver or physics files were modified.

---

## 2. Live Hardware, Topology & Environment Verification

| Probe | Verified Measurement |
|---|---|
| **OS / Platform** | Windows 11 64-bit |
| **CPU** | `Intel(R) Core(TM) i9-14900HX` — `24` physical cores / `32` logical processors |
| **Verified Core Topology (`GetLogicalProcessorInformationEx`)** | **8 Physical P-cores** (`EfficiencyClass > 0`): `[[0, 1], [2, 3], [4, 5], [6, 7], [8, 9], [10, 11], [12, 13], [14, 15]]` (physical IDs `[0, 2, 4, 6, 8, 10, 12, 14]`); **16 E-cores**: `[16]..[31]` |
| **System RAM** | `31.64 GB` (`psutil 7.2.2`) |
| **GPU & VRAM** | `NVIDIA GeForce RTX 5070 Laptop GPU` — `8150.6 MB` total VRAM (`6999.0 MB` free pre-run via `torch.cuda.mem_get_info(0)`) |
| **Python / PyTorch** | `.venv\Scripts\python.exe` — Python `3.11.0`, `torch 2.14.0+cu130` (`CUDA 13.0`) |
| **CUDA Autograd & TF32 Policy** | `enforce_tf32_off()` passed; `torch.autograd.grad((x**3).sum(), x)` returned `[12.0, 27.0]` |
| **Multiprocessing & Distributed** | Windows `spawn` start method; `torch.distributed.is_gloo_available() == True`. `file:///` `init_process_group` avoids Windows/Docker `kubernetes.docker.internal` DNS warnings; `_DDPWrapper` + `ComputePINNLosses` verified identical rank 0/1 gradients (`95.987556`) under `gloo` DDP `spawn`. |
| **Telemetry Availability** | `psutil 7.2.2` available; `pynvml`/`nvidia_smi` Python packages are `False`, while Windows driver library `C:\Windows\System32\nvml.dll` is present and verified via `ctypes` (`nvmlInit_v2` rc=`0`, `nvmlDeviceGetUtilizationRates` rc=`0`). |

---

## 3. Baseline Test & Canonical Experiment Verification

- **Unit & Spec Tests (`pytest -q tests/test_environment_and_specs.py tests/test_pinn/test_pinn_autograd_and_losses.py`):** **`11 passed in 4.62s`**.
- **Canonical Checkpoint Scientific Validation (`pytest -q tests/test_pinn/test_pinn_scientific_validation.py -k "test_canonical_checkpoints"`):** **`5 passed, 2 deselected in 5.78s`**.
- **Canonical Metrics Verified on Disk:**
  - `Case-0`: $e_{L_2,\Delta T}=0.0468\%$, $\max\varepsilon_E=0.0146\%$, `153.65 MB`, `119.23 s`.
  - `Case-1A`: $e_{L_2,\Delta T}=0.1998\%$, $\max\varepsilon_E=0.6970\%$, `103.42 MB`, `135.14 s` (plus `ablation_case1a_lbfgs` at `1.511%` peak across the `0.01*E_scale` jump).
  - `Case-1B`: $e_{L_2,\Delta T}=0.0294\%$, $\max\varepsilon_E=0.0018\%$, `143.77 MB`, `69.31 s`.
  - `Case-2A`: $e_{L_2,\Delta T}=0.0852\%$, $\max\varepsilon_E=0.0280\%$, `1101.82 MB`, `365.33 s`.
  - `Case-2B`: $e_{L_2,\Delta T}=0.8108\%$, post-step $\max\varepsilon_E=1.2319\%$, `1101.98 MB`, `423.18 s` (live full-interval probe: PINN `0.2419` vs 2D CN reference solver `full_max = 0.2720` at `nt=101` and `0.2604` at `nt=201` due to the $t^{-1/2}$ $(x=0, t=0)$ step-Dirichlet startup singularity; `boundary_flux_rmse` = `{right: 36.69, bottom: 120.71, top: 36.01} W/m^2`).

---

## 4. Phase B–H Implementation & Validation Plan

1. **Phase B (`src/thermosim/parallel/`):** Implement `config.py` (CPU topology discovery, P-core affinity helper, validated thread/worker configs), `telemetry.py` (`psutil` RSS/CPU + `nvml.dll` `ctypes` GPU util + CUDA peak allocated/reserved VRAM), `prediction.py` (`seq_cpu`, `thread_cpu` with `ThreadPoolExecutor` / PyTorch intra-op separation without oversubscription, `mp_cpu` persistent `spawn` pool with `torch.Tensor.share_memory_()` input & output buffers preserving exact ordering and completeness, and `cuda_gpu` batched GPU prediction), `results.py`, and `benchmark.py`.
2. **Phase C (`src/thermosim/parallel/training.py`):** Implement `train_seq_cpu` and `train_ddp_cpu` (Windows-safe `file:///` `gloo` `DistributedDataParallel` wrapping a `SampleWeightedLossModule` that weights each rank's PDE/IC/Dirichlet/Neumann/Robin terms by `world_size * local_count / global_count` so uneven partitions match the global single-process objective identically!), alongside `train_cuda_gpu` baseline (`RTX 5070`), documenting L-BFGS/Adam scope explicitly.
3. **Phases E–H (MUST-HAVE Gap Closure):**
   - `Case-2B` full-interval investigation (`solve_reference` conservation + boundary flux signs + quadrature + startup effects).
   - Export `fields.npz` with complete documented schema & reload verification.
   - Upgrade 2D `plot_pinn_diagnostics` to multi-timestamp propagation filmstrips (`t = 0, T/4, T/2, 3T/4, T`, shared color scale, clean layout spacing).
   - Add full §3.5 provenance (`initial_temperature` spatial summary + units + IC expression/kind + coordinate/time/temperature units) in `ProblemSpec.case_manifest()` and `ReferenceSolution` / `manifest.json` without breaking backward compatibility.
   - Persist `full_interval_max_energy_imbalance`, `post_step_max_energy_imbalance`, per-boundary integrated heat transfers `Q_bdry_by_face`, and `boundary_flux_rmse` across all canonical runs.
