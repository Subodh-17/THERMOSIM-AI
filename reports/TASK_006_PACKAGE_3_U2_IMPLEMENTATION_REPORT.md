# TASK 006 — Package 3 Unit U2 Implementation Report

**Unit:** U2 — Abort reasons, in-training deadline enforcement, abortable GPU wait, and locked lifecycle transitions (`D-02`, `D-03`, `D-09`)  
**Baseline commit:** `cd6a676` (`master`, uncommitted working tree)  
**Modified tracked files:** [`src/thermosim/backend/services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) only (`196 insertions(+), 84 deletions(-)`).  
**Added test file:** [`tests/test_backend/test_reliability_abort.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_abort.py).

---

## Summary of Changes

1. **`_SimulationJob` abort/deadline fields ([`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py#L128-L130)):**
   - Added `abort_reason: str | None = None` (`"cancel"`, `"timeout"`, `"shutdown"`) and `deadline: float | None = None`.
2. **Locked lifecycle helpers ([`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py#L774-L780)):**
   - Added `_transition_locked(job, **fields)` and `_transition(job, **fields)` (`_jobs_lock`-guarded). Replaced unlocked writes to `status`, `stage`, `started_at_utc`, and `deadline` in `_execute_job` and `cancel_simulation` (`D-09`).
3. **Unified deadline-aware abort predicate & exception mapping ([`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py#L782-L804)):**
   - `_abort_requested(job)` checks `cancel_event.is_set()` and `time.perf_counter() > job.deadline` (setting `abort_reason = "timeout"` and setting `cancel_event` once elapsed), and is passed directly as `cancel_check=lambda: self._abort_requested(job)` to `train_pinn` for both CUDA and CPU training (`D-02`).
   - `_execute_job`'s `except InterruptedError:` maps `job.abort_reason`:
     - `"timeout"` -> `status="failed"`, `stage="timeout"`, `error.code="simulation_timeout"`
     - `"shutdown"` -> `status="failed"`, `stage="interrupted"`, `error.code="job_interrupted"`
     - `"cancel"` / `None` -> `status="cancelled"`, `stage="cancelled"`, `error.code="simulation_cancelled"`
   - Final commit (`with self._jobs_lock:`) calls `_check_abort(job, check_deadline=False)` so completed results are not discarded solely because `job.deadline` elapsed during the post-solve audit, while still rejecting `cancel` / `shutdown`.
4. **Abortable GPU lock wait (`_gpu`, [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py#L813-L822)):**
   - Replaced all 5 `self.runtime.gpu_lock` sites (`pinn_train` training, `_eval_boundary_normal_derivs`, held-out `compute_pinn_losses`, and `_predict_on_grid` `auto` & `cuda_gpu` paths) with `with self._gpu():` polling `gpu_lock.acquire(timeout=0.1)` and checking `_check_abort` between attempts (`D-03`). Uses `self._worker_local.job` to preserve `_predict_on_grid`'s exact 7-argument signature for backwards compatibility with existing monkeypatches.
