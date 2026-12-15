# TASK 006 — Package 3: Backend Reliability Baseline Audit

**Baseline:** `cd6a676` on `master`, with a clean working tree. Package 1 is `17f40a4`. Packages 2–2T are `cd6a676`, which has 107 tests passing.

**Date:** 2026-12-15

**Mode:** read-only.
- No implementation, test, configuration or Git-history file was changed.
- Probes ran against a scratch copy of the canonical outputs. That copy is `…/scratchpad/pkg3/outputs`.
- Canonical files were only read, never written.

**Evidence:**
- [`task006_package3_evidence/probe_baseline.py`](task006_package3_evidence/probe_baseline.py) is the probe script.
- [`task006_package3_evidence/probe_baseline.log`](task006_package3_evidence/probe_baseline.log) is its output. It ran sequentially in one 3 min 15 s run, with no test suite running at the same time.

**Machine:**
- 32 logical CPUs and 24 torch intra-op threads.
- RTX 5070 Laptop GPU, with CUDA available.
- 31.6 GB RAM.
- Windows 11, Python 3.11, FastAPI 0.141.1, Starlette 1.6.0, uvicorn 0.52.4, torch 2.14.0+cu130.

---

## 0. Correction to the brief's premise

The brief asks us to "preserve the existing PostgreSQL/FastAPI architecture". **The project has no PostgreSQL.**

| Evidence | Content |
|---|---|
| `DECISIONS.md` ADR-004 | "Local SQLite + Immutable Run Manifests Instead of PostgreSQL & MLflow" |
| `PROJECT_CONTEXT.md:20` | "Avoid PostgreSQL, MLflow, or distributed microservices unless concretely justified later." |
| `docs/architecture/SYSTEM_ARCHITECTURE.md:120` | The SQLite index is planned at `runs/index.db`. `runs/` is already git-ignored at `.gitignore:15` |
| `src/` | No `sqlalchemy`, `psycopg` or `sqlite3` import anywhere. psycopg and SQLAlchemy are installed in the venv but nothing uses them |

The architecture to preserve is therefore three things:
- FastAPI;
- an in-process thread pool;
- local files, with the ADR-004 SQLite index, which has been approved but not yet built.

Package 3 is designed against that stack, not against PostgreSQL.

---

## 1. Verified current architecture

```
React/Vite (5173) ──/api proxy──► uvicorn (single process, no --workers) ─► FastAPI app (app.py)
                                                                             │ lifespan: BackendRuntime + SimulationManager
  api.py routes (async def)                                                  │
   ├─ GET  /health, /system/info, /simulations/cases[/{id}]   → event loop, in-memory, ~1–5 ms
   ├─ POST /simulations/run          → manager.submit_simulation (event loop, non-blocking)
   │        └─ wait_for_completion   → asyncio.to_thread(done_event.wait, job_timeout_s)  [holds a thread]
   ├─ GET  /simulations/{id}/status|metadata  → event loop, under _jobs_lock
   ├─ POST /simulations/{id}/cancel           → sets cancel_event; cancels queued futures
   ├─ GET  /simulations/{id}/results  → asyncio.to_thread (anyio default limiter, 40 threads)
   └─ POST /simulations/{id}/compare  → asyncio.to_thread  ── NOT via the job executor
                                                                             │
  BackendRuntime (core.py:337)                                               │
   ├─ ThreadPoolExecutor(max_workers=2)  ← all /run jobs (_execute_job)
   ├─ gpu_lock = threading.Lock()        ← every CUDA compute section
   └─ CheckpointCache (2T, hash-verified, thread-safe)
  SimulationManager (services.py:190)
   ├─ _jobs: dict[str, _SimulationJob]  (in memory only; status, stage, arrays, metadata)
   ├─ _jobs_lock, _evidence_lock, _validated_2b_lock (+ reference caches)
   └─ admission: grid/RAM/VRAM estimate caps (422) + pending ≤ max_queued_jobs (429)
```

### 1.1 Job lifecycle as implemented

| From | Event | To | Where |
|---|---|---|---|
| — | `submit_simulation` | `queued` | `services.py:742` |
| `queued` | worker picks it up | `running` | `services.py:782`, written **outside** `_jobs_lock` |
| `queued` | `cancel_simulation` and `future.cancel()` succeeds | `cancelled` | `services.py:1220–1235` |
| `running` | normal end; the commit takes `_jobs_lock` and re-checks for abort | `completed` | `services.py:1025–1053` |
| `running` | `InterruptedError` | `cancelled` | `services.py:1055` |
| `running` | `TimeoutError` from `_check_abort` | `failed`, stage `timeout` | `services.py:1065` |
| `running` | any other exception | `failed`, stage `failed`, `execution_failed: {type}: {str(exc)}` | `services.py:1075–1084` |

Statuses are `queued | running | completed | failed | cancelled` (`schemas.py:316`). The frontend treats the last three as terminal (`App.tsx:51`).

**Abort checks:** `_check_abort` (`services.py:772`) checks for cancel and for `job_timeout_s` measured from execution start. It runs:
- between stages;
- inside the training loop, which checks **cancel only** through `cancel_check=job.cancel_event.is_set`. `trainer.py:97` raises `InterruptedError`.

### 1.2 Measured durations, idle and sequential (probe §1)

| Workload | Wall time |
|---|---|
| Case-2B reference CN, 101×101×101 | 0.34 s |
| Case-2B PINN inference, CPU, 101³ | 0.96 s |
| Case-2B PINN inference, CUDA, 101³ | 0.89 s |
| Case-2B compare `auto`, validated reference cached | 0.40 s |
| `pinn_train` at the largest accepted configuration (2000 Adam steps, 4096 collocation points, 4×64 MLP), CPU | **28.6 s** |
| Same, CUDA | **21.7 s** |
| Case-2B high-`nt` CN, from the 2S/2T evidence | 0.3–6.8 s |

**Implication:** only training runs long. Every other stage that cannot be interrupted takes about 7 s at most at the current caps.

---

## 2. Baseline risks verified against the current code

| # | Brief risk | Verdict | Evidence |
|---|---|---|---|
| 1 | In-memory job state, no durable lifecycle | **Confirmed** | Probe §7: a completed job returns `404 simulation_not_found` after an app restart. No persistence code exists |
| 2 | Simulation and training cannot be interrupted | **Partly fixed, partly confirmed** | Cancel during training now takes **0.05 s**, and cancel during a reference solve 0.16 s (probe §2). **The timeout is not checked inside training**: with `job_timeout_s=1.0`, training ran **27.5 s** and was then thrown away as `failed/simulation_timeout` (probe §3). A job waiting on `gpu_lock` cannot be cancelled: a cancel took **75 s** to take effect (probe §5) |
| 3 | Expensive compares bypass the queue | **Confirmed** | Probe §4: with the run queue full (429), **8 concurrent compares were all accepted (HTTP 200)**. `/health` still reported `active=1 queued=1` |
| 4 | Concurrent requests compete for CPU/GPU/memory | **Partly confirmed** | GPU work is serialized correctly: every CUDA section takes `gpu_lock` (`services.py:843,880,932,1103,1121`). CPU, however, runs 2 workers × 24 torch threads plus compares on 32 logical CPUs. Memory caps apply per job, not in aggregate. Under contention, CUDA training took **76 s** against 21.7 s when idle (probe §5; the cause was not isolated) |
| 5 | Worker failure and interrupted-job recovery | **Confirmed** | No recovery: a restart loses everything (§7). A worker exception is caught and marks the job failed. A process crash loses all jobs |
| 6 | Missing timeouts and resource limits | **Partly confirmed** | Limits exist: grid caps, RAM/VRAM estimates (422), queue cap (429), response-size cap. **Missing:** timeout enforcement inside training (§3), any limit on compares (§4), and an aggregate memory budget |
| 7 | Inconsistent lifecycle and error reporting | **Confirmed** | A `wait_for_completion` timeout returns `running`, then silently cancels the job, which ends as `cancelled / "Simulation cancelled by request."` although no client asked for it (§3). An evicted job reports the same 404 as an unknown id (§8). `execution_failed` shows `str(exc)` to clients (`services.py:1084`) |
| 8 | Shutdown and restart behaviour | **Confirmed** | Lifespan shutdown **blocked 25.3 s** while a training job ran, and the job was not signalled (§6, `core.py:350`). Restart loses all state (§7) |

### 2.1 Behaviours verified as correct (no change needed)

| Area | Evidence |
|---|---|
| Run admission and backpressure | 429 `too_many_jobs` once queued + running ≥ `max_queued_jobs` (§4; `services.py:754–761`) |
| Grid and memory pre-checks | 422 `resource_limit_exceeded` before allocation (existing test `test_resource_limits_concurrency_mocked_execution_and_cancel`) |
| Queued cancel | Immediate `cancelled` (existing test; earlier probe R4) |
| Running cancel during training | Ends within 0.05 s (§2) |
| Late-cancel guard | The commit re-checks for abort under `_jobs_lock` (`services.py:1026–1027`) |
| GPU serialization | One lock around every CUDA compute path. Compare runs CPU solvers only |
| Event loop stays free | `/health` 1.0 ms, `/cases` 4.5 ms. Results and compare go off-loop through `to_thread` |
| Checkpoint integrity | 2T `CheckpointCache`, verified independently in 2T |
| Single process | README runs uvicorn without `--workers`. The design assumes one process, and nothing yet enforces it |

---

## 3. Confirmed remaining defects

Severity reflects impact on a local, single-user evaluation deployment.

| ID | Sev | Defect | Evidence | Old ref |
|---|---|---|---|---|
| **D-01** | **High** | No durable job or result state. Any restart or crash loses every job, result and status. A client polling a running job sees 404 | Probe §7; `services.py:197` | G-02 |
| **D-02** | **High** | `job_timeout_s` is not enforced inside training. A job overruns its deadline by the full training time, and the finished result is then **discarded** at commit. On slower hardware, one job can hold a worker indefinitely within the 2000-step cap | Probe §3: a 1.0 s limit gave a 27.5 s run, then `failed/timeout` | G-08 |
| **D-03** | Med | Cancel and timeout cannot interrupt a job waiting on `gpu_lock`. The waiting job also holds one of the 2 workers, so a CPU job queues behind it (head-of-line blocking) | Probe §5: 75 s from cancel to terminal state | G-08 |
| **D-04** | Med | `/compare` has no admission control. It runs in anyio's 40-thread pool, which it shares with `/results` and `wait_for_completion`. Compares are not counted in `/health` | Probe §4: 8 accepted while runs got 429; threads went from 149 to 166 | G-09 |
| **D-05** | Med | Shutdown does not signal running jobs. `executor.shutdown(wait=True)` blocks for as long as the job runs, which can be minutes and outlasts the service manager's stop timeout | Probe §6: 25.3 s; `core.py:350` | G-10 |
| **D-06** | Med | `wait_for_completion` has the wrong semantics. When the HTTP wait times out, the server cancels the job and records `simulation_cancelled: Simulation cancelled by request.`, so the error is misattributed. Each waiting request holds a pool thread for up to 120 s. A second, unused copy of the wait sits in `services.submit_simulation:766–769` | Probe §3; `api.py:58–63` | new |
| **D-07** | Med | No logging at all: there is no `logging` in `backend/`. `execution_failed` messages return `str(exc)` to clients, which can include local paths. Field failures cannot be diagnosed | `grep logging` returns nothing; `services.py:1084` | G-22, G-29 |
| D-08 | Low | Eviction of finished jobs (`max_stored_jobs=64`) is silent. An evicted id returns the same `404 simulation_not_found` as an id that never existed | Probe §8 | new |
| D-09 | Low | Lifecycle fields are written outside `_jobs_lock` (`status="running"`, every `stage=`). That is harmless today under the GIL, but it must be fixed before transitions are persisted | `services.py:782–873` | new |
| D-10 | Low | No idempotency: identical POSTs create two jobs. The UI reduces the risk by disabling Run while a job is running or a request is being submitted | Probe §9; `SimulationWorkspace.tsx:457` | new |
| D-11 | Low | Not much resource isolation: 2 workers × 24 intra-op threads on 32 logical CPUs, plus compares. RAM and VRAM caps apply per job, not in aggregate. Stored results are limited by count, not bytes: 64 × up to about 8.2 MB of fields is about 0.5 GB | Code read; §1 numbers | new |
| D-12 | Low | Settings cannot be configured from the environment; only CORS can. `outputs_dir` comes from `__file__.parents[3]` and works only for an editable install | `core.py:30–31, 88–107` | G-21 |
| D-13 | Low | `/health` always returns `"ok"`. Nothing signals a degraded backend, such as a broken store or saturated compares | `schemas.py:28` | new |
| D-14 | Low | Frontend polling gives up on the first failed status request and shows "Status Unknown (Polling Interrupted)". It has no retry or backoff, so a short backend restart becomes a permanent UI loss even once D-01 is fixed. It polls at a fixed 180 ms | `App.tsx` `pollJobStatus` | G-13 (part) |
| D-15 | Info | No endpoint lists jobs. History exists only in React state | `api.py` routes | G-11 |

**Not reopened:** the Package 2–2T scientific integrity work showed no sign of regression. The checkpoint cache, validation gates, evidence binding and ADR-020 were not re-examined beyond confirming that they still work in the probe runs.

---

## 4. Test and E2E infrastructure: what it means for Package 3

- Backend tests build apps with `create_app(BackendSettings(...))` and `TestClient`.
  - Any new persistent store must **default to off** for a directly constructed `BackendSettings()`.
  - Otherwise the 107 existing tests would write into the repository's `runs/`.
- `tests/_e2e_support.py` starts `uvicorn thermosim.backend.app:app` as a subprocess.
  - That module-level `app` must take its store location from the environment.
  - The E2E harness must point it at a temporary directory.
- The only existing concurrency or cancel test mocks the solver with a `threading.Event` gate.
  - This pattern is deterministic and should be reused.
  - None of these has a test today: restart, crash, shutdown, timeout-inside-training, GPU-wait cancel or compare admission (G-20).

## 5. Deployment and configuration

- There is no Dockerfile, Procfile, service unit or compose file.
- Deployment means one local uvicorn process, per `README.md:54–63`. The frontend is served by Vite dev/preview with an `/api` proxy (`vite.config.ts`).
- The only environment variables are `THERMOSIM_CORS_ORIGINS` and `VITE_API_PROXY_TARGET`. No log configuration exists.
