# TASK 006 — Package 3 Unit U2 Verification Evidence

- **Scope check (`git diff --stat`):** Only `src/thermosim/backend/services.py` (`1 file changed, 196 insertions(+), 84 deletions(-)`), plus new test file `tests/test_backend/test_reliability_abort.py`.
- **Protected-path check (`git diff --quiet cd6a676 -- src/thermosim/physics src/thermosim/pinn src/thermosim/reference src/thermosim/parallel experiments docs`):** `protected_exit=0`.
- **D-02 closed:** Real CPU training (`2000` Adam steps, `2048` interior points, `(64,64,64,64)` MLP) with `job_timeout_s=1.0` now terminates with `status="failed"`, `stage="timeout"`, `error.code="simulation_timeout"` within `< 3.5 s`, and fixed-seed weights match baseline bit-for-bit (`test_u2_fixed_seed_pinn_train_parity_with_deadline_check`).
- **D-03 closed:** Cancelling a job queued on `gpu_lock` resolves to `cancelled/simulation_cancelled` within `< 1.0 s` while releasing the worker thread (`test_u2_cancel_unblocks_job_waiting_on_gpu_lock_and_frees_worker`).
- **D-09 closed:** Every lifecycle mutation (`status`, `stage`, `started_at_utc`, `deadline`, terminal fields) executes through `_transition` / `_transition_locked` under `_jobs_lock`.
