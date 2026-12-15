# TASK 006 — Package 3 Unit U1 Implementation Report

**Unit:** U1 — Structured logging (`thermosim.backend`) & sanitized failure messages (`D-07`, `G-22`, `G-29`)  
**Baseline commit:** `cd6a676` (`master`)  
**Files modified in U1:** [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py), [`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py).  
**Added test file:** [`tests/test_backend/test_reliability_logging.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_logging.py).

## Summary of Changes

1. **Structured `thermosim.backend` logging ([`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py), [`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py)):**
   - Added stdlib `logging.getLogger("thermosim.backend")` (`key=value` format) recording `backend_startup`, `admission_rejected`, `job_submitted`, `job_started`, `job_completed`, `job_cancelled`, `job_timeout`, `job_interrupted`, `job_failed` (with full traceback via `log.exception`), `compare_started`, `compare_completed`, `shutdown_started`, `shutdown_completed`, and `unhandled_exception` (with full traceback via `log.exception`).
2. **Sanitized client `execution_failed` error messages (`G-29`, [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py)):**
   - Replaced `f"{type(exc).__name__}: {exc}"` in `_execute_job`'s `except Exception as exc:` handler with `f"Simulation failed: {type(exc).__name__}. See server log for job {job.simulation_id}."`, preventing raw `str(exc)` paths or internal exception details from reaching API clients while logging the full traceback on the server.
