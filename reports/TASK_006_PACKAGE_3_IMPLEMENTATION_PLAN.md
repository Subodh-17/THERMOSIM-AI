# TASK 006 — Package 3: Implementation Plan

**Implements** [`TASK_006_PACKAGE_3_ARCHITECTURE.md`](TASK_006_PACKAGE_3_ARCHITECTURE.md). **Closes** D-01…D-09, D-12…D-14. **Accepts** D-11 and **defers** D-10 (see the risk register).

**Rules for every unit:**
- One commit per unit.
- Write the failing test first. It reproduces the baseline probe result.
- No change to `physics/`, `reference/`, `pinn/`, checkpoints, thresholds or `validation.py` rules.
- The full suite stays green after each unit. It has 107 tests today, and the count only grows.
- Nothing runs concurrently with the final full suite.

**Shared test tools:**
- **Gate pattern.** Reuse the `threading.Event` gate pattern from `test_resource_limits_concurrency_mocked_execution_and_cancel`. Tests that need a slow stage monkeypatch `manager._solve_reference_grid` or `train_pinn`'s `cancel_check` caller with a gated stub. Waits are always bounded, never `sleep`-for-correctness.
- **Real training.** "Real training" tests that measure cancel, timeout or shutdown latency use the largest accepted configuration from the baseline probe. That configuration takes 28.6 s on CPU when it runs to completion, so a quick stop proves the fix. Because the test aborts it within about 1 s, it adds little to suite time.

---

## Phase A: process-local fixes (no persistence; each unit independent)

### U1 — Structured logging and sanitized failure messages (D-07)

| | |
|---|---|
| Files | `backend/services.py`, `backend/app.py` |
| Change | `log = logging.getLogger("thermosim.backend")`. Log each transition, admission rejection and exception (`log.exception`). `execution_failed` message becomes `"Simulation failed: {type(exc).__name__}. See server log for job {id}."`. The unhandled-exception handler logs the traceback |
| Tests (new `tests/test_backend/test_reliability_logging.py`) | Unit (`caplog`): a completed job logs submitted, started and completed lines carrying `job_id` and `duration_s`. A failing stub (`RuntimeError("C:\\secret\\path")`) gives an error message **without** the path, and the log **contains** it |
| Acceptance | No `str(exc)` in any client-facing `ErrorDetail.message` from `_execute_job` (grep and test). Full suite green |
| Rollback | Revert the commit. It touches no state |

### U2 — Abort reasons, a deadline inside training, abortable GPU wait (D-02, D-03, D-09)

| | |
|---|---|
| Files | `backend/services.py` only |
| Change | (a) Add `abort_reason` and `deadline` to `_SimulationJob`. (b) Add `_abort_requested(job)`, then pass it as `train_pinn(cancel_check=…)` and use it in `_check_abort`. (c) Map the trainer's `InterruptedError` by `abort_reason`. (d) Add a `_gpu(job)` context manager (`acquire(timeout=0.1)` in a loop) and use it at all 5 `gpu_lock` sites. (e) Add `_transition(job, **fields)`, which writes lifecycle fields under `_jobs_lock`; use it for `running` and every `stage`. (f) The commit re-checks **cancel and shutdown only**, not the deadline (architecture §2.2) |
| Tests (new `test_reliability_abort.py`) | **Unit:** `_abort_requested` truth table. **Integration:** a real `pinn_train` on CPU with `job_timeout_s=1.0` ends as `failed/simulation_timeout` in < 3 s (baseline: 27.5 s). **Concurrency:** job A holds `gpu_lock` (test thread acquires it), job B on CUDA (or a stub that calls `_gpu`) is cancelled, and B reaches `cancelled` in < 1 s while A still holds the lock (baseline: 75 s). A worker is free afterwards: a CPU job submitted next completes. **Regression:** cancel during training still ends `cancelled` (not `failed`). **Parity:** a fixed-seed `pinn_train` gives a `final_model` state-dict hash identical to before (the check adds no numeric effect) |
| Acceptance | All of the above. `git diff` shows no changes outside `services.py` |
| Rollback | Revert. No data format change |

### U3 — `wait_for_completion` semantics (D-06)

| | |
|---|---|
| Files | `backend/api.py`, `backend/services.py` (delete the dead wait at lines 766–769) |
| Change | Await `done_event` with `asyncio.sleep(0.05)` polling up to `job_timeout_s`. **Do not** set `cancel_event` on timeout |
| Tests (new `test_reliability_wait.py`) | Gated stub job, `job_timeout_s=0.5`: the response comes back about 0.5 s later with `running`. Release the gate: the job ends `completed` (baseline: cancelled). With 50 concurrent waiting requests, `/health` still answers in < 100 ms. Existing `wait_for_completion=true` tests stay green |
| Acceptance | As above |
| Rollback | Revert |

### U4 — Compare admission control (D-04, part of D-13)

| | |
|---|---|
| Files | `backend/core.py` (setting `max_concurrent_compares=2`, `BoundedSemaphore` in `BackendRuntime`), `backend/api.py` (acquire without blocking around `to_thread`, `finally` release), `backend/services.py` (`health()`), `backend/schemas.py` (`HealthResponse.compares_in_flight: int = 0`) |
| Tests (new `test_reliability_compare_admission.py`) | **Concurrency:** gate `_solve_reference_grid` and start 3 compares. Two are in flight, the third returns **429 `too_many_compares`**, and `/health` shows `compares_in_flight == 2`. Release: both return 200 and the count drops to 0. **Error path:** a compare that raises still releases its slot (the next compare succeeds). **Regression:** every existing compare and 2S/2T test passes unchanged; Playwright `test_package2s_frontend` passes |
| Acceptance | As above. Compare numbers are identical to the baseline for the five canonical cases (JSON equality of `metrics`) |
| Rollback | Revert, or set `max_concurrent_compares` high (env from U6) |

### U5 — Graceful bounded shutdown (D-05)

| | |
|---|---|
| Files | `backend/core.py` (`BackendRuntime.shutdown(grace_s)`), `backend/services.py` (`SimulationManager.shutdown()`: signal, cancel queued, mark interrupted), `backend/app.py` (lifespan calls the manager first) |
| Depends on | U2 (`abort_reason=shutdown`) |
| Tests (new `test_reliability_shutdown.py`) | **Integration:** `TestClient` exits while a real CPU training job runs, and exit takes < 3 s (baseline: 25.3 s). The job ends `failed/job_interrupted`. A queued job ends `failed/job_interrupted`. **Bound:** a stub ignoring abort (sleeps 30 s) gives exit ≤ `shutdown_grace_s + 1` s. **Live:** uvicorn subprocess, start a training job, then `CTRL_BREAK`/terminate by pid, and the process exits ≤ 12 s (Windows Job Object harness from Package 1) |
| Acceptance | As above. No orphan processes (`ManagedProcess` leak check) |
| Rollback | Revert |

## Phase B: settings and durability (sequential)

### U6 — Settings from the environment, startup validation, effective-settings log (D-12)

| | |
|---|---|
| Files | `backend/core.py` (`BackendSettings.from_env()`, new fields `runs_dir: Path \| None = None`, `max_concurrent_compares`, `shutdown_grace_s`, `max_job_history`, `torch_threads: int \| None = None`), `backend/app.py` (`app = create_app(BackendSettings.from_env())`; apply `torch_threads` only if set), `README.md` (env table) |
| Change | Parse and validate `THERMOSIM_*`, raising `ValueError` with the variable name. `from_env()` default `runs_dir` = `<repo>/runs/backend` (OD-3). Direct `BackendSettings()` stays in memory, so existing tests are unchanged |
| Test infrastructure | Every live-server launch sets `THERMOSIM_RUNS_DIR` to the test's temp dir: `test_frontend_e2e.py:50`, `test_api_routes_and_validation.py:241`, `test_package2r_frontend.py:45`, and any 2S frontend launch. **Guard test:** grep that every `"thermosim.backend.app:app"` launch passes that variable |
| Tests (new `test_reliability_settings.py`) | Overrides applied. Bad values (`THERMOSIM_MAX_WORKERS=0`, `abc`) fail at startup with a clear message. An `outputs_dir` with no checkpoints fails fast. Defaults equal today's values (field-by-field equality) |
| Rollback | Revert. Unset variables mean today's behaviour |

### U7a — `JobStore` module (no wiring yet)

| | |
|---|---|
| Files | **new** `backend/store.py` (about 200 lines): `open(runs_dir)`, instance lock, schema, `insert_job`, `transition(sid, from_statuses, **fields) -> bool`, `put_result(sid, arrays) -> (path, sha)`, `load_result(sid)` (sha verified), `get`, `list(limit, offset)`, `recover() -> counts`, `evict(max_results, max_history)`, `close()` |
| Tests (new `test_store.py`, pure unit tests on `tmp_path`) | Transition refuses to move a terminal row. Write → reload round-trip is bit-identical (`np.array_equal`, sha). A corrupted npz fails closed. Recovery: `queued` and `running` become `failed/interrupted`; orphan `.npz` and `.tmp` files are removed; completed rows are untouched. **Instance lock:** a second `open()` on the same dir raises; after the holding **subprocess** is killed (TerminateProcess by pid) the lock can be taken. **Concurrency:** 8 threads × 200 transitions give no `database is locked` errors and leave the DB consistent. Eviction keeps the newest N results and M rows |
| Acceptance | `store.py` has no imports from `thermosim.physics`, `thermosim.pinn` or `thermosim.reference` |
| Rollback | Delete the file (nothing uses it yet) |

### U7b — Write-through lifecycle and startup recovery (D-01 status part, D-08)

| | |
|---|---|
| Files | `backend/services.py` (`SimulationManager(runtime, store)`; `_transition` and `submit` write through; `_get_job` falls back to the store; metadata and snapshot persisted at commit), `backend/app.py` (lifespan opens the store, runs recovery, closes it), `backend/schemas.py` (`HealthResponse.store`, `recovered_interrupted_jobs` fields, with defaults) |
| Depends on | U2, U5, U6, U7a |
| Tests (new `test_reliability_persistence.py`) | **Restart:** run Case-1A (CPU) and close the app. A new app on the same `runs_dir` returns `/status` 200 `completed` with the same validation fields, and `/metadata` is JSON-identical. **Interrupted:** a gated job, then close without release (simulated crash: skip lifespan exit by killing a uvicorn subprocess by pid). The restarted app gives `failed/interrupted/job_interrupted`, and `/health.recovered_interrupted_jobs == 1`. **Evicted:** `max_stored_jobs=2`, run 3 jobs, and the first returns `/status` 200 and `/results` **410**. **Unknown:** 404 unchanged. **Disabled store** (`runs_dir=None`): the whole existing suite unchanged |
| Rollback | Revert U7b. Existing `runs/backend` data is ignored, and deleting the folder is safe |

### U7c — Result persistence and lazy reload (D-01 data part)

| | |
|---|---|
| Files | `backend/services.py` (commit writes the npz **before** the `completed` transition; `/results` and `/compare` lazy-load and verify the sha; ProblemSpec is rebuilt from `request_json`) |
| Depends on | U7b |
| Tests | **Restart parity:** for each of the 5 canonical cases at canonical resolution, the `/results` field after restart is `np.array_equal` to the field before restart. `/compare` after restart gives `metrics` **identical** to `/compare` before restart (dict equality), with the same `validation_assessment`. **Corruption:** flip a byte in the npz and `/results` returns 409 `simulation_results_corrupt`. **Write failure:** monkeypatch `put_result` to raise `OSError` and the job ends `failed`, with no completed row and no stray file. **Timing:** measure persistence overhead on the largest canonical 2D job and record it in the evidence (expected < 100 ms; no threshold to tune) |
| Acceptance | Scientific parity holds bit for bit, and validation status is never recomputed on reload |
| Rollback | Revert U7c. Rows stay; results after restart answer 410 |

### U8 — `GET /api/simulations` (D-15), optional per OD-6

| | |
|---|---|
| Files | `backend/api.py`, `backend/schemas.py` (`SimulationListResponse` of `SimulationStatusResponse` items, plus `total`), `backend/services.py` |
| Tests | Paging and ordering (newest first). Works after restart. Unaffected by `max_stored_jobs` eviction (rows kept) |
| Rollback | Revert (additive route) |

## Phase C: client resilience (optional per OD-8) and close-out

### U9 — Frontend status polling tolerates transient failures (D-14)

| | |
|---|---|
| Files | `frontend/src/App.tsx` (`pollJobStatus`): tolerate up to 5 consecutive `network_unreachable`/5xx errors with backoff of 0.25→2 s, then fail as today. 404 and other 4xx stop at once |
| Tests | Playwright held-route test (2S pattern): status returns 503 twice, then `failed/job_interrupted`, and the UI shows the interrupted banner, not "Status Unknown". `npm run build`/tsc rc 0 |
| Rollback | Revert |

### U10 — Close-out verification (no code)

The following must all hold:
- The full suite is green, with the count reported. It is run alone, never alongside a probe.
- tsc and the Vite build are green.
- The baseline probe [`probe_baseline.py`](task006_package3_evidence/probe_baseline.py) is re-run, with these expected results:

| Probe section | Expected after Package 3 |
|---|---|
| §3 | timeout ≈ 1 s; wait-timeout job not cancelled |
| §4 | 429 `too_many_compares` beyond 2 |
| §5 | cancel < 1 s |
| §6 | shutdown < 3 s |
| §7 | 200 after restart |
| §8 | 410 after eviction |

- Canonical `metrics.json` and `model.pt` hashes and the PDF SHA-256 are unchanged.
- An evidence report is written.

## Sequencing and dependencies

```
U1 ─┐
U2 ─┼─► U5 ─┐
U3 ─┤       ├─► U7a ─► U7b ─► U7c ─► (U8) ─► U10
U4 ─┘  U6 ──┘                         (U9) ─┘
```

- U1, U2, U3 and U4 are independent. They touch overlapping lines in `services.py` and `api.py`, so they are done **one at a time** in this order: U2 first (highest severity and the foundation for U5), then U4, U3 and U1.
- **Priority by risk reduction:**

| Order | Unit | Defect addressed |
|---|---|---|
| 1 | U2 | D-02 High; D-03 |
| 2 | U5 | D-05 |
| 3 | U4 | D-04 |
| 4 | U3 | D-06 |
| 5 | U1 | D-07 |
| 6 | U6 | |
| 7 | U7a | D-01 High |
| 8 | U7b | D-01 High |
| 9 | U7c | D-01 High |
| 10 | U8 | |
| 11 | U9 | |
| 12 | U10 | |

- **Phase A can start once this plan is approved.** Phase B needs OD-1…OD-4 decided (see the risk register).

## Rollback strategy (package level)

- **Commits:** each unit is one commit on `master` (or a branch, if the owner prefers), and units are reverted in reverse order.
- **Persistence off:** `THERMOSIM_RUNS_DIR=""` turns persistence off at runtime with no code revert. The backend then behaves as at `cd6a676`, plus the Phase A fixes.
- **Stored data:** `runs/backend/` holds only derived data that can be regenerated. Deleting it is always safe; nothing scientific lives there.
- **No API break:** every change is additive or a defect fix (architecture §5), so the frontend never needs a matching rollback.
