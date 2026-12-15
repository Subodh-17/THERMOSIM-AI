# TASK 006 — Package 3 Unit U5 Verification Evidence

- **Scope check (`git diff --stat` vs `cd6a676`):** Cumulative U2+U5 diff touches strictly `src/thermosim/backend/app.py`, `src/thermosim/backend/core.py`, and `src/thermosim/backend/services.py` (`protected_exit=0`).
- **D-05 closed:** Lifespan shutdown signals every non-terminal job with `abort_reason="shutdown"`, marks cancelled queued futures `failed/interrupted/job_interrupted`, bounds executor wait via `shutdown_grace_s`, and stops a live `uvicorn` subprocess running 2000-step CPU training within `<= 12 s` with zero leaked descendant processes (`ManagedProcess`).
