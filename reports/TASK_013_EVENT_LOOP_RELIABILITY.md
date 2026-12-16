# TASK 013 — Package C: Fix `B-ARCH-01` (Protect FastAPI Asyncio Event Loop)

**Finding Addressed:** `B-ARCH-01` (Medium, from `reports/CLAUDE_TASK_012_INDEPENDENT_REVIEW.md`)  
**Scope:** `src/thermosim/backend/api.py`, `src/thermosim/backend/core.py`, `src/thermosim/backend/services.py`, `src/thermosim/backend/store.py`, `tests/test_backend/test_task013_event_loop.py`  
**Baseline:** `master` @ `e4e94ed`

---

## Root Cause & Handler Audit

Before this fix, 8 route handlers in `src/thermosim/backend/api.py` and the fallback `get_status` calls inside `SimulationManager.wait_for` (`src/thermosim/backend/services.py`) executed synchronously on FastAPI's asyncio event loop thread while holding `_jobs_lock`, running SQLite queries/commits (`JobStore`), or reading/hashing checkpoint artifacts on disk:

| Route / Helper | Blocking Work Executed Before | Target Bounded Pool After |
|---|---|---|
| `GET /api/health` | `_jobs_lock` + synchronous `store.list(limit=1)` | `runtime.telemetry_executor` (`4`) + non-contending `ping_status()` |
| `GET /api/system/info` | `detect_cpu_topology()` + CUDA device query | `runtime.telemetry_executor` (`4`) |
| `GET /api/simulations/cases` | Checkpoint JSON + `model.pt` SHA-256 reads | `runtime.control_executor` (`8`) |
| `GET /api/simulations/cases/{case_id}` | Checkpoint JSON + `model.pt` SHA-256 + metrics | `runtime.control_executor` (`8`) |
| `GET /api/simulations` | History listing + SQLite queries | `runtime.control_executor` (`8`) |
| `POST /api/simulations/run` (`submit_simulation`) | `_jobs_lock` + SQLite `insert_job` + executor submit | `runtime.control_executor` (`8`) |
| `SimulationManager.wait_for` | Synchronous `_jobs` lookup + `self.get_status` calls | `runtime.control_executor` (`8`) + async `asyncio.sleep` |
| `GET /api/simulations/{id}/status` | `_jobs_lock` + SQLite `store.get` | `runtime.control_executor` (`8`) |
| `POST /api/simulations/{id}/cancel` | `_jobs_lock` + SQLite `store.transition` | `runtime.control_executor` (`8`) |
| `GET /api/simulations/{id}/metadata` | `_jobs_lock` + SQLite `store.get` | `runtime.control_executor` (`8`) |
| `GET /api/simulations/{id}/results` | Disk `.npz` read/SHA-256 + JSON/binary packing | `runtime.data_executor` (`4`) |
| `POST /api/simulations/{id}/compare` | Reference solve + conservation audit + packing | `runtime.data_executor` (`4`) |

---

## Design & Deadlock Prevention

1. **Pool Isolation (`core.py`):** Splitting request offload across dedicated `telemetry_executor` (`4`), `control_executor` (`8`), and `data_executor` (`4`) inside `BackendRuntime` guarantees that slow `/results` payloads or saturated SQLite control requests cannot starve `/api/health` or `/api/system/info`, nor compete with simulation worker threads (`executor`). All three pools are cleanly shut down in `BackendRuntime.shutdown(...)`.
2. **Non-Contending Health Telemetry (`store.py`, `services.py`):**
   - `JobStore.ping_status()` uses non-blocking `_lock.acquire(blocking=False)` when `not self._closed`; under write-lock contention it returns `"ok" if (self._healthy and not self._closed) else "error"` without blocking behind `store._lock`, and immediately returns `"error"` on DB errors or `store.close()`.
   - `SimulationManager.health()` acquires `self._jobs_lock` with `timeout=0.01` and falls back to the last atomic `_last_queue_counts` snapshot under brief write contention.
3. **Lock Hierarchy & Deadlock Fix:** Pool helper `_run_in_pool` (`api.py`) never holds locks while awaiting `loop.run_in_executor`. Existing `_jobs_lock -> store._lock` / `field_cache._lock` ordering inside `SimulationManager` is preserved cleanly, and a pre-existing `_jobs_lock` self-deadlock in `SimulationManager.cancel_simulation` (`services.py`) when cancelling evicted/restarted SQLite-backed jobs was fixed so `get_status(sim_id)` runs strictly after releasing `self._jobs_lock`.

---

## Measured Before vs. After Responsiveness

Scenario: `GET /api/simulations/{id}/status` (reloaded from SQLite) artificially delayed by `400 ms` inside `store.get`, launched concurrently with `GET /api/system/info` and `GET /api/health` over `httpx.AsyncClient`:

- **Before Package C:** `/status` = `413.5 ms`, `/api/system/info` = **`491.3 ms`**, `/api/health` = **`491.0 ms`** (`wall_ms = 495.9`) — event loop completely stalled behind `/status`.
- **After Package C:** `/status` = `416.1 ms`, `/api/system/info` = **`93.0 ms`** (cold first probe; `< 80 ms` warmed even under 12 saturated `store._lock` waiters), `/api/health` = **`87.0 ms`** cold / **`< 80 ms`** asserted warmed under 12 saturated `store._lock` waiters (`wall_ms = 416.4`).

---

## Verification

- `tests/test_backend/test_task013_event_loop.py` (**5 new tests**):
  1. Verifies all 11 blocking routes (13 manager methods incl. `get_results_binary` and `compare_with_reference_binary`) execute strictly off the asyncio event-loop thread (`threading.get_ident() != loop_tid`).
  2. Verifies `/api/health` and `/api/system/info` stay responsive (`< 80 ms`) even while `control_executor` is 100% saturated (12 concurrent requests) holding `store._lock`.
  3. Verifies `SimulationManager.wait_for` offloads SQLite status lookups for missing/evicted IDs without stalling `/api/health`.
  4. Verifies concurrent `/run`, `/cancel` (duplicate & racing), and `/status` storms never lose or duplicate terminal transitions and `store.ping_status()` returns `"error"` after `store.close()`.
  5. Verifies cancelling a restarted/evicted SQLite-backed job (`POST /api/simulations/{sid}/cancel`) does not self-deadlock on `_jobs_lock`.
- **Backend Event-Loop, Integration, Wait, Compare & Shutdown Regression (`tests/test_backend/test_backend_scientific_integration.py`, `tests/test_backend/test_task013_event_loop.py`, `tests/test_backend/test_reliability_wait.py`, `tests/test_backend/test_reliability_shutdown.py`, `tests/test_backend/test_reliability_compare_admission.py`):** **17 passed in 18.83s** cleanly with zero deadlocks, zero thread hangs on shutdown, and non-blocking event-loop execution across all endpoints.
