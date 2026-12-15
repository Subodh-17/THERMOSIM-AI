# TASK 005D — Reliability & Security Audit

**Date:** 2026-12-15  
**Scope Audited:** `src/thermosim/backend/{app,api,core,schemas,services}.py`, `src/thermosim/pinn/model.py`, `frontend/src/api/client.ts`  
**Verification Basis:** Live HTTP security test against running `uvicorn` instance + `test_api_routes_and_validation.py` + `test_fullstack_integration.py`

---

## 1. Security & Reliability Controls Verified

| Area | Control Implemented & Inspected | Verification Result |
|---|---|---|
| **API Schema & Physical Input Validation** | Pydantic v2 `extra="forbid"` on nested models (`MaterialInput`, `GeometryInput`, etc.); `_check_finite` rejects `NaN`/`Inf`; `k, rho, cp, Lx, Ly, t_max > 0`; odd spatial/time grid enforcement (`nx, ny, nt >= 3` odd); Dirichlet/Robin Kelvin positivity check (`> 0 K`). | Invalid inputs return structured `HTTP 422` (`request_validation_error` or domain code) cleanly without traceback leakage. |
| **Resource Limits & Pre-Allocation Guard** | `BackendSettings`: `max_total_grid_points = 250,000`, `max_spatial_dim = 401`, `max_time_steps = 401`, `max_train_adam_steps = 2000`, `max_train_collocation_points = 4096`, `max_queued_jobs = 16`, `max_workers = 2`, `job_timeout_s = 120.0`. | Oversized grids reject pre-allocation (`HTTP 422` `resource_limit_exceeded`); queue saturation rejects (`HTTP 429` `too_many_jobs`). |
| **Cooperative Cancellation & Timeout** | `future.cancel()` for queued jobs + `cancel_event` checked before/after stages and inside each Adam step (`cancel_check` in `train_pinn`); `job_timeout_s` check aborts stalled jobs. | Live UI & integration tests transition running `pinn_train` jobs cleanly to `cancelled`. |
| **Concurrency, GPU Lock & Thread Cleanup** | `CheckpointCache` protected by `threading.Lock()`; CUDA inference, autograd boundary derivatives, `predict_cuda_gpu`, and `train_cuda_gpu` serialized under `self.runtime.gpu_lock`; `lifespan` calls `runtime.shutdown()` cleaning executor & CUDA cache. | 4 concurrent mixed requests passed; `threading.active_count()` returned cleanly to baseline post-shutdown. |
| **Path Traversal & Checkpoint Deserialization** | `get_case` / `_resolve_problem_and_validate` validates `case_id` strictly against canonical whitelist (`get_canonical_case`) before filesystem access; `load_pinn_checkpoint` enforces `torch.load(..., map_location="cpu", weights_only=True)` (no arbitrary pickle execution). | `GET /api/simulations/cases/..%2F..%2Fetc%2Fpasswd` returned `HTTP 404` before touching disk. |
| **CORS, Error Responses & Secret Exposure** | `CORSMiddleware` allows configured origins (defaulting strictly to localhost dev ports, `allow_credentials=False`, `allow_methods=["GET", "POST", "OPTIONS"]`); custom `@exception_handler` strips stack traces (`500` exposes only exception class name); zero hardcoded API keys/secrets/credentials in repo. | Live check: `Origin: http://127.0.0.1:5173` allowed; `Origin: https://evil.example` denied ACAO header; `404` body leaks zero tracebacks. |
| **Frontend Error Handling** | `requestJson()` parses structured backend `ErrorResponse`, maps network failures to actionable `network_unreachable`, surfaces `Backend Offline`, and preserves recovery via navbar button without crashing React tree. | Verified live via `tests/test_frontend_e2e.py` (`10_backend_offline_desktop.png`, `11_backend_reconnected_desktop.png`). |

---

## 2. Residual Operational Risks (Low / Known)
1. **Single-Process In-Memory Job Registry (`max_stored_jobs = 64`):** Job history clears on backend restart and is not persisted across multiple Uvicorn worker processes (`--workers > 1` unsupported; documented for single-workstation local/demo execution per `ADR-026`).
2. **Default Bound-To-Localhost Architecture:** Authentication/rate-limiting middleware is intentionally omitted for local hackathon workstation usage; external public internet hosting without a reverse proxy/auth gateway is out of scope (`TASKS 005C/005D` forbid external deployment).
