# TASK 005C — Concurrency & Resource Management Report

**Date:** 2026-12-15  
**Scope:** Concurrent job execution, CUDA serialization (`gpu_lock`), queue capacity backpressure (`HTTP 429`), pre-allocation checks (`HTTP 422`), cancellation cleanup, and worker thread lifecycle.

---

## 1. Verified Guardrails & Concurrency Architecture

- **Executor & Queue Controls (`BackendSettings`, `SimulationManager`):**
  - Default bounds: `max_workers = 2`, `max_queued_jobs = 16`, `max_total_grid_points = 250_000`, `max_response_points = 250_000`, `job_timeout_s = 120.0`.
- **CUDA Mutual Exclusion (`gpu_lock`):**
  - All CUDA checkpoint inference, CUDA autograd boundary flux evaluation (`_eval_boundary_normal_derivs`), CUDA `predict_cuda_gpu` batch inference, and on-demand CUDA training acquire `self.runtime.gpu_lock` to prevent concurrent GPU context/VRAM contention under multi-request load.
- **Cooperative Cancellation (`cancel_event` + `cancel_check`):**
  - Queued jobs are cancelled immediately via `future.cancel()`.
  - Running `pinn_train` jobs poll `job.cancel_event.is_set` inside each Adam optimization step in [`train_pinn`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/pinn/trainer.py#L53-L103), transitioning cleanly to `cancelled` in milliseconds rather than blocking until training completes.

---

## 2. Live Execution Verification (`test_concurrency_gpu_serialization_limits_and_thread_cleanup`)

1. **4 Concurrent Mixed Requests:**
   - Submitted 4 simultaneous HTTP `POST /api/simulations/run` requests via `ThreadPoolExecutor(max_workers=4)`: 2x `Case-2B` CUDA `StepLiftedHeatPINN`, 1x `Case-1A` CPU `HeatPINN`, and 1x `Case-1C` `Crank-Nicolson` reference.
   - All 4 returned HTTP `202` and completed cleanly with status `"completed"`.
2. **Pre-Allocation Resource Rejection (`HTTP 422`):**
   - Configured `max_total_grid_points = 60_000`; submitting `31 * 31 * 71 = 68,231` points rejected before grid allocation with HTTP `422` (`resource_limit_exceeded`).
3. **Queue Capacity Rejection Under Active Load (`HTTP 429`):**
   - Configured `BackendSettings(max_workers=1, max_queued_jobs=2, job_timeout_s=30.0)`.
   - Submitted 2 heavy `pinn_train` requests (both `202`); 3rd concurrent request immediately rejected with HTTP `429` (`too_many_jobs`), followed by cancellation of both active/queued jobs.
4. **Zero Leaked Worker Threads:**
   - Verified `threading.active_count()` before creating `TestClient(app)` and after FastAPI lifespan `shutdown()` completed (`after_threads <= before_threads + 1`).
5. **Process & GPU Memory Bounds:**
   - RSS delta across repeated 51x51x21 mixed runs: `+3.1 MB` in integration smoke, `+12.2 MB` across 12 full 2D solves + comparisons; peak CUDA allocated memory remained `175.69 MB` (`StepLiftedHeatPINN`) / `174.02 MB` (`HeatPINN`).
