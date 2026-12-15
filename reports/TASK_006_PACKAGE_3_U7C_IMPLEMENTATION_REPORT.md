# TASK 006 — Package 3 Unit U7c Implementation Report

**Unit:** U7c — Durable `.npz` result persistence, SHA-256 verification, and lazy reload (`D-01` data part, `R-03`, `R-05`, `R-13`)  
**Baseline commit:** `cd6a676` (`master`)  
**Files modified in U7c:** [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py), [`store.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py).  
**Updated test file:** [`tests/test_backend/test_reliability_persistence.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_persistence.py).

## Summary of Changes

1. **Pre-commit atomic `.npz` persistence ([`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py), [`store.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py)):**
   - `_execute_job` now writes `.npz` (`x`, `y`, `t`, `T_field`) via `store.put_result(...)` (`tmp -> flush -> os.fsync -> os.replace`) **before** acquiring `_jobs_lock` to transition `status` to `"completed"`.
   - `store.put_result` cleans `.tmp` on any `OSError`/write error, and late aborts after `put_result` unlink the unreferenced `.npz` cleanly before raising `InterruptedError`.
2. **Shared lazy reload & fail-closed verification ([`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py)):**
   - Added `_load_completed_snapshot(sim_id, need_problem=False)` shared by both `get_results` and `compare_with_reference`.
   - On memory cache miss, verifies DB status (`404` unknown, `409` not completed, `410` expired), calls `store.load_result(sim_id)` (`409 simulation_results_corrupt` on SHA-256 mismatch or missing/malformed archive), parses stored `metadata_json` and `snapshot_json` without recomputing validation gates (`R-05`), and reconstructs `ProblemSpec` deterministically from `request_json` via `_resolve_problem_and_validate`.
   - Added `JobStore.update_validation(...)` so monotonic in-memory validation write-back during `/compare` also updates the persisted `completed` metadata row consistently across restarts.
