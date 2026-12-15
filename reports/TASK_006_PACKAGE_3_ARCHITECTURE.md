# TASK 006 — Package 3: Backend Reliability Architecture

**Inputs:**
- [`TASK_006_PACKAGE_3_BASELINE_AUDIT.md`](TASK_006_PACKAGE_3_BASELINE_AUDIT.md), defects D-01…D-15;
- ADR-004 (SQLite + immutable run manifests);
- the Package 1–2T evidence.

**Principle:**
- Keep the current shape: one uvicorn process, FastAPI, an in-process `ThreadPoolExecutor`, one `gpu_lock`, and the 2T `CheckpointCache`.
- Add only what each confirmed defect needs.
- Change no scientific module (`physics/`, `reference/`, `pinn/`), checkpoint, threshold or validation rule.

---

## 1. Target architecture (deltas in **bold**)

```
uvicorn (exactly one process; **instance lock on runs_dir**)
└─ FastAPI app ── lifespan
   ├─ startup:  **load settings from THERMOSIM_* env → open JobStore → acquire instance lock
   │            → recover: queued/running rows → failed(stage="interrupted", code="job_interrupted")
   │            → log effective settings**
   ├─ BackendRuntime
   │   ├─ ThreadPoolExecutor(max_workers)              (unchanged)
   │   ├─ gpu_lock                                      (unchanged; **acquired via abortable helper**)
   │   ├─ **compare_slots = BoundedSemaphore(max_concurrent_compares)**
   │   └─ CheckpointCache                               (unchanged, 2T)
   ├─ SimulationManager
   │   ├─ _jobs (hot in-memory cache, unchanged role)  ── **write-through ──► JobStore**
   │   ├─ **abort reasons: cancel | timeout | shutdown → one deadline-aware abort predicate**
   │   └─ **lifecycle transitions only via _transition() under _jobs_lock**
   ├─ **JobStore (new, store.py): stdlib sqlite3 (WAL) at <runs_dir>/index.db
   │     + immutable result files <runs_dir>/results/<sid>.npz (tmp → fsync → os.replace, sha256 in DB)**
   └─ shutdown: **signal every job (reason=shutdown) → cancel queued → bounded join
                 → persist terminal states → release lock**
```

## 2. Design decisions

### 2.1 Durable job and result store (D-01, D-08, D-09; ADR-004)

| Aspect | Decision |
|---|---|
| Engine | Python stdlib `sqlite3`, WAL journal. One connection, `check_same_thread=False`, guarded by a store lock. No ORM and no new dependency |
| Location | `BackendSettings.runs_dir: Path \| None`. `None` keeps today's in-memory behaviour and is the default for a directly constructed `BackendSettings()`, so the 107 existing tests are unaffected. The module-level `app` reads `THERMOSIM_RUNS_DIR` and defaults to `<repo>/runs/backend`. `runs/` is already git-ignored |
| Schema | One table, `jobs`, keyed by `simulation_id`. **Lifecycle columns:** `status`, `stage`, `created/started/completed_at_utc`, `execution_time_s`, `error_json`, `validation_status`, `validation_label`, `scientifically_validated`, `is_canonical`. **Request:** `request_json`, the original validated request. **Completed snapshot:** `metadata_json`, `snapshot_json` (energy, timing, provenance, live IC/PDE/BC values, canonical-evidence snapshot, reference kind), `result_path`, `result_sha256`, `result_bytes`. Schema version in `PRAGMA user_version` |
| Results | `x`, `y`, `t` and `T_field` are written to `results/<sid>.npz` with plain `np.savez`, not compressed: about 8 MB for the largest canonical 2D grid. The write goes to `<sid>.npz.tmp`, then `fsync`, then `os.replace`, then the DB update to `completed` |
| Crash consistency | A file with no `completed` row is an orphan and is deleted during recovery. A `completed` row always points to a complete file. Loading checks `result_sha256` and **fails closed** with `409 simulation_results_corrupt`. This is the same integrity rule as 2T |
| Read path | Memory first. On a miss, as after a restart, load the row, then load the npz lazily on first `/results` or `/compare`. `ProblemSpec` is rebuilt from `request_json` through the existing `_resolve_problem_and_validate`, which is deterministic. **Validation fields are never recomputed on reload.** The stored snapshot is returned as it was, which keeps today's snapshot semantics |
| Terminal immutability | Transitions are conditional: `UPDATE … WHERE status IN ('queued','running')`. A terminal row is never rewritten. This is the persistent form of the existing late-cancel guard |
| Retention | `max_stored_jobs` (64) still limits the results kept in memory and on disk. Rows of evicted jobs are kept, up to `max_job_history` (1000), with the result file removed. **After eviction:** `/status` and `/metadata` still answer, and `/results` and `/compare` return **410 `simulation_results_expired`**. Ids never seen still return 404 `simulation_not_found` |
| Single writer | A `<runs_dir>/backend.lock` OS file lock (`msvcrt.locking` on Windows, `fcntl.flock` elsewhere) is held for the life of the process. The OS releases it if the process dies. A second instance on the same `runs_dir` refuses to start, so its recovery cannot mark a live instance's jobs as interrupted |

**Interrupted jobs after a restart:**
- They are reported as `status="failed"`, `stage="interrupted"`, `error.code="job_interrupted"`.
- No new status value is added, so the frontend's `isTerminalStatus`, the TypeScript types and the API schema stay unchanged.
- They are **not** re-run automatically (owner decision OD-2).

### 2.2 Cancellation and deadlines (D-02, D-03)

- **One abort predicate per job.**
  - `job.abort_reason` takes the values `cancel`, `timeout` or `shutdown`. It is set before `cancel_event`.
  - `job.deadline` is `t_start + job_timeout_s`.
  - `_abort_requested(job)` returns true if `cancel_event` is set or the deadline has passed. When the deadline has passed, it records `timeout` as the reason.
- **Training:**
  - Pass `cancel_check=lambda: self._abort_requested(job)` into `train_pinn`.
  - `train_pinn` already checks it once per Adam step, so the trainer does not change.
  - Its `InterruptedError` is mapped by `abort_reason`: `cancel` → `cancelled/simulation_cancelled`, `timeout` → `failed/simulation_timeout`, `shutdown` → `failed/job_interrupted`.
- **GPU wait:**
  - Replace `with self.runtime.gpu_lock:` with `with self._gpu(job):`.
  - That helper calls `gpu_lock.acquire(timeout=0.1)` in a loop and checks the abort predicate between tries.
  - It gives at most about 100 ms extra latency and no change to how GPU work is serialized.
- **Not made interruptible (measured and accepted):**
  - inference;
  - reference solve;
  - energy audit;
  - checkpoint load.

  Each takes ≤ 1 s at the canonical caps, and 0.3–6.8 s for the high-`nt` Case-2B compare. Making them interruptible would mean chunking or editing validated scientific code, which is out of scope.
  - The deadline is checked at every stage boundary, as now.
  - **The deadline is not checked again inside the final commit.** A result that finished before the commit started is kept rather than discarded. Today a job that overruns during the audit loses a completed result.
- **Escalation trigger** (documented, not implemented): use process isolation for training **only if** any stage that cannot be interrupted exceeds 10 s at the accepted caps, or a hang is seen in the field.

### 2.3 Admission control and backpressure (D-04, D-11)

| Resource | Control |
|---|---|
| Runs | Unchanged: 422 for size or memory estimate; 429 `too_many_jobs` when queued + running ≥ `max_queued_jobs` |
| Compares | `compare_slots = BoundedSemaphore(max_concurrent_compares=2)`, acquired **without blocking** in the route. When it is full: **429 `too_many_compares`**. The slot is released in `finally`. Counted in `/health` |
| GPU | One `gpu_lock` (unchanged), now abortable |
| CPU threads | **No default change.** `torch.set_num_threads` is process-global, and changing it can alter the reduction order of floating-point results. An optional `THERMOSIM_TORCH_THREADS` setting, unset by default, is added for operators. Whether to change the default is decided by measurement (OD-7) |
| Memory | Per-job caps unchanged. The aggregate stays bounded by `max_workers` × the per-job cap, plus `max_concurrent_compares` × the compare footprint, plus stored results ≤ `max_stored_jobs`. No byte-level accounting is added (D-11 accepted at Low, with the reasoning recorded) |

### 2.4 `wait_for_completion` (D-06)

- The HTTP wait no longer cancels the job. The job's own deadline from §2.2 already bounds it to `job_timeout_s`, and the default bound is the same as today.
- The route waits with `while not job.done_event.is_set(): await asyncio.sleep(0.05)`, bounded by `job_timeout_s`. That uses no pool thread.
- The dead duplicate wait in `submit_simulation` is removed. The response is unchanged: it is the job's status at return, `running` if not finished.

### 2.5 Graceful shutdown (D-05)

The lifespan `finally` runs these steps in order:
1. Set `abort_reason=shutdown` and `cancel_event` on every non-terminal job.
2. `future.cancel()` each queued job and record `failed/job_interrupted`.
3. `executor.shutdown(wait=False, cancel_futures=True)`.
4. `concurrent.futures.wait(running_futures, timeout=shutdown_grace_s=10)`.
5. Clear the cache, close the store and release the lock.

A job that is still running after the grace period stays `running` in the DB. The next startup's recovery marks it `job_interrupted`, so there is no silent loss. Measured: training stops within about 0.05 s of the signal.

### 2.6 Errors, observability, settings (D-07, D-12, D-13)

- **Logging:**
  - stdlib `logging` on the `thermosim.backend` logger, with no new dependency and plain `key=value` messages.
  - One line per event: lifecycle transitions (`job_id`, `case`, `mode`, `device`, `stage`, `status`, `duration_s`, `error_code`), compare start and end, admission rejections, recovery counts, shutdown summary, and effective settings at startup.
  - Exception tracebacks go to the log only.
- **Client errors:**
  - `execution_failed` becomes the message `"Simulation failed: <ExceptionType>. See server log for job <id>."`, with no `str(exc)` (G-29).
  - The codes do not change.
- **Health**, additive fields only:
  - `compares_in_flight`;
  - `store: "ok" | "disabled" | "error"`;
  - `recovered_interrupted_jobs`.

  `status` stays `"ok"`, so the frontend type `status: "ok"` still holds.
- **Settings:**
  - `BackendSettings.from_env()` reads `THERMOSIM_MAX_WORKERS`, `_MAX_QUEUED_JOBS`, `_JOB_TIMEOUT_S`, `_MAX_CONCURRENT_COMPARES`, `_RUNS_DIR`, `_OUTPUTS_DIR`, `_TORCH_THREADS` and `_LOG_LEVEL`.
  - Values are validated at startup and the server fails fast on bad values.
  - `outputs_dir` must contain at least one canonical checkpoint, or startup fails with a clear error.
  - Defaults equal today's values.

### 2.7 Optional and deferred

| Item | Recommendation |
|---|---|
| `GET /api/simulations?limit&offset`, a paged list from the store (D-15) | **Include** as additive and backend-only, since it is what lets a client find jobs again after a restart. Its UI is left to the frontend package |
| Frontend polling: tolerate 5 consecutive transient failures with backoff (D-14) | **Include** (small, `App.tsx` only), so that a backend restart ends in `failed/job_interrupted` instead of "Status Unknown" |
| `Idempotency-Key` header with a unique index on the store (D-10) | **Defer.** The UI already prevents double submits, and nothing shows a need for it |

## 3. Rejected alternatives

| Alternative | Benefit | Cost against the current stack | Verdict |
|---|---|---|---|
| **PostgreSQL** (+ SQLAlchemy/psycopg) | Concurrent multi-writer, server-grade | No PostgreSQL exists here. Adds a server process, credentials and a migration toolchain to a single-user local app. It contradicts ADR-004 and PROJECT_CONTEXT | Rejected. The brief's premise is incorrect (§0 of the audit) |
| Redis + Celery/RQ/Dramatiq | Out-of-process workers, retries | Two more services, Windows support for Celery is weak, and CUDA/torch inside forked workers is fragile. Solves multi-host scale, which nobody needs | Rejected |
| Kubernetes or microservices | Horizontal scale | Not justified for a local evaluation tool | Rejected |
| `ProcessPoolExecutor` or one subprocess per job | Hard kill, crash isolation | Windows spawn costs 2–5 s per job. Each process needs its own CUDA context (hundreds of MB) and its own checkpoint cache. The IC closures from `_build_ic_callable` cannot be pickled. Results must be copied back across processes. **The measured benefit is small:** cooperative cancel already stops training in 0.05 s | Rejected now. The escalation trigger is in §2.2 |
| SQLAlchemy ORM over SQLite | Familiar API | One table needs no ORM. It would add a runtime dependency on a package currently unused | Rejected |
| One JSON file per job, no DB | Simplest, human-readable | No atomic conditional transitions, a full scan to list jobs, and it departs from ADR-004 | **Fallback** if the owner rejects SQLite (OD-1). Store interface unchanged |
| WebSockets/SSE instead of polling | Push updates | Polling costs 1 ms a request locally. Changes frontend and backend for no reliability gain | Rejected |
| asyncio-native runner | One concurrency model | torch and scipy work is blocking and would still need threads | Rejected |

## 4. Failure scenarios and recovery

| Scenario | Behaviour after Package 3 | Mechanism |
|---|---|---|
| Client cancels a running training job | `cancelled` in ≤ 0.1 s | Abort predicate (unchanged path) |
| Client cancels a job waiting on the GPU | `cancelled` in ≤ 0.2 s; its worker is freed | `_gpu(job)` helper |
| Training passes `job_timeout_s` | `failed/simulation_timeout` within one Adam step of the deadline | Deadline in `cancel_check` |
| HTTP `wait_for_completion` times out | Returns the current status. The job continues, still bounded by its own deadline | §2.4 |
| Compare flood | Requests beyond 2 concurrent get 429 `too_many_compares`. Runs are unaffected | Compare slots |
| Run flood | 429 `too_many_jobs` (unchanged) | Existing admission |
| Worker raises an exception | `failed/execution_failed` with a generic message; traceback in the log | §2.6 |
| Ctrl+C or service stop with a running job | Stops in ≤ about 10 s. Running job → `failed/job_interrupted` | §2.5 |
| Hard crash or power loss | On restart, every non-terminal row → `failed/job_interrupted`. Completed jobs and their results are served from disk | §2.1 recovery |
| Crash in the middle of a result write | The `.tmp` file or orphaned npz is deleted during recovery. The job is reported `job_interrupted`, never completed with a partial file | Write order and recovery |
| Result file corrupted or edited on disk | 409 `simulation_results_corrupt`; never served as valid | sha256 check |
| Second backend instance on the same `runs_dir` | Refuses to start with a clear error | Instance lock |
| Disk full while writing a result | Job → `failed/execution_failed` (`OSError`), logged; no partial row | Write order |
| Store cannot be opened at startup | Startup fails with a clear error (fail closed). An operator can set `THERMOSIM_RUNS_DIR=""` to run in memory | §2.6 |
| Native code hangs (CUDA driver, BLAS) | **Residual risk.** Cooperative cancel cannot interrupt it. Shutdown gives up after the grace period. Recovery marks the job on restart | Accepted (Risk R-12) |

## 5. API compatibility

| Change | Kind | Client impact |
|---|---|---|
| Error codes `job_interrupted`, `too_many_compares` (429), `simulation_results_expired` (410), `simulation_results_corrupt` (409) | Additive; they appear only in situations that used to give a 404, a hang, or no limit at all | None. The frontend shows `code: message` |
| Stage value `interrupted` | Additive (`stage` is a free string) | None |
| `/health`: `compares_in_flight`, `store`, `recovered_interrupted_jobs` | Additive fields | None |
| `GET /api/simulations` (optional) | New route | None |
| `wait_for_completion` no longer cancels on HTTP timeout | Behaviour fix (D-06) | Response unchanged |
| Timeout enforced inside training | Behaviour fix (D-02) | Same `failed/simulation_timeout`, earlier |
| `execution_failed` message is generic | Content change (G-29) | Code unchanged |
| Status ids survive a restart | Behaviour fix (D-01) | 404 → real status |

No existing field, status value, route or status code for an existing case is removed or renamed. **No migration is needed.**
