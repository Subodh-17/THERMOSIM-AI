# TASK 011 — Backend Reliability, API and Security Report

**Scope:** `src/thermosim/backend/` (`api.py` 165 lines, `app.py` 297, `binary_protocol.py` 158, `core.py` 656, `schemas.py` 490, `services.py` 2827, `store.py` 494, `validation.py` 1156). Baseline `b069457`.
**Architecture constraint honoured:** SQLite + filesystem store, in-process thread pool (ADR-004, ADR-026). No Postgres, Redis or Celery.

## 1. Review summary

| Area | Assessment | Evidence |
|---|---|---|
| Routes (11 under `/api`) | Heavy work (`/simulations` list, `/results`, `/compare`) runs in `asyncio.to_thread`. Small SQLite reads (status, metadata, cases, health) run on the event loop; acceptable at workstation load (single user, WAL, indexed by primary key) | `api.py` |
| Admission and back-pressure | Bounded queue (16), grid caps (250,000 custom / 1,030,301 canonical 2D), training caps, compare `BoundedSemaphore(2)` → HTTP 429, slot released in `finally` | `api.py`, `core.py`, tests `test_api_routes_and_validation.py`, Package 3 suites |
| GPU safety | Single CUDA execution lock; lazy thread-safe checkpoint cache keyed by (case, device) | `services.py` |
| Cancellation, timeouts, shutdown | Cooperative cancel; per-job timeout (120 s); graceful shutdown with grace period; interrupted jobs marked on restart | `test_reliability_shutdown.py`, `test_reliability_persistence.py` |
| Persistence | SQLite WAL, schema-version check, OS single-instance lock, crash recovery, orphan sweep, bounded eviction | `store.py`, `test_store.py` |
| Binary transport (TSIM v1) | Validates magic, version, dtype, shape, alignment, bounds, total length and finiteness; parity with JSON proven to 0 K (float64) | `binary_protocol.py`, `test_binary_transport.py` |
| Errors and logging | Structured error envelopes, no stack traces to clients; key=value lifecycle logs | `app.py` handlers, `test_reliability_logging.py` |
| Security and config | Loopback bind by default; `validate_bind_host` refuses non-loopback unless `THERMOSIM_ALLOW_REMOTE=1`, and then logs a warning. **That flag supplies no authentication and no TLS.** CORS limited to configured origins | `app.py`, `test_bind_security.py` |
| Structure | No circular imports (graphify `cycles`); `services.py` is large (2,827 lines) but cohesive around `SimulationManager` | `TASK_011_FORENSIC_AUDIT.md` |

## 2. Defects fixed in TASK 011 (carried Package 3 Lows)

### P3-L-4 — store lock leaked if startup failed after the store opened
- **Before:** in `app.py` lifespan, `JobStore.open()` acquired the OS single-instance lock. `store.recover()`, `BackendRuntime(cfg)` and `SimulationManager(...)` then ran outside any `try`. If any of them raised, the lock stayed held, so a restart in the same process failed with "Another THERMOSIM backend instance holds the store lock".
- **Fix:** wrap everything after `open()` in `try/except BaseException`, close the store, re-raise. The error itself is unchanged.
- **Regression test:** `tests/test_backend/test_task011_store_lifecycle.py::test_l4_startup_failure_after_store_open_releases_instance_lock` patches `BackendRuntime` to raise, then re-opens the store. It **fails on the old code** with the lock error and passes on the new.

### P3-L-5 — eviction deleted files before the transaction committed
- **Before:** `JobStore.evict` unlinked `.npz` files inside the SQLite transaction. A crash or commit failure after an unlink left committed or rolled-back rows pointing at missing files.
- **Fix:** collect paths during the transaction and unlink them only after `COMMIT`, still under the store lock. A crash now leaves orphan files, which `recover()` already sweeps; it never leaves rows pointing at deleted files.
- **Regression test:** `test_l5_evict_unlinks_result_files_only_after_commit` spies on `Path.unlink` and asserts `conn.in_transaction` is False at every `.npz` unlink. It **fails on the old code** and passes on the new. The existing `test_store.py` eviction test still passes.

## 3. Registered and deferred (unchanged)

| ID | Item | Reason deferred |
|---|---|---|
| P3-L-2 | Compare on a reloaded job re-runs request admission | Behaviour change to admission; low impact |
| P3-L-3 / L-P7-03 | `import thermosim.backend` evaluates settings from the environment | Changes the import surface used by tests and tools |
| R-12 | A native (C-level) hang inside a worker bounds lifespan but not process exit | Needs process isolation, an architecture change |
| D-10 | No idempotency keys | Duplicate submits are bounded by the queue cap |
| L-P7-01, L-P7-02 | Package 7 environment and bind notes | Documented in the Package 7 report |
| — | No authentication, single Uvicorn process | By design for a local workstation (ADR-026) |

## 4. Verification

- Targeted: `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_backend/test_task011_store_lifecycle.py tests/test_backend/test_store.py` → **9 passed in 9.98 s** (3 new + 6 existing store tests). With `app.py` and `store.py` replaced by their `b069457` versions → **3 failed**, each with its intended message ("result files must be unlinked after the eviction commits"; `PermissionError: held open`; "the lifespan must close the store when startup fails after it opened"). Files restored afterwards; `git diff --stat` confirmed.
- **Changes after the independent review (TASK_011_INDEPENDENT_REVIEW.md findings 9–10):** the L-4 test now spies on `JobStore.close` and runs with GC disabled, so a garbage collection can no longer hide a regression; the post-commit unlinks in `evict` are best-effort (`except OSError: pass`, same as `recover()`), so a file held open on Windows cannot abort eviction after the commit — the orphan is swept by `recover()` (new test `test_l5_evict_post_commit_unlink_failure_is_best_effort`).
- Full suite: see `TASK_011_FINAL_ACCEPTANCE_REPORT.md`.
