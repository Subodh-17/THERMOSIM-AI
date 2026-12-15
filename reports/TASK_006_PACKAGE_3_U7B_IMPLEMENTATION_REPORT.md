# TASK 006 — Package 3 Unit U7b Implementation Report

**Unit:** U7b — Write-through job lifecycle, startup recovery, and eviction `410` handling (`D-01` status/metadata part, `D-08`)  
**Baseline commit:** `cd6a676` (`master`)  
**Files modified in U7b:** [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py), [`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py), [`schemas.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/schemas.py), and [`store.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py) (`evict()` selection fix so expired completed rows without `.npz` still transition to `results_expired=1`).  
**Added test file:** [`tests/test_backend/test_reliability_persistence.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_persistence.py).

## Summary of Changes

1. **Lifespan store lifecycle & startup recovery ([`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py#L28-L82)):**
   - When `cfg.runs_dir is not None`, `lifespan` opens `JobStore.open(cfg.runs_dir)`, runs `store.recover()`, logs `store_recovery` when interrupted/orphan work existed, wires `store` + `recovered_interrupted_jobs` into `SimulationManager`, and closes `store` cleanly in the outer `finally` block after `manager.shutdown()` and `runtime.shutdown()`.
2. **Additive health telemetry ([`schemas.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/schemas.py#L31-L36), [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py)):**
   - Added `store: Literal["ok", "disabled", "error"] = "disabled"` and `recovered_interrupted_jobs: int = 0` to `HealthResponse`.
3. **Write-through transitions & read fallback ([`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py)):**
   - `submit_simulation` inserts the validated `request_json` + initial status row into `store`.
   - `_transition_locked` writes lifecycle changes through to `store.transition(...)`, persisting `metadata_json` and `snapshot_json` on commit without recomputing assessments later.
   - `_evict_store()` enforces `max_stored_jobs` (`max_results=64`) and `max_job_history` (`1000`) on every terminal transition.
   - `get_status`, `get_metadata`, `cancel_simulation`, `get_results`, and `compare_with_reference` fall back to `store` on memory misses, returning `200` for retained status/metadata, `410 simulation_results_expired` when evicted beyond `max_stored_jobs`, and `404 simulation_not_found` for unknown IDs.
