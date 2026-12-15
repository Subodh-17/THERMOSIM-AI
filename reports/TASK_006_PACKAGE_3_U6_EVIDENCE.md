# TASK 006 — Package 3 Unit U6 Verification Evidence

- **Scope check (`git diff --stat` vs `cd6a676`):** Modified strictly `core.py`, `app.py`, `README.md`, and live-server test `THERMOSIM_RUNS_DIR` env setup alongside Phase A files (`protected_exit=0`).
- **D-12 & R-01 closed:** Startup settings fail fast on invalid values or checkpointless `THERMOSIM_OUTPUTS_DIR`, emit an explicit `backend_startup` effective-settings log, keep `torch.set_num_threads` untouched by default, preserve in-memory isolation for `BackendSettings()`, enable default local persistence for `app` via `from_env()` (`THERMOSIM_RUNS_DIR=""` turns it off), and isolate all live test subprocesses from `<repo>/runs/`.
