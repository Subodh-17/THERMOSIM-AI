# TASK 006 — Package 3 Unit U9 Verification Evidence

- **Scope check (`git diff --stat` vs `cd6a676`):** Cumulative Package 3 diff touches `README.md`, `frontend/src/{App.tsx,api/client.ts,types/api.ts}`, `src/thermosim/backend/{api.py,app.py,core.py,schemas.py,services.py}`, and test files (`protected_exit=0`).
- **D-14 closed:** Browser polling tolerates transient `5xx`/`network_unreachable` blips with `[0.25, 0.5, 1.0, 1.5, 2.0] s` backoff across up to 5 consecutive retries, stops immediately on `404`/`4xx`, preserves `job_interrupted` alerts across post-terminal bootstrap refreshes, and unblocks `activeJob` when polling stops permanently.
