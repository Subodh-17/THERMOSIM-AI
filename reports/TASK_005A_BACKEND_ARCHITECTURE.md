# TASK 005A — Pre-Implementation & Backend Architecture Report

**Date:** 2026-12-15  
**Project:** THERMOSIM AI (WCE Hackathon 2027 Problem Statement 3)  
**Scope:** Preflight safety verification and production FastAPI backend architecture (`src/thermosim/backend/`) built around the validated PINN, reference-solver, physics, and parallel compute engine.

---

## 1. Preflight Repository & Governance Verification

1. **Git State (`HEAD`, Branch, & Uncommitted Changes Preservation):**
   - Active branch: `master`
   - Base commit (`HEAD`): `ce98ffbcadf2ffb91eb8095bd00d1014a994dcd0`
   - Working tree status prior to TASK 005A: contains verified uncommitted Task 004F.5–004F.8 deliverables (`M` across `src/thermosim/{pinn,parallel}/`, `experiments/`, `tests/`, `DECISIONS.md` (`ADR-025`), `PROGRESS.md`, `PS3_REQUIREMENTS_TRACEABILITY.md`, and untracked canonical evidence under `experiments/pinn/outputs/`, `experiments/benchmarks/outputs/`, `tests/test_pinn/test_step_lifted_integration.py`, and `reports/TASK_004F*`).
   - Governance compliance: all pre-existing uncommitted files and historical checkpoints (`Case-2B_p1_previous_canonical` `384763f4b6cb95e6`, `Case-2B_p15` `61c57249ff90c0d9`, `C1..C3`, `outputs_legacy_mlp_backup/`) are preserved untouched; no `git commit`, `git push`, or deployment actions are performed.

2. **Controlling Primary Source Verification:**
   - [`WCE_Hackathon_2027_PS3.pdf`](file:///f:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) SHA-256: `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` (verified identical, unaltered).
   - Requirement classification strictly preserves MUST-HAVE (PINN physics/equations/BCs/conservation/prediction/parallel computation + temperature prediction/propagation visuals/parallel training/benchmarking + §3.5 metadata) vs GOOD-TO-HAVE (PINN-based application, interactive inputs, animated heat propagation, reference comparison plots, multiple physical configurations, 2D/3D visualizations).

3. **Canonical Engine & Checkpoints Inventory:**
   - **Canonical specs** (`thermosim.physics`): `Case-0`, `Case-1A`, `Case-1B`, `Case-1C`, `Case-2A`, `Case-2B`.
   - **Trained canonical PINN checkpoints** (`experiments/pinn/outputs/`):
     - `Case-0` (`HeatPINN`, `mlp`)
     - `Case-1A` (`HeatPINN`, `mlp`)
     - `Case-1B` (`HeatPINN`, `mlp`)
     - `Case-2A` (`HeatPINN`, `mlp`)
     - `Case-2B` (`StepLiftedHeatPINN`, `step_lifted`, SHA-256 `67861bf81e55c8f6...`, promoted per ADR-025)
     - Note: `Case-1C` is analytical/FDM reference-only (no canonical PINN checkpoint trained).
   - **Installed runtime environment (`.venv`, Python `3.11.0`):** `fastapi 0.141.1`, `uvicorn 0.52.4`, `pydantic 2.13.5`, `httpx 0.28.1`, `starlette 1.6.0`, `torch 2.14.0+cu130`, `numpy 2.4.6`, `scipy 1.17.1`. Zero new third-party dependencies or external queues (Redis/Celery) are required.

4. **Reusable Engine APIs Inspected:**
   - `thermosim.physics`: `get_canonical_case`, `list_canonical_cases`, `ProblemSpec`, `MaterialProperties`, `BoundaryCondition`, `compute_error_metrics`, `audit_energy_conservation`.
   - `thermosim.reference`: `evaluate_analytical`, `solve_reference`, `ReferenceSolution`.
   - `thermosim.pinn`: `PINNConfig`, `load_pinn_checkpoint`, `build_pinn_model`, `train_pinn`, `evaluate_pinn_against_reference`, `audit_pinn_energy_convergence`, `enforce_tf32_off`.
   - `thermosim.parallel`: `predict_seq_cpu`, `predict_thread_cpu`, `predict_cuda_gpu`, `train_seq_cpu`, `train_cuda_gpu`, `detect_cpu_topology`.

---

## 2. Modular Backend Architecture (`src/thermosim/backend/`)

To follow repository conventions (`src/thermosim/{physics,reference,pinn,parallel}/`), the FastAPI backend is organized as `src/thermosim/backend/`:

```text
src/thermosim/backend/
  __init__.py      # Public package exports (create_app, BackendSettings, SimulationManager)
  core.py          # Configuration, resource bounds, model checkpoint cache, GPU/worker synchronization, CORS
  schemas.py       # Strict Pydantic v2 contracts with physical units, provenance, and structured error payloads
  services.py      # Simulation orchestration (pinn_pretrained, pinn_train, reference, compare, cancel, timeout)
  api.py           # Versioned /api FastAPI routers (health, system, cases, run, status, results, metadata, compare)
  app.py           # FastAPI application factory, lifespan manager, CORS, global structured exception handlers
```

### Key Architectural Decisions & Safety Controls

1. **In-Memory Checkpoint Cache & Safe Lifecycle (`CheckpointCache`):**
   - Canonical models (`HeatPINN` and `StepLiftedHeatPINN`) are loaded once lazily via `load_pinn_checkpoint(...)` on demand (and cached keyed by `(case_id, target_device)` using `clone_pinn_model` when device differs), avoiding repeated disk I/O and deserialization per HTTP request.
   - Cache clears cleanly during FastAPI lifespan shutdown (`torch.cuda.empty_cache()` when CUDA was used).

2. **Non-Blocking Execution, Concurrency Limits & GPU Serialization:**
   - FastAPI HTTP handlers remain strictly non-blocking: simulations run inside a bounded background `ThreadPoolExecutor` (`max_concurrent_jobs`, plus `asyncio` integration for clean waiting/polling).
   - A dedicated GPU mutex (`threading.Lock`) prevents conflicting concurrent CUDA workloads (`RTX 5070 Laptop GPU`, ~8 GB VRAM) while CPU reference or CPU inference runs smoothly without contending with GPU allocations.
   - Requests are validated **before** allocating tensors or grids via hard upper limits:
     - Odd grid dimensions `>= 3` (`nx, ny, nt` required for Simpson quadrature), `max_total_points` (`<= 250_000` for HTTP API responsiveness, preventing OOM/giant JSON payloads; bounded downsampling/stride controls for results serialization).
     - `pinn_train` budget caps (`max_adam_steps <= 2000`, `max_coll_points <= 4096`) + per-job execution timeout (`default 120 s`) + cancellation tokens checked between training/evaluation stages.

3. **Strict Canonical Integrity & Scientific Honesty:**
   - Canonical cases cannot be mutated silently: when any custom override (`material`, `geometry`, `t_max`, `initial_temperature`, or `boundary_conditions`) is provided:
     - `is_canonical` becomes `False` and `scientifically_validated` becomes `False`.
     - `pinn_pretrained` rejects custom overrides with HTTP `422` (canonical weights are strictly tied to canonical $\operatorname{Fo}_{\max}$ and BCs); users must explicitly select `"reference"` or `"pinn_train"`.
     - Unavailable or inapplicable metrics (e.g., reference metrics prior to `POST /compare`, or boundary flux mismatch when solving pure FDM without autograd derivatives, or `Case-1C` canonical PINN checkpoint) return explicit `null` + explanatory note — **never `0.0`**.
   - Every response carries full physical units (`m`, `s`, `K`, `W/(m*K)`, `kg/m^3`, `J/(kg*K)`, `J`, `W/m^2`), governing equation (`rho * cp * dT/dt = div(k * grad(T)) + q'''`), `model_type`, `checkpoint_sha256`, compute `device`, and `allow_tf32=False` provenance.

4. **Frontend Integration Readiness (`TASK 005B` Compatibility):**
   - Configurable CORS (`http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:3000`, env-overridable via `THERMOSIM_CORS_ORIGINS`).
   - Built-in FastAPI OpenAPI docs (`/docs`, `/redoc`, `/openapi.json`).
   - Consistent structured error envelope (`{"error": {"code": ..., "message": ..., "details": ...}}`) across validation errors (`422`), missing jobs/cases (`404`), unsupported combinations (`400`/`422`), resource limits/concurrency conflicts (`429`/`503`), and internal failures (`500`).
