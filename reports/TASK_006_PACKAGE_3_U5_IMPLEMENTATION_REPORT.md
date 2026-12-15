# TASK 006 — Package 3 Unit U5 Implementation Report

**Unit:** U5 — Bounded graceful shutdown (`D-05`)  
**Baseline commit:** `cd6a676` (`master`)  
**Files modified:** [`core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py) (`+12/-3`), [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) (`+27`), [`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py) (`+6/-2`).  
**Added test file:** [`tests/test_backend/test_reliability_shutdown.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_shutdown.py).

## Summary of Changes

1. **`BackendSettings.shutdown_grace_s` & bounded `BackendRuntime.shutdown` ([`core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L107-L108)):**
   - Added `shutdown_grace_s: float = 10.0` to `BackendSettings`.
   - Updated `BackendRuntime.shutdown(grace_s=None, running_futures=None)` to call `executor.shutdown(wait=False, cancel_futures=True)`, wait up to `grace_s` via `concurrent.futures.wait(running_futures, timeout=timeout)` for running jobs, and then clear the checkpoint cache.
2. **`SimulationManager.shutdown` ([`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py)):**
   - Under `_jobs_lock`, sets `abort_reason="shutdown"` and `cancel_event.set()` on every `queued`/`running` job; cancels queued futures immediately as `failed/interrupted/job_interrupted` and sets `done_event`; collects live running futures and delegates bounded join + cache cleanup to `runtime.shutdown(...)`.
3. **Lifespan coordination ([`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py#L24-L34)):**
   - Updated FastAPI `lifespan` teardown to invoke `manager.shutdown()` first, with `runtime.shutdown()` in a nested `finally` guard.
