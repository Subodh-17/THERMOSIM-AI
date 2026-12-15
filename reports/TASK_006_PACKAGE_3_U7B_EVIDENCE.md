# TASK 006 — Package 3 Unit U7b Verification Evidence

- **Scope check (`git diff --stat` vs `cd6a676`):** Cumulative U1–U7b diff modifies only backend modules, U6 test isolation, and `README.md` (`protected_exit=0`).
- **D-01 (status/metadata) & D-08 closed:** Interrupted runs recover cleanly as `failed/interrupted/job_interrupted` after a real process kill (`recovered_interrupted_jobs == 1`), completed job `/status` and `/metadata` survive restarts unchanged, and evicted results return explicit `410 simulation_results_expired` distinct from `404 simulation_not_found`.
