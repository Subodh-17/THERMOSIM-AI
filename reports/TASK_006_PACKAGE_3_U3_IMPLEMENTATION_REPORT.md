# TASK 006 — Package 3 Unit U3 Implementation Report

**Unit:** U3 — Non-cancelling async `wait_for_completion` semantics (`D-06`)  
**Baseline commit:** `cd6a676` (`master`)  
**Files modified in U3:** [`api.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/api.py) (`+6/-3`), [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) (`-4`, removed dead duplicate wait in `submit_simulation`).  
**Added test file:** [`tests/test_backend/test_reliability_wait.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_wait.py).

## Summary of Changes

1. **Non-blocking event-loop polling for `wait_for_completion` ([`api.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/api.py#L58-L67)):**
   - Replaced `await asyncio.to_thread(job.done_event.wait, manager.settings.job_timeout_s)` + `if not finished: job.cancel_event.set()` with a bounded event-loop poll (`await asyncio.sleep(min(0.05, remaining))` until `job.done_event.is_set()` or deadline elapsed).
   - Zero `anyio` worker threads are held while HTTP clients wait, and HTTP wait expiration returns the current job status (`queued`/`running`) **without** setting `cancel_event`.
2. **Removed dead duplicate wait ([`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py)):**
   - Removed the redundant `if req.wait_for_completion:` block at the end of `submit_simulation`.
