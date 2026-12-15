# TASK 006 — Package 3 Unit U4 Implementation Report

**Unit:** U4 — Bounded compare admission control & health telemetry (`D-04`, partial `D-13`)  
**Baseline commit:** `cd6a676` (`master`)  
**Files modified in U4:** [`core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py), [`schemas.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/schemas.py), [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py), [`api.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/api.py).  
**Added test file:** [`tests/test_backend/test_reliability_compare_admission.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_compare_admission.py).

## Summary of Changes

1. **Settings & bounded semaphore (`BackendSettings` / `BackendRuntime`, [`core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L109-L110)):**
   - Added `max_concurrent_compares: int = 2` to `BackendSettings`.
   - Added `compare_slots = threading.BoundedSemaphore(max(1, self.settings.max_concurrent_compares))` plus synchronized `try_acquire_compare()`, `release_compare()`, and `compares_in_flight` property on `BackendRuntime`.
2. **Health schema & reporting ([`schemas.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/schemas.py#L34), [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py)):**
   - Added additive `compares_in_flight: int = 0` field to `HealthResponse` and populated it in `SimulationManager.health()`.
3. **Compare route backpressure ([`api.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/api.py#L102-L118)):**
   - Acquired `manager.runtime.try_acquire_compare()` non-blocking in `compare_simulation` (`429 too_many_compares` when saturated) with guaranteed `release_compare()` in `finally`.
