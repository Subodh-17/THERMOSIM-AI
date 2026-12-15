# TASK 006 — Package 3 Unit U3 Verification Evidence

- **Scope check (`git diff --stat` vs `cd6a676`):** Cumulative U2+U5+U4+U3 diff touches strictly `src/thermosim/backend/{api.py,app.py,core.py,schemas.py,services.py}` (`protected_exit=0`).
- **D-06 closed:** `wait_for_completion=true` no longer holds any `anyio` thread-pool worker (verified with 50 concurrent waiters and `/results` responsiveness `< 100 ms`), and an HTTP wait timeout no longer misattributes `simulation_cancelled` to a job that wasn't cancelled.
