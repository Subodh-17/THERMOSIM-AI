# TASK 006 — Package 3 Unit U6 Implementation Report

**Unit:** U6 — `BackendSettings.from_env()`, startup validation, effective-settings logging, and test-harness isolation (`D-12`, `R-01`)  
**Baseline commit:** `cd6a676` (`master`)  
**Files modified in U6:** [`core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py), [`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py), [`README.md`](file:///f:/wce%202027%20thermosim%20AI/README.md), and live uvicorn launches in [`test_frontend_e2e.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_frontend_e2e.py), [`test_package2r_frontend.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_package2r_frontend.py), [`test_package2s_frontend.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_package2s_frontend.py), [`test_api_routes_and_validation.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_api_routes_and_validation.py), and [`test_reliability_shutdown.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_shutdown.py).  
**Added test file:** [`tests/test_backend/test_reliability_settings.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_settings.py).

## Summary of Changes

1. **Environment-driven `BackendSettings` ([`core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L46-L250)):**
   - Added fields `runs_dir: Path | None = None`, `max_job_history: int = 1000`, `torch_threads: int | None = None`, and `log_level: str = "INFO"`.
   - Direct `BackendSettings()` retains `runs_dir=None` (in-memory) so all existing non-persistence tests remain isolated from `<repo>/runs/`.
   - Added strict `BackendSettings.__post_init__` and `BackendSettings.from_env()` reading and validating `THERMOSIM_RUNS_DIR` (defaults to `<repo>/runs/backend`; empty/whitespace disables persistence), `THERMOSIM_OUTPUTS_DIR` (verifies at least one canonical checkpoint is present), `THERMOSIM_MAX_WORKERS`, `THERMOSIM_MAX_QUEUED_JOBS`, `THERMOSIM_MAX_CONCURRENT_COMPARES`, `THERMOSIM_MAX_STORED_JOBS`, `THERMOSIM_MAX_JOB_HISTORY`, `THERMOSIM_JOB_TIMEOUT_S`, `THERMOSIM_SHUTDOWN_GRACE_S`, `THERMOSIM_TORCH_THREADS`, `THERMOSIM_LOG_LEVEL`, and `THERMOSIM_CORS_ORIGINS`.
2. **Module-level app wiring & effective-settings log ([`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py#L24-L45)):**
   - Set module-level `app = create_app(BackendSettings.from_env())`.
   - In `lifespan`, sets logger level to `cfg.log_level`, applies `torch.set_num_threads(cfg.torch_threads)` **only when `torch_threads` is set**, and emits `backend_startup` with all effective settings.
3. **Documentation & E2E/live-server isolation:**
   - Documented all `THERMOSIM_*` variables in [`README.md`](file:///f:/wce%202027%20thermosim%20AI/README.md#L86-L100).
   - Updated every `uvicorn thermosim.backend.app:app` launch across `tests/` to set `THERMOSIM_RUNS_DIR` to an isolated temporary directory.
