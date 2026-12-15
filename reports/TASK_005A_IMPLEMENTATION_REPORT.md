# TASK 005A — Backend Implementation Report

**Date:** 2026-12-15  
**Base Commit:** `ce98ffb` (uncommitted Task 004F.5–004F.8 working tree preserved untouched; zero git commits/pushes)  
**Module Package:** [`src/thermosim/backend/`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/__init__.py)

---

## 1. Implemented Components

| Component | Purpose & Key Symbols | File Link |
|---|---|---|
| Core lifecycle & caching | `BackendSettings` (env-configurable CORS origins, queue/thread bounds, grid point cap `250,000`, training step cap `2,000`, job timeout `120 s`), `CheckpointCache` (lazy thread-safe loading of `HeatPINN` / `StepLiftedHeatPINN` via `load_pinn_checkpoint` and `clone_pinn_model`), `BackendRuntime` (`ThreadPoolExecutor` + CUDA mutex `gpu_lock`). | [core.py](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py) |
| Strict validation schemas | Pydantic v2 models (`ConfigDict(extra="forbid")`), finite checks, odd-integer Simpson grid validation (`nx, ny, nt >= 3`), SI physical positivity checks (`k, rho, cp, Lx, Ly, t_max > 0`, Kelvin `> 0`), structured `ErrorResponse`, unit-annotated metadata, energy metrics, and comparison payloads. | [schemas.py](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/schemas.py) |
| Simulation orchestration | `SimulationManager` implementing `health`, `system_info`, `list_cases`, `get_case`, non-mutating `_resolve_problem_and_validate`, background execution across `pinn_pretrained` (`HeatPINN` & `StepLiftedHeatPINN`), bounded `pinn_train`, and `reference` (`analytical` / 1D-2D `Crank-Nicolson`), First-Law conservation audit, downsampled `get_results`, `cancel_simulation`, and `compare_with_reference`. | [services.py](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) |
| HTTP endpoints | FastAPI `APIRouter` under `/api` exposing all required health, system, case-discovery, run, status, cancel, metadata, results, and compare routes without blocking the asyncio event loop (`asyncio.to_thread` waits/execution). | [api.py](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/api.py) |
| App factory & middleware | `create_app()` FastAPI factory with async `lifespan` cleanup, CORS middleware, structured JSON handlers for `BackendError`, `RequestValidationError` (`jsonable_encoder` for Python `ValueError` contexts), and `Exception` (`500`), plus `app = create_app()` for Uvicorn. | [app.py](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py) |

---

## 2. Scientific Integrity & Failure Prevention Highlights

1. **Zero Silent Canonical Mutation:** Modifying `material`, `geometry`, `t_max`, `initial_temperature`, `boundary_conditions`, or `dimension` constructs an isolated custom `ProblemSpec` with `is_canonical=False`, `scientifically_validated=False`, and explicit warning disclaimer. Canonical specs and trained checkpoints remain untouched.
2. **Pretrained Weight Mismatch Guard:** Supplying custom physical parameters alongside `execution_mode="pinn_pretrained"` (or `"pinn"`) fails fast with HTTP `422` (`custom_pretrained_mismatch`) instead of silently evaluating canonical nondimensional weights against incompatible $\operatorname{Fo}_{\max}$ or boundary data.
3. **Inapplicable Metric Transparency:** Adiabatic zero-net-energy cases (`Case-1B`, $\Delta U_{\text{ref}} \approx 0$) return `delta_u_rel_diff_at_final = null` with an explanatory note in `limitations`; `Case-1C` exposes reference execution cleanly while returning `checkpoint_unavailable` (`422`) for `pinn_pretrained`; pure reference runs return `boundary_flux_mismatch = null`.
4. **Non-Blocking Event Loop & Pre-Allocation Limits:** Oversized grids, even quadrature counts, and queue exhaustion (`429 too_many_jobs`) are rejected synchronously **before** allocating PyTorch tensors or NumPy arrays, while active solves execute inside background threads leaving `GET /api/health` immediately responsive.
